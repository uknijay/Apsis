import os
import secrets
import time
import uuid
from collections import defaultdict, deque
from contextlib import asynccontextmanager

from fastapi import Body, FastAPI, HTTPException, Request, Response

from providers.colab import client
from services.gateway.router import router as desktop_router
from .web import serve_ui
from .auth import check_password, digest, verify
from .db import connect, migrate
from .google_oidc import router as google_router

@asynccontextmanager
async def lifespan(app):
    migrate()
    yield


app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
app.include_router(google_router)
_login_attempts = defaultdict(deque)
ORIGIN = os.environ.get("ORIGIN", "https://localhost:8443")


def owner(request):
    verify(request.cookies.get("owner_session"))


def mutation(request):
    if request.headers.get("origin") != ORIGIN:
        raise HTTPException(403, "Origin denied")


@app.post("/api/v1/login")
def login(body: dict, response: Response, request: Request):
    mutation(request)
    ip = request.client.host if request.client else "unknown"
    now = time.monotonic()
    q = _login_attempts[ip]
    while q and now - q[0] > 60:
        q.popleft()
    if len(q) >= 8:
        raise HTTPException(429, "Try again later")
    q.append(now)
    check_password(str(body.get("password", "")))
    token = secrets.token_urlsafe(32)
    with connect() as c:
        c.execute(
            "INSERT INTO sessions(token_hash,expires) VALUES(%s,now()+interval '12 hours')",
            (digest(token),),
        )
    response.set_cookie(
        "owner_session",
        token,
        secure=True,
        httponly=True,
        samesite="strict",
        path="/",
        max_age=43200,
    )
    return {"ok": True}


@app.post("/api/v1/logout")
def logout(request: Request, response: Response):
    mutation(request)
    token = request.cookies.get("owner_session")
    if token:
        with connect() as c:
            c.execute(
                "UPDATE sessions SET revoked=true WHERE token_hash=%s", (digest(token),)
            )
    response.delete_cookie(
        "owner_session", path="/", secure=True, httponly=True, samesite="strict"
    )
    return {"ok": True}


@app.get("/api/v1/workstations/local")
def workstation(request: Request):
    owner(request)
    with connect() as c:
        return dict(
            c.execute(
                "SELECT state,generation,snapshot,saved_at,error,operation::text FROM workstation WHERE id='local'"
            ).fetchone()
        )


COMPUTER_FIELDS = "id,name,provider,accelerator,state,generation,snapshot,saved_at,error,operation::text,archived_at,temporary,terminal_access"
COLAB_ACCELERATORS = ("CPU", "T4", "L4", "G4", "A100", "H100")


def computer_profile(row, capabilities=None):
    if capabilities is None:
        capabilities = client.capabilities()
    available = row["provider"] == "colab" and capabilities.get("ready") is True
    return {**row, "launch_supported": available,
            "capture_limit": capabilities.get("capture_limit"),
            "usage": capabilities.get("usage"),
            "snapshot_supported": available and not row["temporary"] and capabilities.get("snapshot_supported") is True}


def validate_accelerator(provider, accelerator):
    if provider != "colab":
        raise HTTPException(400, "Only Google Colab is supported")
    if accelerator not in COLAB_ACCELERATORS:
        raise HTTPException(400, "Unsupported Colab accelerator")


@app.get("/api/v1/computers")
def computers(request: Request, include_archived: bool = False):
    owner(request)
    with connect() as c:
        rows = c.execute(
            f"SELECT {COMPUTER_FIELDS} FROM workstation WHERE archived_at IS NULL OR %s "
            "ORDER BY (archived_at IS NOT NULL), (id='local') DESC, name, id",
            (include_archived,),
        ).fetchall()
    capabilities = client.capabilities()
    return {"computers": [computer_profile(row, capabilities) for row in rows]}


@app.post("/api/v1/computers", status_code=201)
def create_computer(body: dict, request: Request):
    owner(request)
    mutation(request)
    name = body.get("name")
    if not isinstance(name, str) or not 1 <= len(name.strip()) <= 80:
        raise HTTPException(400, "Name must contain 1 to 80 characters")
    provider = body.get("provider", "colab")
    accelerator = body.get("accelerator", "CPU")
    validate_accelerator(provider, accelerator)
    temporary = body.get("temporary", False)
    if type(temporary) is not bool:
        raise HTTPException(400, "Temporary must be a boolean")
    ident = str(uuid.uuid4())
    with connect() as c:
        row = c.execute(f"INSERT INTO workstation(id,name,provider,accelerator,temporary) VALUES(%s,%s,%s,%s,%s) RETURNING {COMPUTER_FIELDS}", (ident, name.strip(), provider, accelerator, temporary)).fetchone()
    return computer_profile(row)


@app.get("/api/v1/computers/{computer_id}")
def computer(computer_id: str, request: Request):
    owner(request)
    with connect() as c:
        row = c.execute(f"SELECT {COMPUTER_FIELDS} FROM workstation WHERE id=%s", (computer_id,)).fetchone()
    if not row:
        raise HTTPException(404, "Computer not found")
    return computer_profile(row)


@app.patch("/api/v1/computers/{computer_id}")
def rename_computer(computer_id: str, body: dict, request: Request):
    owner(request)
    mutation(request)
    if not body or set(body) - {"name", "accelerator", "terminal_access"}:
        raise HTTPException(400, "Provide a name, accelerator or terminal permission")
    if "terminal_access" in body and type(body["terminal_access"]) is not bool:
        raise HTTPException(400, "Terminal permission must be a boolean")
    name = body.get("name")
    if "name" in body and (not isinstance(name, str) or not 1 <= len(name.strip()) <= 80):
        raise HTTPException(400, "Name must contain 1 to 80 characters")
    with connect() as c:
        ws = c.execute("SELECT * FROM workstation WHERE id=%s FOR UPDATE", (computer_id,)).fetchone()
        if not ws:
            raise HTTPException(404, "Computer not found")
        if ws["archived_at"] is not None:
            raise HTTPException(409, "Restore the computer before editing it")
        accelerator = body.get("accelerator", ws["accelerator"])
        if "accelerator" in body:
            validate_accelerator(ws["provider"], accelerator)
            if ws["state"] not in ("stopped", "interrupted", "failed") or ws["operation"]:
                raise HTTPException(409, "Stop the computer before changing its accelerator")
        row = c.execute(f"UPDATE workstation SET name=%s,accelerator=%s,terminal_access=%s WHERE id=%s RETURNING {COMPUTER_FIELDS}", (name.strip() if name is not None else ws["name"], accelerator, body.get("terminal_access", ws["terminal_access"]), computer_id)).fetchone()
    return computer_profile(row)


def _set_computer_archived(computer_id: str, archived: bool, request: Request):
    owner(request)
    mutation(request)
    if archived and computer_id == "local":
        raise HTTPException(409, "The default computer cannot be archived")
    with connect() as c:
        ws = c.execute("SELECT * FROM workstation WHERE id=%s FOR UPDATE", (computer_id,)).fetchone()
        if not ws:
            raise HTTPException(404, "Computer not found")
        if archived and (ws["state"] not in ("stopped", "interrupted", "failed") or ws["operation"]):
            raise HTTPException(409, "Stop the computer before archiving it")
        row = c.execute(
            "UPDATE workstation SET terminal_access=false, archived_at=CASE WHEN %s THEN COALESCE(archived_at, now()) END "
            f"WHERE id=%s RETURNING {COMPUTER_FIELDS}",
            (archived, computer_id),
        ).fetchone()
    return computer_profile(row)


@app.post("/api/v1/computers/{computer_id}/archive")
def archive_computer(computer_id: str, request: Request):
    return _set_computer_archived(computer_id, True, request)


@app.post("/api/v1/computers/{computer_id}/restore")
def restore_computer(computer_id: str, request: Request):
    return _set_computer_archived(computer_id, False, request)


@app.delete("/api/v1/computers/{computer_id}")
def delete_computer(computer_id: str, request: Request):
    archive_computer(computer_id, request)
    return {"ok": True}


@app.get("/api/v1/computers/{computer_id}/saves")
def saves(computer_id: str, request: Request):
    owner(request)
    with connect() as c:
        return c.execute("""SELECT s.id,s.committed_at,s.removal, COALESCE(s.id=w.snapshot,false) AS current
            FROM snapshots s JOIN workstation w ON w.id=s.computer_id
            WHERE w.id=%s ORDER BY committed_at DESC, s.id""", (computer_id,)).fetchall()


@app.post("/api/v1/computers/{computer_id}/remove")
def remove(computer_id: str, body: dict, request: Request):
    owner(request)
    mutation(request)
    with connect() as c:
        w = c.execute("SELECT * FROM workstation WHERE id=%s FOR UPDATE", (computer_id,)).fetchone()
        if not w:
            raise HTTPException(404, "Computer not found")
        if w["operation"] or w["state"] not in ("stopped", "interrupted", "failed"):
            raise HTTPException(409, "Stop this computer first")
        if body.get("confirm") != "DELETE " + w["name"]:
            raise HTTPException(400, "Type DELETE followed by the computer name")
        if body.get("kind") == "computer":
            if computer_id == "local" or not w["archived_at"]:
                raise HTTPException(409, "Archive this computer first")
            if w["snapshot"] or c.execute("SELECT 1 FROM snapshots WHERE computer_id=%s", (computer_id,)).fetchone():
                raise HTTPException(409, "Remove each save separately before deleting this computer")
            c.execute("DELETE FROM workstation WHERE id=%s", (computer_id,))
            return {"deleted": True}
        if body.get("kind") != "save" or not isinstance(body.get("snapshot"), str):
            raise HTTPException(400, "Choose a save")
        sid = body["snapshot"]
        if body.get("current") is not (sid == w["snapshot"]):
            raise HTTPException(409, "Refresh save history before deleting")
        if not c.execute("""UPDATE snapshots SET removal='pending' WHERE computer_id=%s AND id=%s
                AND (removal IS NULL OR removal='failed') RETURNING id""", (computer_id, sid)).fetchone():
            raise HTTPException(409, "Save unavailable")
        if w["snapshot"] == sid:
            c.execute("""UPDATE workstation SET (snapshot,saved_at)=(SELECT id,committed_at
                FROM snapshots WHERE computer_id=%s AND removal IS NULL
                ORDER BY committed_at DESC,id LIMIT 1) WHERE id=%s""", (computer_id, computer_id))
    return {"pending": True}


@app.post("/api/v1/workstations/local/desktop-ticket")
def ticket(request: Request, response: Response):
    return _issue_ticket("local", request, response, legacy=True)


@app.post("/api/v1/computers/{computer_id}/desktop-ticket")
def computer_ticket(computer_id: str, request: Request, response: Response):
    return _issue_ticket(computer_id, request, response)


def _issue_ticket(computer_id: str, request: Request, response: Response, legacy=False):
    owner(request)
    mutation(request)
    token = secrets.token_urlsafe(32)
    with connect() as c:
        ws = c.execute("SELECT generation,state,provider,archived_at FROM workstation WHERE id=%s FOR SHARE", (computer_id,)).fetchone()
        if not ws:
            raise HTTPException(404, "Computer not found")
        if ws["archived_at"] is not None:
            raise HTTPException(409, "Restore the computer before opening a desktop")
        if ws["provider"] != "colab" or not client.enabled():
            raise HTTPException(501, "Colab companion is unavailable")
        if ws["state"] != "ready":
            raise HTTPException(409, "Computer is not ready")
        c.execute(
            "INSERT INTO desktop_tickets(token_hash,expires,generation,session_hash) VALUES(%s,now()+interval '30 seconds',%s,%s)",
            (digest(token), ws["generation"], digest(request.cookies["owner_session"])),
        )
    response.set_cookie(
        "desktop_ticket" if legacy else "computer_ticket", token, secure=True, httponly=True, samesite="strict",
        path="/desktop" if legacy else f"/desktop/{computer_id}", max_age=30,
    )
    return {"expires_in": 30}


@app.post("/api/v1/workstations/local/{action}", status_code=202)
def enqueue(action: str, request: Request):
    return enqueue_computer("local", action, request, None)


@app.post("/api/v1/computers/{computer_id}/{action}", status_code=202)
def enqueue_computer(computer_id: str, action: str, request: Request, body: dict | None = Body(default=None)):
    owner(request)
    mutation(request)
    if action not in ("start", "snapshot", "stop"):
        raise HTTPException(404, "Not found")
    if body and body.get("accelerator") is not None:
        raise HTTPException(400, "Change hardware in computer settings before starting")
    try:
        key = uuid.UUID(request.headers.get("Idempotency-Key", ""))
    except ValueError:
        raise HTTPException(400, "Idempotency-Key must be a UUID")
    with connect() as c:
        c.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", (str(key),))
        ws = c.execute("SELECT * FROM workstation WHERE id=%s FOR UPDATE", (computer_id,)).fetchone()
        if not ws:
            raise HTTPException(404, "Computer not found")
        if ws["archived_at"] is not None:
            raise HTTPException(409, "Restore the computer before running an operation")
        if ws["provider"] != "colab" or not client.enabled():
            raise HTTPException(501, "Colab companion is unavailable")
        if ws["provider"] == "colab":
            if action == "snapshot" and (ws["temporary"] or not client.snapshot_enabled()):
                raise HTTPException(501, "Colab snapshots are unavailable")
            if action == "stop" and (ws["temporary"] or not client.snapshot_enabled()):
                if body and body.get("discard") is True:
                    action = "discard"
                else:
                    raise HTTPException(409, "Confirm stopping without saving")
        old = c.execute("SELECT id,kind,computer_id FROM operations WHERE idem=%s", (key,)).fetchone()
        if old and (old["kind"] != action or old["computer_id"] != computer_id):
            raise HTTPException(409, "Idempotency key already used")
        if old:
            return {"operation": str(old["id"])}
        allowed = {"start": ("stopped", "interrupted", "failed"), "stop": ("ready",), "snapshot": ("ready",), "discard": ("ready",)}
        if ws["operation"] or ws["state"] not in allowed[action]:
            raise HTTPException(409, "Invalid state for operation")
        gen = c.execute("SELECT nextval('runtime_generation') AS generation").fetchone()["generation"] if action == "start" else ws["generation"]
        op = uuid.uuid4()
        c.execute(
            "INSERT INTO operations(id,idem,kind,generation,computer_id) VALUES(%s,%s,%s,%s,%s)",
            (op, key, action, gen, computer_id),
        )
        c.execute(
            "UPDATE workstation SET operation=%s,state=CASE WHEN %s='start' THEN 'starting' WHEN %s IN ('stop','discard') THEN 'stopping' ELSE state END,generation=%s,error=NULL WHERE id=%s",
            (op, action, action, gen, computer_id),
        )
    return {"operation": str(op)}


@app.get("/api/v1/operations/{op}")
def operation(op: uuid.UUID, request: Request):
    owner(request)
    with connect() as c:
        row = c.execute(
            """SELECT o.status,o.stage,o.error,o.generation,w.provider,
                   EXTRACT(EPOCH FROM now()-o.created_at)::int AS elapsed
            FROM operations o LEFT JOIN workstation w ON w.id=o.computer_id WHERE o.id=%s""", (op,)
        ).fetchone()
    if not row:
        raise HTTPException(404, "Operation not found")
    result = dict(row)
    if row["provider"] == "colab" and row["status"] == "running":
        progress = client.capabilities().get("progress")
        if isinstance(progress, list) and len(progress) == 2 and progress[0] == row["generation"]:
            result["stage"] = progress[1]
    return result


app.include_router(desktop_router)
serve_ui(app, ORIGIN)
