# ------------------
# ServerPortal テスト
# ------------------
"""認証・設定検証・HTTP API をローカルサーバーで検証する。"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.cookiejar import CookieJar
from pathlib import Path
from urllib.parse import urlencode

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from serverportal.auth import (LoginLimiter, hash_password,
                               verify_password)
from serverportal.config import ConfigError, validate_config
from serverportal.history import HistoryStore
from serverportal.server import PortalApp, make_handler
from http.server import ThreadingHTTPServer


def make_cfg(tmp, **portal_overrides):
    portal = {
        "bind": "127.0.0.1",
        "port": 8801,
        "password_hash": hash_password("test-password-123",
                                       iterations=1000),
        "api_token_env": "SERVERPORTAL_TEST_TOKEN",
        "allow_actions": False,
        "services": ["example.service"],
        "guard_state_dir": "",
        "history_db": str(Path(tmp) / "history.sqlite3"),
        "audit_log": str(Path(tmp) / "audit.jsonl"),
        "sample_interval_seconds": 60,
    }
    portal.update(portal_overrides)
    return validate_config({"portal": portal, "peers": []})


class AuthTest(unittest.TestCase):
    def test_hash_and_verify(self):
        stored = hash_password("correct horse", iterations=1000)
        self.assertTrue(verify_password("correct horse", stored))
        self.assertFalse(verify_password("wrong", stored))
        self.assertFalse(verify_password("correct horse", "broken"))

    def test_login_limiter(self):
        limiter = LoginLimiter(max_attempts=3, window_seconds=60)
        for _ in range(3):
            limiter.record_failure("127.0.0.1")
        self.assertTrue(limiter.is_blocked("127.0.0.1"))
        limiter.record_success("127.0.0.1")
        self.assertFalse(limiter.is_blocked("127.0.0.1"))


class ConfigTest(unittest.TestCase):
    def test_non_loopback_without_password_rejected(self):
        with self.assertRaises(ConfigError):
            validate_config({"portal": {"bind": "0.0.0.0",
                                        "password_hash": ""}})

    def test_actions_require_password_and_services(self):
        with self.assertRaises(ConfigError):
            validate_config({"portal": {"bind": "127.0.0.1",
                                        "password_hash": "",
                                        "allow_actions": True,
                                        "services": ["a.service"]}})
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ConfigError):
                make_cfg(tmp, allow_actions=True, services=[])

    def test_loopback_without_password_allowed(self):
        cfg = validate_config({"portal": {"bind": "127.0.0.1",
                                          "password_hash": ""}})
        self.assertEqual(cfg["bind"], "127.0.0.1")


class HistoryTest(unittest.TestCase):
    def test_record_and_query(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = HistoryStore(str(Path(tmp) / "h.sqlite3"))
            store.record({"time": 1700000000, "cpu_percent": 10.0,
                          "memory": {"percent": 20.0},
                          "swap": {"percent": 0.0},
                          "disk": {"percent": 30.0}, "load": [0.5]})
            rows = store.query(hours=24 * 365 * 10)
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["cpu"], 10.0)


class HttpTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        os.environ["SERVERPORTAL_TEST_TOKEN"] = "peer-secret-token"
        cfg = make_cfg(self._tmp.name)
        self.app = PortalApp(cfg)
        self.server = ThreadingHTTPServer(
            ("127.0.0.1", 0), make_handler(self.app))
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(
            target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base = f"http://127.0.0.1:{self.port}"

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self._tmp.cleanup()
        os.environ.pop("SERVERPORTAL_TEST_TOKEN", None)

    def _get(self, path, opener=None, headers=None):
        request = urllib.request.Request(
            self.base + path, headers=headers or {})
        open_fn = opener.open if opener else urllib.request.urlopen
        try:
            with open_fn(request, timeout=10) as resp:
                return resp.status, resp.headers, resp.read()
        except urllib.error.HTTPError as exc:
            return exc.code, exc.headers, exc.read()

    def _login_opener(self):
        jar = CookieJar()
        opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(jar))
        data = urlencode({"password": "test-password-123"}).encode()
        request = urllib.request.Request(self.base + "/login", data=data)
        with opener.open(request, timeout=10) as resp:
            self.assertEqual(resp.status, 200)
        return opener

    def test_healthz_minimal_and_public(self):
        status, headers, body = self._get("/healthz")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body), {"status": "ok"})
        self.assertEqual(headers.get("X-Content-Type-Options"), "nosniff")

    def test_api_requires_auth(self):
        status, _h, _b = self._get("/api/v1/summary")
        self.assertEqual(status, 401)

    def test_wrong_password_rejected(self):
        data = urlencode({"password": "wrong-password"}).encode()
        request = urllib.request.Request(self.base + "/login", data=data)
        try:
            urllib.request.urlopen(request, timeout=10)
            self.fail("401 が返るはずです")
        except urllib.error.HTTPError as exc:
            self.assertEqual(exc.code, 401)

    def test_login_then_summary_and_services(self):
        opener = self._login_opener()
        status, _h, body = self._get("/api/v1/summary", opener=opener)
        self.assertEqual(status, 200)
        summary = json.loads(body)
        self.assertIn("metrics", summary)
        self.assertTrue(summary["csrf_token"])
        status2, _h2, body2 = self._get("/api/v1/services", opener=opener)
        self.assertEqual(status2, 200)
        self.assertFalse(json.loads(body2)["allow_actions"])

    def test_api_token_auth(self):
        status, _h, body = self._get(
            "/api/v1/summary",
            headers={"Authorization": "Bearer peer-secret-token"})
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["peers"], [])
        status2, _h2, _b2 = self._get(
            "/api/v1/summary",
            headers={"Authorization": "Bearer wrong"})
        self.assertEqual(status2, 401)

    def test_action_disabled_rejected(self):
        opener = self._login_opener()
        _s, _h, body = self._get("/api/v1/summary", opener=opener)
        csrf = json.loads(body)["csrf_token"]
        payload = json.dumps(
            {"action": "restart", "confirm": True}).encode()
        request = urllib.request.Request(
            self.base + "/api/v1/services/example.service/action",
            data=payload, method="POST",
            headers={"Content-Type": "application/json",
                     "X-CSRF-Token": csrf})
        try:
            opener.open(request, timeout=10)
            self.fail("403 が返るはずです")
        except urllib.error.HTTPError as exc:
            self.assertEqual(exc.code, 403)
            self.assertIn("actions_disabled",
                          exc.read().decode("utf-8"))

    def test_history_and_guard_endpoints(self):
        opener = self._login_opener()
        status, _h, body = self._get("/api/v1/history?hours=24",
                                     opener=opener)
        self.assertEqual(status, 200)
        self.assertIn("samples", json.loads(body))
        status2, _h2, body2 = self._get("/api/v1/guard", opener=opener)
        self.assertEqual(status2, 200)
        self.assertFalse(json.loads(body2)["configured"])


if __name__ == "__main__":
    unittest.main()


# ------------------
# 操作有効時の CSRF テスト
# ------------------
class ActionCsrfTest(unittest.TestCase):
    def test_action_without_csrf_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = make_cfg(tmp, allow_actions=True)
            app = PortalApp(cfg)
            server = ThreadingHTTPServer(
                ("127.0.0.1", 0), make_handler(app))
            port = server.server_address[1]
            thread = threading.Thread(
                target=server.serve_forever, daemon=True)
            thread.start()
            try:
                jar = CookieJar()
                opener = urllib.request.build_opener(
                    urllib.request.HTTPCookieProcessor(jar))
                data = urlencode(
                    {"password": "test-password-123"}).encode()
                opener.open(urllib.request.Request(
                    f"http://127.0.0.1:{port}/login", data=data),
                    timeout=10).read()
                payload = json.dumps(
                    {"action": "restart", "confirm": True}).encode()
                request = urllib.request.Request(
                    f"http://127.0.0.1:{port}"
                    "/api/v1/services/example.service/action",
                    data=payload, method="POST",
                    headers={"Content-Type": "application/json"})
                try:
                    opener.open(request, timeout=10)
                    self.fail("403 が返るはずです")
                except urllib.error.HTTPError as exc:
                    self.assertEqual(exc.code, 403)
                    self.assertIn("csrf", exc.read().decode("utf-8"))
            finally:
                server.shutdown()
                server.server_close()
