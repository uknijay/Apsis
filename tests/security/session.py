"""Loopback-only owner session checks. No lifecycle mutations."""
import http.client
import json
import os
import ssl
from pathlib import Path

port = int(os.environ.get("APSIS_TEST_PORT", "8443"))
origin = f"https://localhost:{port}"
private = Path(os.environ.get("APSIS_HOME", Path.home() / ".local/share/apsis")) / "private"
secrets = Path(os.environ.get("APSIS_SECRETS_DIR", private / ".secrets"))
tls = ssl.create_default_context(cafile=str(private / "localhost.crt"))
endpoint = "/api/v1/computers/local"


def request(route, status, body=None, cookie="", source=origin):
    conn = http.client.HTTPSConnection("localhost", port, context=tls, timeout=10)
    headers = {"Origin": source, "Cookie": cookie, "Content-Type": "application/json"}
    conn.request("GET" if body is None else "POST", route,
                 None if body is None else json.dumps(body), headers)
    response = conn.getresponse()
    response.read()
    conn.close()
    assert response.status == status, (route, response.status)
    assert response.getheader("Cache-Control") == "no-store"
    assert "frame-ancestors 'none'" in response.getheader("Content-Security-Policy", "")
    assert response.getheader("X-Content-Type-Options") == "nosniff"
    return response.getheader("Set-Cookie", "")


request("/", 200)
request(endpoint, 401)
request("/api/v1/login", 413, {"password": "x" * 17000})
request("/api/v1/login", 403, {}, source="https://invalid.example")
session = request("/api/v1/login", 200, {"password": (secrets / "owner").read_text().strip()})
assert all(value in session.lower() for value in ("secure", "httponly", "samesite=strict"))
cookie = session.split(";")[0]
request(endpoint, 200, cookie=cookie)
request("/api/v1/logout", 403, {}, cookie, source="https://invalid.example")
request("/api/v1/logout", 200, {}, cookie)
request(endpoint, 401, cookie=cookie)
print("Verified local TLS, origin checks, cookie attributes and revoked session rejection")
