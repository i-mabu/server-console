# ------------------
# 1.1.0 改善のテスト
# ------------------
"""set-password / doctor / ロック / ローテーション / 検証強化を検証する。"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import re
import stat
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from serverguard import state as guard_state
from serverguard.config import ConfigError as GuardConfigError
from serverguard.config import validate_config as guard_validate
from serverguard.doctor import run_doctor as guard_doctor
from serverguard.notify import send_test_notifications
from serverguard.runner import run_once
from serverportal.auth import hash_password, verify_password
from serverportal.config import ConfigError as PortalConfigError
from serverportal.config import validate_config as portal_validate
from serverportal.doctor import run_doctor as portal_doctor
from serverportal.history import HistoryStore
from serverportal.metrics import redact_command
from serverportal.password_config import set_password_in_config
from serverportal.peers import fetch_peers


class SetPasswordTest(unittest.TestCase):
    def test_preserves_comments_backup_and_mode(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "portal.toml"
            path.write_text(
                '# 大切なコメント\n[portal]\nbind = "127.0.0.1"\n'
                'password_hash = ""\n# 末尾コメント\n',
                encoding="utf-8")
            os.chmod(path, 0o640)
            backup = set_password_in_config(path, "new-password-123")
            text = path.read_text(encoding="utf-8")
            self.assertIn("# 大切なコメント", text)
            self.assertIn("# 末尾コメント", text)
            self.assertTrue(backup.is_file())
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o640)
            cfg = portal_validate({"portal": {
                "bind": "127.0.0.1",
                "password_hash": re.search(
                    r'password_hash = "([^"]+)"', text).group(1)}})
            self.assertTrue(verify_password(
                "new-password-123", cfg["password_hash"]))

    def test_inserts_when_missing_and_rejects_short(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "portal.toml"
            path.write_text('[portal]\nbind = "127.0.0.1"\n',
                            encoding="utf-8")
            set_password_in_config(path, "long-enough-1")
            self.assertIn("password_hash", path.read_text())
            with self.assertRaises(Exception):
                set_password_in_config(path, "short")


class PortalConfigHardeningTest(unittest.TestCase):
    def test_invalid_hash_rejected_even_on_loopback(self):
        with self.assertRaises(PortalConfigError):
            portal_validate({"portal": {"bind": "127.0.0.1",
                                        "password_hash": "broken"}})

    def test_unknown_key_warns_not_fails(self):
        cfg = portal_validate({"portal": {
            "bind": "127.0.0.1", "password_hash": "",
            "allow_action": True}})
        self.assertTrue(any("allow_action" in w
                            for w in cfg["warnings"]))

    def test_bool_port_and_bad_retention_rejected(self):
        with self.assertRaises(PortalConfigError):
            portal_validate({"portal": {"port": True}})
        with self.assertRaises(PortalConfigError):
            portal_validate({"portal": {"history_retention_days": -1}})

    def test_peer_url_credentials_rejected(self):
        with self.assertRaises(PortalConfigError):
            portal_validate({"portal": {}, "peers": [
                {"name": "p", "url": "http://user:pw@127.0.0.1:8802"}]})

    def test_unit_name_injection_rejected(self):
        with self.assertRaises(PortalConfigError):
            portal_validate({"portal": {"services": ["--help"]}})

    def test_old_config_still_valid(self):
        cfg = portal_validate({"portal": {
            "bind": "127.0.0.1", "port": 8801,
            "password_hash": hash_password("old-password-1",
                                           iterations=1000),
            "services": ["example.service"]}})
        self.assertEqual(cfg["peer_timeout_seconds"], 3.0)
        self.assertEqual(cfg["cookie_secure"], False)


class GuardConfigHardeningTest(unittest.TestCase):
    def test_unknown_key_warns(self):
        cfg = guard_validate({
            "guard": {"state_dir": "/tmp/x", "cooldwon_seconds": 5},
            "checks": [{"name": "d", "type": "disk"}]})
        self.assertTrue(cfg["warnings"])

    def test_unit_injection_rejected(self):
        with self.assertRaises(GuardConfigError):
            guard_validate({"checks": [
                {"name": "s", "type": "systemd", "unit": "--help"}]})

    def test_old_config_still_valid(self):
        cfg = guard_validate({
            "guard": {"state_dir": "/tmp/x"},
            "checks": [{"name": "d", "type": "disk", "path": "/"}]})
        self.assertEqual(cfg["events_max_bytes"], 5_000_000)


class GuardReliabilityTest(unittest.TestCase):
    def _cfg(self, tmp, **guard_over):
        guard = {"state_dir": tmp, "failure_threshold": 1,
                 "cooldown_seconds": 0}
        guard.update(guard_over)
        return guard_validate({
            "guard": guard,
            "checks": [{"name": "d", "type": "disk", "path": "/",
                        "threshold_percent": 100}],
            "notifications": []})

    def test_lock_blocks_overlap(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = self._cfg(tmp)
            with guard_state.run_lock(tmp):
                with self.assertRaises(guard_state.AlreadyRunningError):
                    run_once(cfg)

    def test_events_rotation(self):
        with tempfile.TemporaryDirectory() as tmp:
            for i in range(10):
                guard_state.append_event(
                    tmp, {"event": "failure", "check": "d",
                          "detail": "x" * 50},
                    max_bytes=200, keep=2)
            self.assertTrue((Path(tmp) / "events.jsonl.1").is_file())
            events = guard_state.load_events(tmp, limit=5)
            self.assertEqual(len(events), 5)

    def test_corrupt_state_quarantined(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "state.json").write_text("{broken",
                                               encoding="utf-8")
            cfg = self._cfg(tmp)
            report = run_once(cfg)
            self.assertTrue(report["ok"])
            self.assertTrue(list(Path(tmp).glob("state.json.corrupt-*")))
            self.assertTrue(any(e["event"] == "state_recovered"
                                for e in report["events"]))

    def test_tampered_state_numbers_do_not_crash(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "state.json").write_text(json.dumps({
                "version": 1, "checks": {"d": {
                    "status": "down", "consecutive_failures": "x",
                    "action_count": None, "last_notified_at": "y"}}}),
                encoding="utf-8")
            report = run_once(self._cfg(tmp))
            self.assertTrue(report["ok"])


class DoctorTest(unittest.TestCase):
    def test_portal_doctor_runs(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = portal_validate({"portal": {
                "bind": "127.0.0.1", "password_hash": "",
                "history_db": str(Path(tmp) / "h.sqlite3"),
                "audit_log": str(Path(tmp) / "a.jsonl")}})
            results = portal_doctor(cfg, str(Path(tmp) / "none.toml"))
            self.assertTrue(results)
            self.assertTrue(all(r["level"] in ("ok", "warn", "error")
                                for r in results))

    def test_guard_doctor_runs(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = guard_validate({
                "guard": {"state_dir": tmp},
                "checks": [{"name": "d", "type": "disk"}]})
            results = guard_doctor(cfg, str(Path(tmp) / "none.toml"))
            self.assertTrue(any(r["name"] == "最終実行" for r in results))


class HistoryDownsampleTest(unittest.TestCase):
    def test_query_keeps_latest(self):
        import time as time_mod
        with tempfile.TemporaryDirectory() as tmp:
            store = HistoryStore(str(Path(tmp) / "h.sqlite3"))
            now = int(time_mod.time())
            for i in range(3000):
                store.record({"time": now - 3000 + i, "cpu_percent": 1.0,
                              "memory": {"percent": 2.0},
                              "swap": {"percent": 0.0},
                              "disk": {"percent": 3.0}, "load": [0.1]})
            rows = store.query(hours=2)
            self.assertLessEqual(len(rows), 1001)
            self.assertEqual(rows[-1]["ts"], now - 1)
            self.assertGreater(store.prune(0.00001), 0)


class RedactionAndPeersTest(unittest.TestCase):
    def test_redact_command(self):
        masked = redact_command(
            "app --token abc --api-key=xyz https://u:pw@host/x")
        self.assertNotIn("abc", masked)
        self.assertNotIn("xyz", masked)
        self.assertNotIn("pw@", masked)

    def test_peer_redirect_not_followed(self):
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(302)
                self.send_header("Location", "http://127.0.0.1:9/x")
                self.end_headers()

            def log_message(self, *args):
                pass

        server = HTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever,
                                  daemon=True)
        thread.start()
        try:
            port = server.server_address[1]
            results = fetch_peers(
                [{"name": "p", "url": f"http://127.0.0.1:{port}"}],
                timeout=2)
            self.assertFalse(results[0]["ok"])
            self.assertIn("リダイレクト", results[0]["error"])
        finally:
            server.shutdown()
            server.server_close()

    def test_test_notification_sends(self):
        received = []

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                length = int(self.headers.get("Content-Length", "0"))
                received.append(self.rfile.read(length))
                self.send_response(204)
                self.end_headers()

            def log_message(self, *args):
                pass

        server = HTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever,
                                  daemon=True)
        thread.start()
        try:
            port = server.server_address[1]
            messages = send_test_notifications([{
                "type": "generic",
                "url": f"http://127.0.0.1:{port}/hook",
                "events": ["failure"]}])
            self.assertEqual(len(received), 1)
            self.assertIn("通知しました", messages[0])
        finally:
            server.shutdown()
            server.server_close()


class WebScriptTest(unittest.TestCase):
    def test_inline_script_syntax(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("node がありません")
        from serverportal.web import INDEX_HTML
        script = INDEX_HTML.rsplit("<script>", 1)[1].split("</script>")[0]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "portal.js"
            path.write_text(script, encoding="utf-8")
            proc = subprocess.run([node, "--check", str(path)],
                                  capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0, proc.stderr)


if __name__ == "__main__":
    unittest.main()
