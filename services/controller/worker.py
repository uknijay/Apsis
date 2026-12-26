"""Operation worker and reconciler for the computer library."""

import time

from providers.colab import client as colab
from services.control.db import connect, migrate


def _provider_for(workstation):
    if workstation["provider"] != "colab":
        raise ValueError("Unsupported runtime")
    return colab


def _actual_state(provider, generation, kind, stage):
    """Resolve uncertain provider responses without claiming an unverified stop."""
    actual = provider.inspect(generation)
    if actual == "missing":
        if kind in ("stop", "discard") and stage == "stopping":
            return "stopped"
        return "failed" if kind == "start" else "interrupted"
    if actual == "ready":
        return "ready"
    if actual == "paused":
        if kind in ("stop", "discard") and stage == "stopping":
            return "stopped" if provider.inspect(generation) == "missing" else "unknown"
        provider.resume(generation)
        return "ready" if provider.inspect(generation) == "ready" else "unknown"
    return "unknown"


def recover_running(lock):
    """Finalize abandoned claims while holding the worker's session lock."""
    jobs = lock.execute("SELECT * FROM operations WHERE status='running'").fetchall()
    for job in jobs:
        with lock.transaction():
            workstation = lock.execute(
                """SELECT * FROM workstation WHERE id=%s AND operation=%s
                   AND generation=%s AND archived_at IS NULL FOR UPDATE""",
                (job["computer_id"], job["id"], job["generation"]),
            ).fetchone()
            state = "unknown"
            if workstation and workstation["provider"] == "colab":
                try:
                    actual = _provider_for(workstation).inspect(job["generation"])
                except Exception:
                    actual = "unknown"
                if actual == "ready":
                    state = "ready"
                elif actual == "missing":
                    state = "interrupted"
                    if job["stage"] == "stopping" and job["kind"] in ("stop", "discard"):
                        state = "stopped"

            succeeded = state == "stopped" or (state == "ready" and job["kind"] == "start")
            error = None if succeeded else "WorkerInterrupted"
            updated = lock.execute(
                """UPDATE operations SET status=%s, stage=%s, error=%s
                   WHERE id=%s AND status='running' RETURNING id""",
                ("succeeded" if succeeded else "failed",
                 "complete" if succeeded else job["stage"], error, job["id"]),
            ).fetchone()
            if updated and workstation:
                lock.execute(
                    """UPDATE workstation SET state=%s, error=%s, operation=NULL
                       WHERE id=%s AND operation=%s AND generation=%s""",
                    (state, error, workstation["id"], job["id"], job["generation"]),
                )


def once():
    # Only queued operations are eligible for execution.
    with connect() as c:
        job = c.execute(
            "SELECT * FROM operations WHERE status='queued' ORDER BY created_at LIMIT 1"
        ).fetchone()
        if not job:
            return False
        claimed = c.execute(
            "UPDATE operations SET status='running' WHERE id=%s AND status='queued' RETURNING id",
            (job["id"],),
        ).fetchone()
        if not claimed:
            return False
    op, gen, kind = job["id"], job["generation"], job["kind"]
    computer_id = job["computer_id"]
    stage_name = job["stage"] or "queued"

    def stage(value):
        nonlocal stage_name
        with connect() as c:
            c.execute("UPDATE operations SET stage=%s WHERE id=%s", (value, op))
        stage_name = value

    provider = None
    try:
        with connect() as c:
            w = c.execute("SELECT * FROM workstation WHERE id=%s", (computer_id,)).fetchone()
        if not w:
            raise RuntimeError("workstation missing")
        provider = _provider_for(w)
        if kind == "start":
            stage("provisioning")
            actual = provider.inspect(gen)
            if actual == "unknown":
                raise TimeoutError("provider state unknown; refusing duplicate provision")
            if actual != "ready":
                if actual != "missing":
                    raise RuntimeError("provider runtime is not safely startable")
                provider.provision(gen, w["snapshot"], w["accelerator"])
            if provider.inspect(gen) != "ready":
                raise TimeoutError("provider did not confirm ready")
            state = "ready"
        elif kind == "snapshot":
            stage("saving")
            provider.resume(gen)
            if provider.inspect(gen) != "ready":
                raise TimeoutError("provider did not confirm ready before save")
            snap = provider.save(gen, False)
            with connect() as c:
                c.execute("INSERT INTO snapshots(id,generation,computer_id) VALUES(%s,%s,%s)", (snap, gen, job["computer_id"]))
                c.execute(
                    "UPDATE workstation SET snapshot=%s,saved_at=now() WHERE id=%s AND operation=%s",
                    (snap, computer_id, op),
                )
            state = "ready" if provider.inspect(gen) == "ready" else "unknown"
        elif kind in ("stop", "discard"):
            if stage_name != "stopping" and kind == "stop":
                stage("saving")
                snap = provider.save(gen, True)
                with connect() as c:
                    c.execute("INSERT INTO snapshots(id,generation,computer_id) VALUES(%s,%s,%s)", (snap, gen, job["computer_id"]))
                    c.execute(
                        "UPDATE workstation SET snapshot=%s,saved_at=now(),state='stopping' WHERE id=%s AND operation=%s",
                        (snap, computer_id, op),
                    )
                stage("stopping")
            else:
                stage("stopping")
            actual = provider.inspect(gen)
            if actual == "unknown":
                raise TimeoutError("provider state unknown; refusing blind termination")
            if actual != "missing":
                provider.terminate(gen)
            if provider.inspect(gen) != "missing":
                raise TimeoutError("provider did not confirm termination")
            state = "stopped"
        else:
            raise RuntimeError("unsupported operation")
        with connect() as c:
            c.execute("UPDATE operations SET status='succeeded',stage='complete',error=NULL WHERE id=%s", (op,))
            c.execute(
                "UPDATE workstation SET state=%s,error=NULL,operation=NULL WHERE id=%s AND operation=%s",
                (state, computer_id, op),
            )
    except Exception as e:
        msg = type(e).__name__
        state = "unknown"
        try:
            if provider is not None:
                state = _actual_state(provider, gen, kind, stage_name)
        except Exception:
            # A timeout or broker outage is not evidence of absence or success.
            state = "unknown"
        with connect() as c:
            c.execute("UPDATE operations SET status='failed',stage='failed',error=%s WHERE id=%s", (msg, op))
            c.execute(
                "UPDATE workstation SET state=%s,error=%s,operation=NULL WHERE id=%s AND operation=%s",
                (state, msg, computer_id, op),
            )
    return True


def reconcile():
    with connect() as c:
        rows = c.execute(
            "SELECT * FROM workstation WHERE archived_at IS NULL AND state IN ('ready','unknown','stopping') AND operation IS NULL"
        ).fetchall()
    for w in rows:
        try:
            provider = _provider_for(w)
            actual = provider.inspect(w["generation"])
            state = {"ready": "ready", "paused": "unknown", "missing": "interrupted", "unhealthy": "unknown"}.get(actual, "unknown")
        except Exception:
            state = "unknown"
        # Never turn a stopped workstation into interrupted merely because its
        # expected runtime is absent; absence is the desired stopped condition.
        if w["state"] == "stopped" and state == "interrupted":
            state = "stopped"
        if state != w["state"]:
            with connect() as c:
                c.execute(
                    "UPDATE workstation SET state=%s WHERE id=%s AND archived_at IS NULL AND operation IS NULL AND generation=%s AND state=%s",
                    (state, w["id"], w["generation"], w["state"]),
                )


def remove_save():
    # Pending deletions survive worker restarts. Never silently retry failures.
    with connect() as c:
        row = c.execute("""SELECT s.id,w.provider FROM snapshots s
            JOIN workstation w ON w.id=s.computer_id WHERE removal='pending'
            AND NOT EXISTS (SELECT 1 FROM workstation WHERE snapshot=s.id)
            LIMIT 1 FOR UPDATE OF s SKIP LOCKED""").fetchone()
        if not row:
            return
        sid = row["id"]
        try:
            if row["provider"] == "colab":
                colab.remove_save(sid)
            else:
                raise ValueError("Unknown provider")
        except Exception:
            c.execute("UPDATE snapshots SET removal='failed' WHERE id=%s", (sid,))
        else:
            c.execute("DELETE FROM snapshots WHERE id=%s", (sid,))


if __name__ == "__main__":
    migrate()
    with connect() as lock:
        lock.autocommit = True
        lock.execute("SELECT pg_advisory_lock(772831041)")
        recover_running(lock)
        while True:
            lock.execute("SELECT 1")
            try:
                if not once():
                    remove_save()
                    reconcile()
                    time.sleep(2)
            except Exception:
                time.sleep(2)
