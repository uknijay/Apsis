import asyncio
import hashlib
import hmac
import os
from pathlib import Path

from fastapi import HTTPException

from .db import connect


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def check_password(password):
    try:
        directory = Path(os.environ.get("APSIS_SECRETS_DIR", "~/.local/share/apsis/private/.secrets")).expanduser()
        expected = (directory / "owner").read_text(encoding="utf-8").strip()
    except OSError:
        expected = os.environ.get("OWNER_PASSWORD", "")
    if not expected or not hmac.compare_digest(password.encode(), expected.encode()):
        raise HTTPException(401, "Invalid credentials")


def verify(cookie):
    if not cookie:
        raise HTTPException(401, "Authentication required")
    with connect() as c:
        row = c.execute(
            "SELECT 1 FROM sessions WHERE token_hash=%s AND revoked=false AND expires>now()",
            (digest(cookie),),
        ).fetchone()
    if not row:
        raise HTTPException(401, "Authentication required")
    return digest(cookie)


async def consume(websocket, computer_id=None):
    token = websocket.cookies.get("desktop_ticket" if computer_id is None else "computer_ticket")
    session = websocket.cookies.get("owner_session")
    if not token or not session:
        raise ValueError("ticket required")
    sh = digest(session)
    th = digest(token)
    with connect() as c:
        row = c.execute(
            "UPDATE desktop_tickets SET used=true WHERE token_hash=%s AND session_hash=%s AND used=false AND expires>now() AND EXISTS(SELECT 1 FROM workstation WHERE id=%s AND provider='colab' AND archived_at IS NULL AND state='ready' AND generation=desktop_tickets.generation) AND EXISTS(SELECT 1 FROM sessions WHERE token_hash=%s AND revoked=false AND expires>now()) RETURNING generation",
            (th, sh, computer_id or "local", sh),
        ).fetchone()
    if not row:
        raise ValueError("invalid ticket")
    return row["generation"]


def _viewer_allowed(session_hash, generation, computer_id):
    # One transaction checks both revocation and the exact active generation.
    with connect() as c:
        return bool(c.execute(
            """SELECT 1 FROM workstation
               WHERE id=%s AND provider='colab' AND archived_at IS NULL
               AND state='ready' AND generation=%s
               AND EXISTS (SELECT 1 FROM sessions
                   WHERE token_hash=%s AND revoked=false AND expires>now())""",
            (computer_id, generation, session_hash),
        ).fetchone())


async def valid(websocket, generation, computer_id="local"):
    session = websocket.cookies.get("owner_session")
    if not session:
        return False
    # Keep synchronous database work off the event loop carrying desktop frames.
    try:
        return await asyncio.to_thread(_viewer_allowed, digest(session), generation, computer_id)
    except Exception:
        return False
