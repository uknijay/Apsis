"""Private host companion for Colab runtime lifecycle and fixed desktop relay."""
import asyncio
import hmac
import json
import os
import socket
import subprocess
import tempfile
import uuid
from pathlib import Path

import tornado.web
import tornado.websocket

from .desktop import render_bootstrap
from .transport import Tunnel
from .usage import UsageCache
from .workspace_transfer import capture, capture_capacity, restore
from .drive_backup import DriveBackup

ACCELERATORS = {"CPU", "T4", "L4", "G4", "A100", "H100"}


class Broker:
    def __init__(self, state, cli, identity):
        self.state = state
        self.cli = cli
        self.usage = UsageCache(self.run)
        self.identity = identity
        self.state.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.tunnels = {}
        self.lock = asyncio.Lock()
        self.progress = None
        self.archives = self.state / "snapshots"
        self.archives.mkdir(mode=0o700, exist_ok=True)
        self.key_file = os.environ.get("APSIS_COLAB_SNAPSHOT_KEY_FILE")

    def snapshot_enabled(self):
        return bool(self.key_file and Path(self.key_file).is_file()
                    and os.environ.get("COLAB_DRIVE_CLIENT_SECRETS")
                    and os.environ.get("COLAB_DRIVE_TOKEN"))

    def key(self):
        if not self.snapshot_enabled():
            raise RuntimeError("snapshot storage is not configured")
        value = bytes.fromhex(Path(self.key_file).read_text().strip())
        if len(value) != 32:
            raise ValueError("invalid snapshot key")
        return value

    def archive_paths(self, snapshot):
        if str(uuid.UUID(snapshot)) != snapshot:
            raise ValueError("invalid snapshot ID")
        return self.archives / (snapshot + ".wsenc"), self.archives / (snapshot + ".json")

    def connect_tunnel(self, generation, name):
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        tunnel = Tunnel(cli=self.cli, ssh=Path("/usr/bin/ssh"), identity=self.identity,
                        known_hosts=self.state / "known_hosts", session=name,
                        local_port=port, owns_session=lambda proposed: proposed == self.read(generation)["name"])
        tunnel.start(timeout=35)
        self.tunnels[generation] = tunnel
        self.write(generation, {**self.read(generation), "control_path": tunnel.control_path})

    def resume(self, generation):
        record = self.read(generation)
        if not record:
            raise RuntimeError("runtime missing")
        tunnel = self.tunnels.get(generation)
        if not tunnel or not tunnel.process or tunnel.process.poll() is not None:
            self.connect_tunnel(generation, record["name"])

    def save(self, generation, keep_paused=False):
        record = self.read(generation)
        if not record:
            raise RuntimeError("runtime missing")
        key = self.key()
        snapshot = str(uuid.uuid4())
        archive, receipt = self.archive_paths(snapshot)
        tunnel = self.tunnels.get(generation)
        if not tunnel or not tunnel.process or tunnel.process.poll() is not None:
            raise RuntimeError("desktop transport unavailable")
        committed = False
        try:
            self.progress = (generation, "capturing")
            capture(self, {**record, "channel": tunnel}, archive, key, snapshot)
            self.progress = (generation, "uploading")
            DriveBackup.from_environment().upload(archive, snapshot, receipt)
            committed = True
            return snapshot
        finally:
            if committed:
                archive.unlink(missing_ok=True)
            if not keep_paused or not committed:
                try:
                    self.resume(generation)
                except Exception:
                    # A verified upload remains committed even if the viewer
                    # cannot reconnect. The controller reconciles runtime state.
                    if not committed:
                        raise


    def entry(self, generation):
        if type(generation) is not int or generation < 1:
            raise ValueError("invalid generation")
        return self.state / f"{generation}.json"

    def read(self, generation):
        path = self.entry(generation)
        return json.loads(path.read_text()) if path.exists() else None

    def write(self, generation, record):
        path = self.entry(generation)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(record))
        tmp.chmod(0o600)
        tmp.replace(path)

    def run(self, *args, data=None, timeout=90):
        result = subprocess.run([str(self.cli), *args], input=data, capture_output=True, text=True, timeout=timeout)
        if result.returncode:
            raise RuntimeError(f"Colab {args[0]} failed")
        return result.stdout

    def inspect(self, generation):
        record = self.read(generation)
        if not record:
            return "missing"
        tunnel = self.tunnels.get(generation)
        if tunnel and tunnel.process and tunnel.process.poll() is None:
            return "ready"
        sessions = self.run("sessions", timeout=30)
        if f"[{record['name']}]" not in sessions:
            return "missing"
        # Only reconnect previously verified desktops. A partially provisioned
        # assignment may still be restoring its home.
        if record.get("desktop_verified") is not True:
            return "unhealthy"
        self.resume(generation)
        return "ready"

    def provision(self, generation, accelerator, snapshot):
        if accelerator not in ACCELERATORS:
            raise ValueError("unsupported accelerator or snapshot")
        previous = self.read(generation)
        if previous:
            if self.inspect(generation) == "ready":
                return
            raise RuntimeError("existing assignment requires reconciliation")
        name = "apsis-app-" + uuid.uuid4().hex[:16]
        self.write(generation, {"name": name, "accelerator": accelerator})
        try:
            args = [] if accelerator == "CPU" else ["--gpu", accelerator]
            self.progress = (generation, "allocating")
            self.run("new", "-s", name, *args, timeout=100)
            self.progress = (generation, "bootstrap")
            self.run("ssh", "-s", name, "-i", str(self.identity), "--", "bash", "-s",
                     data=render_bootstrap(name, prepare_only=bool(snapshot)), timeout=240)
            if snapshot:
                archive, receipt = self.archive_paths(snapshot)
                with tempfile.TemporaryDirectory(dir=self.archives) as directory:
                    downloaded = Path(directory) / "restore.wsenc"
                    self.progress = (generation, "downloading")
                    DriveBackup.from_environment().download(receipt, downloaded, snapshot)
                    self.progress = (generation, "restoring")
                    restore(self, self.read(generation), downloaded, self.key(), snapshot)
                self.run("ssh", "-s", name, "-i", str(self.identity), "--", "python3",
                         f"/tmp/apsis-desktop-{name}/supervisor.py", "launch", name, timeout=90)
            self.progress = (generation, "connecting")
            self.connect_tunnel(generation, name)
            self.write(generation, {**self.read(generation), "desktop_verified": True})
        except BaseException:
            try:
                self.terminate(generation)
            except Exception:
                pass
            raise

    def terminate(self, generation):
        record = self.read(generation)
        if not record:
            return
        tunnel = self.tunnels.pop(generation, None)
        if tunnel:
            tunnel.close()
        name = record["name"]
        sessions = self.run("sessions", timeout=40)
        if f"[{name}]" in sessions:
            self.run("stop", "-s", name, timeout=50)
            if f"[{name}]" in self.run("sessions", timeout=40):
                raise RuntimeError("runtime termination not confirmed")
        self.entry(generation).unlink()


class API(tornado.web.RequestHandler):
    def initialize(self, broker, token):
        self.broker, self.token = broker, token

    def prepare(self):
        if not hmac.compare_digest(self.request.headers.get("Authorization", ""), "Bearer " + self.token):
            raise tornado.web.HTTPError(401)

    async def get(self):
        self.write({"ready": True, "snapshot_supported": self.broker.snapshot_enabled(),
                    "capture_limit": capture_capacity(),
                    "progress": self.broker.progress, "usage": self.broker.usage.read()})

    async def post(self, action):
        try:
            body = json.loads(self.request.body)
            if action == "remove-save":
                snapshot = body["snapshot"]
                archive, receipt = self.broker.archive_paths(snapshot)
                async with self.broker.lock:
                    def remove():
                        DriveBackup.from_environment().remove(receipt, snapshot)
                        archive.unlink(missing_ok=True)
                    await asyncio.to_thread(remove)
                self.write({"deleted": True})
                return
            generation = body["generation"]
            async with self.broker.lock:
                if action == "inspect":
                    self.write({"status": await asyncio.to_thread(self.broker.inspect, generation)})
                elif action == "provision":
                    try:
                        await asyncio.to_thread(self.broker.provision, generation, body["accelerator"], body.get("snapshot"))
                    finally:
                        self.broker.progress = None
                    self.write({"status": "ready"})
                elif action == "terminate":
                    await asyncio.to_thread(self.broker.terminate, generation)
                    self.write({"status": "missing"})
                elif action == "save":
                    try:
                        snapshot = await asyncio.to_thread(self.broker.save, generation, body.get("keep_paused") is True)
                    finally:
                        self.broker.progress = None
                    self.write({"snapshot": snapshot})
                elif action == "resume":
                    await asyncio.to_thread(self.broker.resume, generation)
                    self.write({"status": "ready"})
                else:
                    raise tornado.web.HTTPError(501)
        except (KeyError, ValueError) as exc:
            raise tornado.web.HTTPError(400) from exc
        except (RuntimeError, subprocess.TimeoutExpired) as exc:
            raise tornado.web.HTTPError(503) from exc


class Desktop(tornado.websocket.WebSocketHandler):
    def initialize(self, broker, token):
        self.broker, self.token = broker, token
        self.writer = self.reader_task = None

    def check_origin(self, origin):
        return False

    async def open(self, generation):
        if not hmac.compare_digest(self.request.headers.get("Authorization", ""), "Bearer " + self.token):
            self.close(code=1008)
            return
        tunnel = self.broker.tunnels.get(int(generation))
        if not tunnel or not tunnel.process or tunnel.process.poll() is not None:
            self.close(code=1008)
            return
        try:
            reader, self.writer = await asyncio.open_connection("127.0.0.1", tunnel.local_port)
        except OSError:
            self.close(code=1011)
            return

        # Forward short screen updates immediately, including cursor changes.
        self.set_nodelay(True)

        async def read_remote():
            try:
                while data := await reader.read(65536):
                    await self.write_message(data, binary=True)
            finally:
                self.close()

        self.reader_task = asyncio.create_task(read_remote())

    async def on_message(self, message):
        if self.writer is None or not isinstance(message, bytes):
            self.close(code=1008)
            return
        self.writer.write(message)
        await self.writer.drain()

    def on_close(self):
        if self.writer:
            self.writer.close()
        if self.reader_task:
            self.reader_task.cancel()


async def main():
    os.umask(0o077)
    broker = Broker(Path(os.environ["APSIS_COLAB_STATE"]), Path(os.environ["APSIS_COLAB_CLI"]),
                    Path(os.environ["APSIS_COLAB_SSH_IDENTITY"]))
    token = Path(os.environ["APSIS_COLAB_BROKER_TOKEN_FILE"]).read_text().strip()
    if len(token) < 32:
        raise ValueError("broker token too short")
    options = {"broker": broker, "token": token}
    app = tornado.web.Application([
        (r"/health", API, options),
        (r"/(provision|inspect|terminate|save|resume|remove-save)", API, options),
        (r"/desktop/([1-9][0-9]*)", Desktop, options),
    ], websocket_max_message_size=1048576)
    app.listen(int(os.environ.get("APSIS_COLAB_BROKER_PORT", "15904")), address="127.0.0.1")
    await asyncio.Event().wait()


if __name__ == "__main__":
    asyncio.run(main())
