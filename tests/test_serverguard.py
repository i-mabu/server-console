# ------------------
# ServerGuard テスト
# ------------------
"""標準ライブラリ unittest によるテスト。ネットワーク外部接続は使わず、
ローカル HTTP サーバーと一時ファイルで検証する。"""

from __future__ import annotations

import json
import os
import socket
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from serverguard import checks, state as state_mod
from serverguard.config import ConfigError, validate_config
from serverguard.notify import send_notifications
from serverguard.runner import run_once


def make_cfg(check_list, state_dir, **overrides):
    raw = {"guard": {"state_dir": state_dir, "failure_threshold": 1,
                     "cooldown_seconds": 0},
           "checks": check_list, "notifications": []}
    raw["guard"].update(overrides)
    return validate_config(raw)


class ConfigTest(unittest.TestCase):
    def test_valid_minimal(self):
        cfg = make_cfg([{"name": "d", "type": "disk", "path": "/"}],
                       "/tmp/x")
        self.assertEqual(len(cfg["checks"]), 1)

    def test_unknown_type_rejected(self):
        with self.assertRaises(ConfigError):
            make_cfg([{"name": "x", "type": "nope"}], "/tmp/x")

    def test_duplicate_name_rejected(self):
        with self.assertRaises(ConfigError):
            make_cfg([{"name": "d", "type": "disk"},
                      {"name": "d", "type": "memory"}], "/tmp/x")

    def test_empty_checks_rejected(self):
        with self.assertRaises(ConfigError):
            make_cfg([], "/tmp/x")

    def test_command_argv_must_be_list(self):
        with self.assertRaises(ConfigError):
            make_cfg([{"name": "c", "type": "command",
                       "argv": "echo hi"}], "/tmp/x")

    def test_notification_needs_url_or_env(self):
        with self.assertRaises(ConfigError):
            validate_config({
                "checks": [{"name": "d", "type": "disk"}],
                "notifications": [{"type": "discord"}]})


class ChecksTest(unittest.TestCase):
    def test_disk_ok(self):
        ok, _detail, value = checks.run_check(
            {"name": "d", "type": "disk", "path": "/",
             "threshold_percent": 100})
        self.assertTrue(ok)
        self.assertIsNotNone(value)

    def test_memory_and_swap_and_load(self):
        for ctype, extra in (("memory", {"threshold_percent": 100}),
                             ("swap", {"threshold_percent": 100}),
                             ("load", {"threshold_per_cpu": 1000}),
                             ("inode", {"path": "/",
                                        "threshold_percent": 100}),
                             ("cpu", {"threshold_percent": 100,
                                      "sample_seconds": 0.05})):
            ok, _d, _v = checks.run_check(
                {"name": ctype, "type": ctype, **extra})
            self.assertTrue(ok, ctype)

    def test_process_self_pattern(self):
        ok, _d, _v = checks.run_check(
            {"name": "p", "type": "process", "pattern": "python"})
        self.assertTrue(ok)

    def test_process_missing(self):
        ok, _d, _v = checks.run_check(
            {"name": "p", "type": "process",
             "pattern": "definitely-not-running-xyz-123"})
        self.assertFalse(ok)

    def test_tcp_connect_and_listen(self):
        listener = socket.socket()
        listener.bind(("127.0.0.1", 0))
        listener.listen(1)
        port = listener.getsockname()[1]
        try:
            ok, _d, _v = checks.run_check(
                {"name": "t", "type": "tcp_connect",
                 "host": "127.0.0.1", "port": port})
            self.assertTrue(ok)
            ok2, _d2, _v2 = checks.run_check(
                {"name": "l", "type": "tcp_listen", "port": port})
            self.assertTrue(ok2)
        finally:
            listener.close()

    def test_file_size_and_age(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "log.txt"
            target.write_text("hello")
            ok, _d, _v = checks.run_check(
                {"name": "f", "type": "file_size",
                 "path": str(target), "max_bytes": 100})
            self.assertTrue(ok)
            ok2, _d2, _v2 = checks.run_check(
                {"name": "f2", "type": "file_size",
                 "path": str(target), "max_bytes": 1})
            self.assertFalse(ok2)
            ok3, _d3, _v3 = checks.run_check(
                {"name": "f3", "type": "file_age",
                 "path": str(target), "max_age_seconds": 3600})
            self.assertTrue(ok3)

    def test_command_exit_code(self):
        ok, _d, _v = checks.run_check(
            {"name": "c", "type": "command",
             "argv": [sys.executable, "-c", "raise SystemExit(0)"]})
        self.assertTrue(ok)
        ok2, _d2, _v2 = checks.run_check(
            {"name": "c2", "type": "command",
             "argv": [sys.executable, "-c", "raise SystemExit(3)"]})
        self.assertFalse(ok2)

    def test_http_keyword(self):
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                body = b"status ok"
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                return

        server = HTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            port = server.server_address[1]
            ok, _d, _v = checks.run_check(
                {"name": "h", "type": "http",
                 "url": f"http://127.0.0.1:{port}/",
                 "expect_status": 200, "keyword": "ok"})
            self.assertTrue(ok)
            ok2, _d2, _v2 = checks.run_check(
                {"name": "h2", "type": "http",
                 "url": f"http://127.0.0.1:{port}/",
                 "expect_status": 200, "keyword": "missing"})
            self.assertFalse(ok2)
        finally:
            server.shutdown()


class RunnerTest(unittest.TestCase):
    def test_failure_then_recovery_and_state_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            state_dir = str(Path(tmp) / "state")
            failing = make_cfg(
                [{"name": "c", "type": "command",
                  "argv": [sys.executable, "-c", "raise SystemExit(1)"]}],
                state_dir)
            report = run_once(failing)
            self.assertFalse(report["ok"])
            self.assertEqual(report["results"][0]["status"], "down")
            self.assertTrue((Path(state_dir) / "state.json").is_file())
            events = state_mod.load_events(state_dir)
            self.assertEqual(events[-1]["event"], "failure")

            passing = make_cfg(
                [{"name": "c", "type": "command",
                  "argv": [sys.executable, "-c", "raise SystemExit(0)"]}],
                state_dir)
            report2 = run_once(passing)
            self.assertTrue(report2["ok"])
            events2 = state_mod.load_events(state_dir)
            self.assertEqual(events2[-1]["event"], "recovery")

    def test_threshold_delays_down(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = make_cfg(
                [{"name": "c", "type": "command",
                  "argv": [sys.executable, "-c", "raise SystemExit(1)"]}],
                str(Path(tmp) / "state"), failure_threshold=3)
            report = run_once(cfg)
            self.assertEqual(report["results"][0]["status"], "failing")
            self.assertEqual(report["events"], [])

    def test_dry_run_writes_nothing_and_skips_action(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "big.log"
            target.write_text("x" * 100)
            state_dir = str(Path(tmp) / "state")
            cfg = make_cfg(
                [{"name": "f", "type": "file_size", "path": str(target),
                  "max_bytes": 10,
                  "action": {"type": "truncate_file",
                             "path": str(target), "enabled": True,
                             "max_actions": 1}}],
                state_dir)
            report = run_once(cfg, dry_run=True)
            self.assertFalse(report["ok"])
            self.assertEqual(target.stat().st_size, 100)
            self.assertFalse((Path(state_dir) / "state.json").exists())

    def test_action_truncate_and_max_actions(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "big.log"
            target.write_text("x" * 100)
            state_dir = str(Path(tmp) / "state")
            cfg = make_cfg(
                [{"name": "f", "type": "file_size", "path": str(target),
                  "max_bytes": 10,
                  "action": {"type": "truncate_file",
                             "path": str(target), "enabled": True,
                             "max_actions": 1}}],
                state_dir)
            run_once(cfg)
            self.assertEqual(target.stat().st_size, 0)

    def test_action_disabled_by_default(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "big.log"
            target.write_text("x" * 100)
            cfg = make_cfg(
                [{"name": "f", "type": "file_size", "path": str(target),
                  "max_bytes": 10,
                  "action": {"type": "truncate_file",
                             "path": str(target), "max_actions": 1}}],
                str(Path(tmp) / "state"))
            run_once(cfg)
            self.assertEqual(target.stat().st_size, 100)


class NotifyTest(unittest.TestCase):
    def test_missing_env_url_skips_without_leaking(self):
        os.environ.pop("SERVERGUARD_TEST_WEBHOOK", None)
        messages = send_notifications(
            [{"type": "discord",
              "url_env": "SERVERGUARD_TEST_WEBHOOK",
              "events": ["failure"]}],
            {"event": "failure", "check": "x", "detail": "y"})
        self.assertEqual(len(messages), 1)
        self.assertIn("スキップ", messages[0])

    def test_generic_webhook_payload(self):
        received = {}

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                length = int(self.headers.get("Content-Length", "0"))
                received["body"] = self.rfile.read(length)
                self.send_response(200)
                self.send_header("Content-Length", "2")
                self.end_headers()
                self.wfile.write(b"ok")

            def log_message(self, *args):
                return

        server = HTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            port = server.server_address[1]
            messages = send_notifications(
                [{"type": "generic",
                  "url": f"http://127.0.0.1:{port}/hook",
                  "events": ["failure"]}],
                {"event": "failure", "check": "disk", "detail": "full"})
            self.assertIn("通知しました", messages[0])
            payload = json.loads(received["body"])
            self.assertEqual(payload["source"], "serverguard")
        finally:
            server.shutdown()


if __name__ == "__main__":
    unittest.main()
