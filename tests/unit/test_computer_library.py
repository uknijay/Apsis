"""PostgreSQL-backed library tests. Set TEST_DATABASE_URL to enable."""
import os
import unittest
import uuid
from contextlib import ExitStack
from unittest.mock import patch


@unittest.skipUnless(os.environ.get("TEST_DATABASE_URL"), "requires PostgreSQL")
class ComputerLibraryTests(unittest.TestCase):
    def setUp(self):
        import psycopg
        from psycopg.conninfo import make_conninfo
        from services.control import db, main

        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        dsn = os.environ["TEST_DATABASE_URL"]
        schema = "test_" + uuid.uuid4().hex
        admin = self.stack.enter_context(psycopg.connect(dsn, autocommit=True))
        admin.execute(f"CREATE SCHEMA {schema}")
        self.stack.callback(admin.execute, f"DROP SCHEMA {schema} CASCADE")
        self.stack.enter_context(patch.object(db, "DSN", make_conninfo(dsn, options=f"-c search_path={schema}")))
        self.owner_patch = patch.object(main, "owner")
        self.mutation_patch = patch.object(main, "mutation")
        for auth_patch in (self.owner_patch, self.mutation_patch):
            auth_patch.start()
            self.stack.callback(auth_patch.stop)
        db.migrate()
        self.health = self.stack.enter_context(patch.object(main.client, "capabilities", return_value={
            "ready": True, "snapshot_supported": True,
        }))

    def test_viewer_guard_checks_session_and_generation_together(self):
        import asyncio
        from types import SimpleNamespace
        from services.control import auth
        ws = SimpleNamespace(cookies={"owner_session":"viewer"})
        with auth.connect() as c:
            c.execute("UPDATE workstation SET state='ready', generation=42 WHERE id='local'")
            c.execute("INSERT INTO sessions(token_hash,expires) VALUES(%s,now()+interval '1 hour')",
                      (auth.digest("viewer"),))
        self.assertTrue(asyncio.run(auth.valid(ws,42)))
        self.assertFalse(asyncio.run(auth.valid(ws,43)))
        with auth.connect() as c:
            c.execute("UPDATE sessions SET revoked=true")
        self.assertFalse(asyncio.run(auth.valid(ws,42)))

    def test_generation_floor_handles_new_and_legacy_catalogs(self):
        from services.control import db
        with db.connect() as c:
            fresh = c.execute("SELECT nextval('runtime_generation') AS n").fetchone()["n"]
            self.assertGreater(fresh, 10**12)
            c.execute("SELECT setval('runtime_generation', 1000000007)")
        db.migrate()
        with db.connect() as c:
            upgraded = c.execute("SELECT nextval('runtime_generation') AS n").fetchone()["n"]
            self.assertGreaterEqual(upgraded, fresh)
        db.migrate()
        with db.connect() as c:
            following = c.execute("SELECT nextval('runtime_generation') AS n").fetchone()["n"]
            self.assertEqual(following, upgraded + 1)

    def test_library_scoping_and_idempotency(self):
        from fastapi import HTTPException
        from starlette.requests import Request
        from services.control import main
        from services.controller import worker
        from providers.mock import provider

        provider.reset()
        self.addCleanup(provider.reset)
        for name in ("inspect", "resume", "save", "terminate"):
            self.stack.enter_context(patch.object(worker.colab, name, getattr(provider, name)))

        provision = self.stack.enter_context(patch.object(
            worker.colab, "provision", side_effect=lambda gen, snap, hw: provider.provision(gen, snap)
        ))

        def request(key=None):
            headers = [(b"idempotency-key", str(key).encode())] if key else []
            return Request({"type": "http", "method": "POST", "path": "/", "headers": headers})

        default = main.computer("local", request())
        self.assertEqual((default["name"], default["provider"], default["accelerator"]),
                         ("My computer", "colab", "CPU"))
        a = main.create_computer({"name": "Alpha"}, request())
        b = main.create_computer({"name": "Beta", "provider": "colab"}, request())
        self.assertNotEqual(a["id"], b["id"])
        self.assertFalse(b["terminal_access"])
        with self.assertRaises(HTTPException):
            main.rename_computer(b["id"], {"terminal_access": "false"}, request())
        self.assertTrue(main.rename_computer(b["id"], {"terminal_access": True}, request())["terminal_access"])
        self.assertFalse(main.archive_computer(b["id"], request())["terminal_access"])
        main.restore_computer(b["id"], request())
        self.health.return_value = {}
        cloud = main.create_computer({"name": "Cloud", "provider": "colab", "accelerator": "T4"}, request())
        self.assertFalse(cloud["launch_supported"])
        self.assertTrue(a["launch_supported"])
        self.assertEqual(main.computer(cloud["id"], request())["accelerator"], "T4")
        updated = main.rename_computer(cloud["id"], {"accelerator": "L4"}, request())
        self.assertEqual(updated["accelerator"], "L4")
        self.assertEqual(updated["name"], "Cloud")
        for action in ("start", "snapshot", "stop"):
            with self.assertRaises(HTTPException) as denied:
                main.enqueue_computer(cloud["id"], action, request(uuid.uuid4()), None)
            self.assertEqual(denied.exception.status_code, 501)
        with self.assertRaises(HTTPException) as denied:
            main.rename_computer(cloud["id"], {"accelerator": "invalid"}, request())
        self.assertEqual(denied.exception.status_code, 400)
        with self.assertRaises(HTTPException) as denied:
            main.create_computer({"name": "Invalid", "provider": "local", "accelerator": "T4"}, request())
        self.assertEqual(denied.exception.status_code, 400)
        with main.connect() as c:
            self.assertEqual(c.execute("SELECT count(*) AS n FROM operations WHERE computer_id=%s", (cloud["id"],)).fetchone()["n"], 0)
        self.assertEqual(main.delete_computer(cloud["id"], request()), {"ok": True})
        self.assertIsNotNone(main.computer(cloud["id"], request())["archived_at"])
        self.health.return_value = {"ready": True, "snapshot_supported": True}
        key = uuid.uuid4()
        first = main.enqueue_computer(a["id"], "start", request(key), None)
        self.assertEqual(main.enqueue_computer(a["id"], "start", request(key), None), first)
        with self.assertRaises(HTTPException) as conflict:
            main.enqueue_computer(b["id"], "start", request(key), None)
        self.assertEqual(conflict.exception.status_code, 409)
        self.assertTrue(worker.once())
        self.assertEqual(provision.call_args.args[2], "CPU")
        self.assertEqual(main.computer(a["id"], request())["state"], "ready")
        self.assertEqual(main.computer(b["id"], request())["state"], "stopped")
        import asyncio
        from http.cookies import SimpleCookie
        from types import SimpleNamespace
        from fastapi import Response
        from services.control import auth, db

        session = "test-owner-session"
        with db.connect() as c:
            c.execute("INSERT INTO sessions(token_hash,expires) VALUES(%s,now()+interval '1 hour')", (auth.digest(session),))
        ticket_request = Request({"type": "http", "method": "POST", "path": "/", "headers": [(b"cookie", f"owner_session={session}".encode())]})
        response = Response()
        main.computer_ticket(a["id"], ticket_request, response)
        cookies = SimpleCookie()
        cookies.load(response.headers["set-cookie"])
        self.assertEqual(cookies["computer_ticket"]["path"], f"/desktop/{a['id']}")
        socket = SimpleNamespace(cookies={"owner_session": session, "computer_ticket": cookies["computer_ticket"].value})
        with self.assertRaises(ValueError):
            asyncio.run(auth.consume(socket, b["id"]))
        self.assertGreater(asyncio.run(auth.consume(socket, a["id"])), 0)
        with self.assertRaises(ValueError):
            asyncio.run(auth.consume(socket, a["id"]))
        with self.assertRaises(HTTPException):
            main.delete_computer(a["id"], request())
        main.enqueue_computer(a["id"], "stop", request(uuid.uuid4()), None)
        self.assertTrue(worker.once())
        saved = main.computer(a["id"], request())
        self.assertIsNotNone(saved["snapshot"])
        renamed = main.rename_computer(a["id"], {"name": "  Renamed Alpha  "}, request())
        self.assertEqual(renamed, {**saved, "name": "Renamed Alpha"})
        archived = main.archive_computer(a["id"], request())
        self.assertIsNotNone(archived["archived_at"])
        self.assertEqual(archived, {**renamed, "archived_at": archived["archived_at"]})
        self.assertEqual(main.archive_computer(a["id"], request()), archived)
        self.assertEqual(main.computer(a["id"], request()), archived)
        self.assertNotIn(archived, main.computers(request())["computers"])
        self.assertIn(archived, main.computers(request(), include_archived=True)["computers"])
        for action in ("start", "snapshot", "stop"):
            with self.assertRaises(HTTPException) as denied:
                main.enqueue_computer(a["id"], action, request(uuid.uuid4()), None)
            self.assertEqual(denied.exception.status_code, 409)
        with self.assertRaises(HTTPException) as denied:
            main.computer_ticket(a["id"], ticket_request, Response())
        self.assertEqual(denied.exception.status_code, 409)
        self.assertEqual(main.operation(uuid.UUID(first["operation"]), request())["status"], "succeeded")
        self.assertEqual(main.restore_computer(a["id"], request()), renamed)
        self.assertEqual(main.restore_computer(a["id"], request()), renamed)
        self.assertIn(renamed, main.computers(request())["computers"])

    def test_archive_checks_owner_origin_and_default_profile(self):
        from fastapi import HTTPException
        from starlette.requests import Request
        from services.control import auth, main

        session = "test-owner-session"
        with main.connect() as c:
            c.execute("INSERT INTO sessions(token_hash,expires) VALUES(%s,now()+interval '1 hour')", (auth.digest(session),))

        def request(origin, cookie=False):
            headers = [(b"origin", origin.encode())]
            if cookie:
                headers.append((b"cookie", f"owner_session={session}".encode()))
            return Request({"type": "http", "method": "POST", "path": "/", "headers": headers})

        self.owner_patch.stop()
        self.mutation_patch.stop()
        ident = main.create_computer({"name": "Archive me"}, request(main.ORIGIN, True))["id"]
        for change in (main.archive_computer, main.restore_computer):
            with self.assertRaises(HTTPException) as denied:
                change(ident, request(main.ORIGIN))
            self.assertEqual(denied.exception.status_code, 401)
            with self.assertRaises(HTTPException) as denied:
                change(ident, request("https://unrelated.example", True))
            self.assertEqual(denied.exception.status_code, 403)
        with self.assertRaises(HTTPException) as denied:
            main.archive_computer("local", request(main.ORIGIN, True))
        self.assertEqual(denied.exception.status_code, 409)

    def test_archive_and_start_are_serialized(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier
        from fastapi import HTTPException
        from starlette.requests import Request
        from services.control import main

        for _ in range(5):
            request = Request({"type": "http", "method": "POST", "path": "/", "headers": [
                (b"idempotency-key", str(uuid.uuid4()).encode()),
            ]})
            ident = main.create_computer({"name": "Archive or start"}, request)["id"]
            barrier = Barrier(2)

            def attempt(action):
                barrier.wait(timeout=5)
                try:
                    action()
                    return 200
                except HTTPException as error:
                    return error.status_code

            with ThreadPoolExecutor(max_workers=2) as executor:
                archive = executor.submit(attempt, lambda: main.archive_computer(ident, request))
                start = executor.submit(attempt, lambda: main.enqueue_computer(ident, "start", request, None))
                self.assertCountEqual([archive.result(), start.result()], [200, 409])
            profile = main.computer(ident, request)
            if archive.result() == 200:
                self.assertIsNotNone(profile["archived_at"])
                self.assertIsNone(profile["operation"])
            else:
                self.assertIsNone(profile["archived_at"])
                self.assertIsNotNone(profile["operation"])



    def test_expired_computer_can_be_reconfigured_without_launch(self):
        from services.control import main
        from fastapi import HTTPException
        cloud = main.create_computer({"name": "Expired", "provider": "colab"}, None)
        for state in ("unknown", "interrupted"):
            with main.connect() as c:
                c.execute("UPDATE workstation SET state=%s WHERE id=%s", (state, cloud["id"]))
            if state == "unknown":
                with self.assertRaises(HTTPException):
                    main.rename_computer(cloud["id"], {"accelerator": "L4"}, None)
                with self.assertRaises(HTTPException):
                    main.archive_computer(cloud["id"], None)
        profile = main.rename_computer(cloud["id"], {"accelerator": "L4"}, None)
        self.assertEqual(profile["accelerator"], "L4")
        self.assertIsNotNone(main.archive_computer(cloud["id"], None)["archived_at"])

    def test_progress_is_scoped_to_runtime_and_health_is_batched(self):
        from services.control import main
        from providers.colab import client

        with patch.object(client, "capabilities", return_value={"ready": True}) as health:
            a, b = [main.create_computer({"name": name, "provider": "colab"}, None)
                    for name in ("First", "Second")]
            health.reset_mock()
            main.computers(None, include_archived=True)
            health.assert_called_once()
            op = uuid.uuid4()
            with main.connect() as c:
                c.execute("INSERT INTO operations(id,idem,kind,computer_id,generation,status,stage) "
                          "VALUES(%s,%s,'start',%s,55,'running','provisioning')", (op, uuid.uuid4(), a["id"]))
            health.return_value = {"progress": [56, "bootstrap"]}
            self.assertEqual(main.operation(op, None)["stage"], "provisioning")
            health.return_value = {"progress": [55, "bootstrap"]}
            self.assertEqual(main.operation(op, None)["stage"], "bootstrap")



    def test_confirmed_removal_and_temporary_mode(self):
        from fastapi import HTTPException
        from starlette.requests import Request
        from services.control import main
        from services.controller import worker
        from providers.colab import client

        req = Request({"type":"http","headers":[(b"idempotency-key",str(uuid.uuid4()).encode())]})
        pc = main.create_computer({"name":"Test"}, req)["id"]
        sid = str(uuid.uuid4())
        with main.connect() as c:
            c.execute("INSERT INTO snapshots(id,generation,computer_id) VALUES(%s,1,%s)", (sid,pc))
            c.execute("UPDATE workstation SET snapshot=%s WHERE id=%s", (sid,pc))
        main.archive_computer(pc,req)
        body = {"kind":"computer","confirm":"DELETE Test"}
        with self.assertRaises(HTTPException):
            main.remove(pc,body,req)
        save = dict(body,kind="save",current=True,snapshot=sid)
        with self.assertRaises(HTTPException):
            main.remove(pc,dict(save,confirm="Test"),req)
        with self.assertRaises(HTTPException):
            main.remove("local",dict(save,confirm="DELETE My computer",current=False),req)
        self.assertTrue(main.remove(pc,save,req)["pending"])
        with patch.object(worker.colab,"remove_save",side_effect=OSError):
            worker.remove_save()
        self.assertEqual(main.saves(pc,req)[0]["removal"],"failed")
        main.remove(pc,dict(save,current=False),req)
        with patch.object(worker.colab,"remove_save") as path:
            worker.remove_save()
            path.assert_called_once_with(sid)
        self.assertTrue(main.remove(pc,body,req)["deleted"])
        with patch.object(client,"capabilities",return_value={"ready":True,"snapshot_supported":True}):
            temp = main.create_computer({"name":"Temp","temporary":True,"provider":"colab"},req)
            self.assertFalse(temp["snapshot_supported"])
            with main.connect() as c:
                c.execute("UPDATE workstation SET state='ready' WHERE id=%s",(temp["id"],))
            for action in ("snapshot","stop"):
                with self.assertRaises(HTTPException):
                    main.enqueue_computer(temp["id"],action,req,{})
            main.enqueue_computer(temp["id"],"stop",req,{"discard":True})
            with main.connect() as c:
                self.assertEqual(c.execute("SELECT kind FROM operations WHERE computer_id=%s",(temp["id"],)).fetchone()["kind"],"discard")


if __name__ == "__main__":
    unittest.main()
