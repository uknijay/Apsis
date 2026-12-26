"""Native HTTP request limits and origin isolation without an external proxy."""
import unittest

from services.control.web import MAX_BODY, NativeEdge


class EdgeTests(unittest.IsolatedAsyncioTestCase):
    async def request(self, chunks, *, host=b"localhost:8443", kind="http"):
        sent = []
        received = []
        parts = iter(chunks)

        async def receive():
            return next(parts)

        async def send(event):
            sent.append(event)

        async def app(scope, receive, send):
            received.append((await receive())["body"])
            await send({"type": "http.response.start", "status": 200})

        edge = NativeEdge(app, "https://localhost:8443")
        await edge({"type": kind, "headers": [(b"host", host)]}, receive, send)
        return sent[0], received

    async def test_no_proxy_headers_and_body_replay(self):
        response, bodies = await self.request([
            {"type": "http.request", "body": b"part", "more_body": True},
            {"type": "http.request", "body": b"two"},
        ])
        self.assertEqual(bodies, [b"parttwo"])
        headers = dict(response["headers"])
        self.assertEqual(headers[b"cache-control"], b"no-store")
        self.assertEqual(headers[b"referrer-policy"], b"no-referrer")
        self.assertIn(b"frame-ancestors 'none'", headers[b"content-security-policy"])
        self.assertIn(b"wss://localhost:8443", headers[b"content-security-policy"])

    async def test_chunked_overflow_never_reaches_api(self):
        response, bodies = await self.request([
            {"type": "http.request", "body": b"x" * MAX_BODY, "more_body": True},
            {"type": "http.request", "body": b"x"},
        ])
        self.assertEqual(response["status"], 413)
        self.assertEqual(bodies, [])

    async def test_host_rejection_precedes_routing(self):
        response, _ = await self.request([], host=b"unrelated.example")
        self.assertEqual(response["status"], 400)
        response, _ = await self.request([], host=b"unrelated.example", kind="websocket")
        self.assertEqual(response["code"], 1008)
