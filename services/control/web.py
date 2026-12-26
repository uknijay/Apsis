"""Loopback HTTPS edge for the UI, JSON API and authenticated desktop."""
from pathlib import Path
from urllib.parse import urlsplit

from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import PlainTextResponse
from starlette.staticfiles import StaticFiles

DIST = Path(__file__).resolve().parents[2] / "apps" / "web" / "dist"
MAX_BODY = 16 * 1024


class NativeEdge:
    """Apply the same origin and request limits to direct Uvicorn connections."""

    def __init__(self, app, origin):
        self.app = app
        url = urlsplit(origin)
        if url.scheme != "https" or not url.hostname or url.username or url.path or url.query or url.fragment:
            raise ValueError("ORIGIN must be an HTTPS origin without a path")
        self.authority = url.netloc.lower()
        self.policy = (
            f"default-src 'self'; connect-src 'self' wss://{self.authority}; "
            "img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; "
            "frame-ancestors 'none'; object-src 'none'; base-uri 'none'; form-action 'self'"
        )

    async def __call__(self, scope, receive, send):
        kind = scope["type"]
        if kind not in ("http", "websocket"):
            return await self.app(scope, receive, send)
        headers = Headers(scope=scope)
        if headers.get("host", "").lower() != self.authority:
            if kind == "websocket":
                return await send({"type": "websocket.close", "code": 1008})
            return await PlainTextResponse("Invalid Host", 400)(scope, receive, send)
        if kind == "websocket":
            return await self.app(scope, receive, send)

        async def secure_send(message):
            if message["type"] == "http.response.start":
                message.setdefault("headers", [])
                response = MutableHeaders(scope=message)
                response["Content-Security-Policy"] = self.policy
                response["X-Content-Type-Options"] = "nosniff"
                response["Referrer-Policy"] = "no-referrer"
                response["Cache-Control"] = "no-store"
            await send(message)

        # Bound actual bytes, including chunked bodies without Content-Length.
        body = bytearray()
        while True:
            event = await receive()
            if event["type"] == "http.disconnect":
                return
            chunk = event.get("body", b"")
            if len(body) + len(chunk) > MAX_BODY:
                return await PlainTextResponse("Request too large", 413)(scope, receive, secure_send)
            body.extend(chunk)
            if not event.get("more_body", False):
                break

        delivered = False

        async def replay():
            nonlocal delivered
            if delivered:
                return await receive()
            delivered = True
            return {"type": "http.request", "body": bytes(body), "more_body": False}

        return await self.app(scope, replay, secure_send)


def serve_ui(app, origin):
    app.add_middleware(NativeEdge, origin=origin)
    # Only the Vite output is public. Missing API paths and asset URLs stay 404.
    app.mount("/", StaticFiles(directory=DIST, html=True, check_dir=False), name="web")
