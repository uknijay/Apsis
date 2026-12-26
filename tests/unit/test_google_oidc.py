import unittest
from contextlib import contextmanager
from http.cookies import SimpleCookie
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

from starlette.requests import Request

from services.control import google_oidc as oidc


def request_with_binding(binding=""):
    headers = [(b"cookie", f"{oidc.COOKIE}={binding}".encode())] if binding else []
    return Request({"type": "http", "method": "GET", "path": "/",
                    "headers": headers, "query_string": b""})


class GoogleOidcTests(unittest.TestCase):
    def test_configuration_requires_subject_and_exact_redirect(self):
        env = {
            "GOOGLE_OIDC_CLIENT_ID": "client",
            "GOOGLE_OIDC_CLIENT_SECRET": "secret",
            "GOOGLE_OIDC_CLIENT_SECRET_FILE": "",
            "GOOGLE_OIDC_OWNER_SUB": "",
            "ORIGIN": "https://example.test",
            "GOOGLE_OIDC_REDIRECT_URI": "https://example.test/api/v1/auth/google/callback",
        }
        with patch.dict("os.environ", env):
            self.assertIsNone(oidc.config())
            with patch.dict("os.environ", {"GOOGLE_OIDC_OWNER_SUB": "123"}):
                self.assertIsNotNone(oidc.config())
                with patch.dict("os.environ", {"GOOGLE_OIDC_REDIRECT_URI": "https://evil.test/callback"}):
                    self.assertIsNone(oidc.config())

    def test_identity_checks_subject_and_nonce(self):
        with patch.object(oidc.id_token, "verify_oauth2_token", return_value={"sub": "123", "nonce": "abc"}):
            self.assertTrue(oidc.verify_identity("token", "client", "abc", "123"))
            self.assertFalse(oidc.verify_identity("token", "client", "wrong", "123"))
            self.assertFalse(oidc.verify_identity("token", "client", "abc", "456"))

    def test_flow_binding_and_single_use(self):
        rows = {}
        class DB:
            def execute(self, sql, args=()):
                if sql.startswith("SELECT count(*)"):
                    self.row = {"count": len(rows)}
                if sql.startswith("INSERT INTO oauth_attempts"):
                    rows[args[0]] = dict(binding=args[1], nonce=args[2], verifier=args[3])
                if sql.startswith("DELETE FROM oauth_attempts WHERE state_hash"):
                    row = rows.get(args[0])
                    self.row = rows.pop(args[0]) if row and row["binding"] == args[1] else None
                return self
            def fetchone(self):
                return self.row

        @contextmanager
        def connect():
            yield DB()

        with patch.object(oidc, "connect", connect), \
             patch.object(oidc, "config", return_value=("client", "secret", "123", "https://example.test/api/v1/auth/google/callback")), \
             patch.object(oidc.requests, "post") as post, \
             patch.object(oidc, "verify_identity", return_value=True):
            post.return_value.json.return_value = {"id_token": "token"}
            start = oidc.start()
            query = parse_qs(urlparse(start.headers["location"]).query)
            self.assertEqual(query["code_challenge_method"], ["S256"])
            self.assertTrue(query["nonce"])
            cookie = SimpleCookie()
            cookie.load(start.headers["set-cookie"])
            binding = cookie[oidc.COOKIE].value
            state = query["state"][0]
            denied = oidc.callback(request_with_binding(), state, "code")
            self.assertIn("auth_error", denied.headers["location"])
            denied = oidc.callback(request_with_binding("wrong"), state, "code")
            self.assertIn("auth_error", denied.headers["location"])
            success = oidc.callback(request_with_binding(binding), state, "code")
            self.assertEqual(success.headers["location"], "/")
            self.assertTrue(any("owner_session=" in value for value in success.headers.getlist("set-cookie")))
            replay = oidc.callback(request_with_binding(binding), state, "code")
            self.assertIn("auth_error", replay.headers["location"])
            post.assert_called_once()


if __name__ == "__main__":
    unittest.main()
