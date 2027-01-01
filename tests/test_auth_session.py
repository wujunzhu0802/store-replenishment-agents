"""Tests for resilient session transport and persistence."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from server import auth
from server.app import app


class TestAuthSession(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.sessions = Path(self.tmp.name) / "auth_sessions.json"
        self.patcher = patch.object(auth, "SESSIONS_PATH", self.sessions)
        self.patcher.start()
        with auth._lock:
            auth._sessions.clear()
        self.client = TestClient(app)

    def tearDown(self):
        self.patcher.stop()
        with auth._lock:
            auth._sessions.clear()
        self.tmp.cleanup()

    def _login(self):
        resp = self.client.post("/api/auth/login", json={"username": "manager", "password": "123456"})
        self.assertEqual(resp.status_code, 200)
        return resp

    def test_multi_transport_me(self):
        resp = self._login()
        token = resp.json()["token"]
        self.assertIn(auth.SESSION_COOKIE, resp.cookies)

        self.assertEqual(self.client.get("/api/auth/me", headers={"Authorization": "Bearer " + token}).status_code, 200)
        cookie_client = TestClient(app)
        cookie_client.cookies.set(auth.SESSION_COOKIE, token)
        self.assertEqual(cookie_client.get("/api/auth/me").status_code, 200)
        self.assertEqual(TestClient(app).get("/api/auth/me", params={"token": token}).status_code, 200)

    def test_session_info_reports_transport(self):
        token = self._login().json()["token"]
        via_header = self.client.get("/api/auth/session-info", headers={"Authorization": "Bearer " + token}).json()
        self.assertTrue(via_header["authenticated"])
        self.assertIn(via_header["via"], ("cookie", "header"))
        via_query = TestClient(app).get("/api/auth/session-info", params={"token": token}).json()
        self.assertTrue(via_query["authenticated"])
        self.assertEqual(via_query["via"], "query")
        via_header_only = TestClient(app).get("/api/auth/session-info", headers={"Authorization": "Bearer " + token}).json()
        self.assertEqual(via_header_only["via"], "header")

    def test_session_persists_across_process_reload(self):
        token = self._login().json()["token"]
        with auth._lock:
            auth._sessions.clear()
        self.assertIsNotNone(auth.verify(token))
        self.assertEqual(TestClient(app).get("/api/auth/me", params={"token": token}).status_code, 200)

    def test_invalid_token_rejected(self):
        self.assertEqual(self.client.get("/api/auth/me", headers={"Authorization": "Bearer bogus"}).status_code, 401)
        self.assertEqual(self.client.post("/api/master/stores",
                         json={"code": "X1", "name": "X", "role": "本店", "transfer_group": "X", "transferable": True},
                         params={"token": "bogus"}).status_code, 401)

    def test_proxy_overwritten_authorization_does_not_break_session(self):
        token = self._login().json()["token"]
        # 托管预览代理会把 Authorization 改写成 sit_... 平台令牌
        overwritten = {"Authorization": "Bearer sit_ht0a_platform_token_1234567890"}
        self.assertEqual(self.client.get("/api/auth/me", headers=overwritten, params={"token": token}).status_code, 200)
        info = TestClient(app).get("/api/auth/session-info", headers=overwritten, params={"token": token}).json()
        self.assertTrue(info["authenticated"])
        self.assertEqual(info["via"], "query")
        cookie_client = TestClient(app)
        cookie_client.cookies.set(auth.SESSION_COOKIE, token)
        self.assertEqual(cookie_client.get("/api/auth/me", headers=overwritten).status_code, 200)

    def test_logout_invalidates_all_transports(self):
        token = self._login().json()["token"]
        resp = self.client.post("/api/auth/logout", headers={"Authorization": "Bearer " + token})
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(self.client.get("/api/auth/me", headers={"Authorization": "Bearer " + token}).status_code, 401)
        self.assertEqual(TestClient(app).get("/api/auth/me", params={"token": token}).status_code, 401)
        self.assertNotIn(auth.SESSION_COOKIE, resp.cookies)


if __name__ == "__main__":
    unittest.main()
