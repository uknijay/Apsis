"""Google authorization-code sign-in for the single configured owner."""
import base64
import hashlib
import hmac
import os
import secrets
from pathlib import Path
from urllib.parse import urlencode, urlsplit

import requests
from fastapi import APIRouter, Request
from fastapi.responses import RedirectResponse
from google.auth.transport.requests import Request as GoogleRequest
from google.oauth2 import id_token

from .auth import digest
from .db import connect

router = APIRouter()
COOKIE = "__Host-google_oauth"


def config():
    client = os.environ.get("GOOGLE_OIDC_CLIENT_ID", "").strip()
    secret_file = os.environ.get("GOOGLE_OIDC_CLIENT_SECRET_FILE", "")
    try:
        secret = (Path(secret_file).read_text().strip() if secret_file else
                  os.environ.get("GOOGLE_OIDC_CLIENT_SECRET", "").strip())
    except OSError:
        return None
    subject = os.environ.get("GOOGLE_OIDC_OWNER_SUB", "").strip()
    origin = os.environ.get("ORIGIN", "https://localhost:8443").rstrip("/")
    redirect = os.environ.get("GOOGLE_OIDC_REDIRECT_URI", "").strip()
    try:
        parsed = urlsplit(origin)
        valid_origin = (
            parsed.scheme == "https" and bool(parsed.hostname)
            and parsed.username is None and parsed.password is None
            and not parsed.path and not parsed.query and not parsed.fragment
            and parsed.port != 0
        )
    except ValueError:
        valid_origin = False
    if not all((client, secret, subject, redirect)) or not valid_origin:
        return None
    if redirect != origin + "/api/v1/auth/google/callback":
        return None
    return client, secret, subject, redirect


def clear_cookie(response):
    response.delete_cookie(COOKIE, path="/", secure=True, httponly=True, samesite="lax")
    return response


def failure():
    return clear_cookie(RedirectResponse("/?auth_error=google", status_code=303))


@router.get("/api/v1/auth/config")
def auth_config():
    return {"google_enabled": config() is not None}


@router.get("/api/v1/auth/google")
def start():
    settings = config()
    if not settings:
        return failure()
    client, _, _, redirect = settings
    state = secrets.token_urlsafe(32)
    binding = secrets.token_urlsafe(32)
    nonce = secrets.token_urlsafe(32)
    verifier = secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    with connect() as c:
        c.execute("SELECT pg_advisory_xact_lock(772831043)")
        c.execute("DELETE FROM oauth_attempts WHERE expires <= now()")
        count = c.execute("SELECT count(*) AS count FROM oauth_attempts").fetchone()["count"]
        if count >= 32:
            return failure()
        c.execute(
            "INSERT INTO oauth_attempts(state_hash,binding_hash,nonce,verifier,expires) VALUES(%s,%s,%s,%s,now()+interval '10 minutes')",
            (digest(state), digest(binding), nonce, verifier),
        )
    url = "https://accounts.google.com/o/oauth2/v2/auth?" + urlencode({
        "client_id": client, "redirect_uri": redirect, "response_type": "code",
        "scope": "openid", "state": state, "nonce": nonce,
        "code_challenge": challenge, "code_challenge_method": "S256",
        "prompt": "select_account",
    })
    response = RedirectResponse(url, status_code=303)
    response.set_cookie(COOKIE, binding, secure=True, httponly=True, samesite="lax", path="/", max_age=600)
    response.headers["Cache-Control"] = "no-store"
    return response


def verify_identity(token, client, nonce, subject):
    claims = id_token.verify_oauth2_token(token, GoogleRequest(), audience=client)
    return (
        isinstance(claims.get("sub"), str)
        and hmac.compare_digest(claims["sub"].encode(), subject.encode())
        and isinstance(claims.get("nonce"), str)
        and hmac.compare_digest(claims["nonce"].encode(), nonce.encode())
    )


@router.get("/api/v1/auth/google/callback")
def callback(request: Request, state: str = "", code: str = ""):
    settings = config()
    binding = request.cookies.get(COOKIE)
    if not settings or not binding or not state or not code:
        return failure()
    client, secret, subject, redirect = settings
    with connect() as c:
        attempt = c.execute(
            "DELETE FROM oauth_attempts WHERE state_hash=%s AND binding_hash=%s AND expires>now() RETURNING nonce,verifier",
            (digest(state), digest(binding)),
        ).fetchone()
    if not attempt:
        return failure()
    try:
        result = requests.post(
            "https://oauth2.googleapis.com/token",
            data={"grant_type": "authorization_code", "code": code, "client_id": client,
                  "client_secret": secret, "redirect_uri": redirect,
                  "code_verifier": attempt["verifier"]},
            timeout=15,
        )
        result.raise_for_status()
        if not verify_identity(result.json()["id_token"], client, attempt["nonce"], subject):
            return failure()
    except Exception:
        # Never return provider errors or tokens to the browser.
        return failure()
    token = secrets.token_urlsafe(32)
    with connect() as c:
        c.execute(
            "INSERT INTO sessions(token_hash,expires) VALUES(%s,now()+interval '12 hours')",
            (digest(token),),
        )
    response = clear_cookie(RedirectResponse("/", status_code=303))
    response.set_cookie("owner_session", token, secure=True, httponly=True, samesite="strict", path="/", max_age=43200)
    response.headers["Cache-Control"] = "no-store"
    return response
