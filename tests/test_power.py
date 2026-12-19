# ------------------
# 電源コマンドのテスト
# ------------------
"""再起動・シャットダウン予約の検証。本物の電源操作は一切せず、
偽 shutdown コマンドとモック runner のみで検証する。"""

from __future__ import annotations

import json
import os
import stat
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from http.cookiejar import CookieJar
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlencode

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from serverportal.auth import hash_password
from serverportal.config import ConfigError, validate_config
from serverportal.power import (PowerError, PowerManager,
                                build_cancel_argv, build_schedule_argv,
                                parse_scheduled, sanitize_message,
                                validate_delay)
from serverportal.server import PortalApp, make_handler

PASSWORD = "test-password-123"
HOSTNAME = "test-host"


# ------------------
# 偽 shutdown コマンド（argv 記録＋予約ファイル再現）
# ------------------
def fake_shutdown_script(log_path: Path, scheduled_path: Path) -> str:
    return f"""#!{sys.executable}
import sys, time
from pathlib import Path
args = sys.argv[1:]
with open({str(log_path)!r}, "a", encoding="utf-8") as fh:
    fh.write(repr(args) + "\\n")
scheduled = Path({str(scheduled_path)!r})
if "-c" in args:
    scheduled.unlink(missing_ok=True)
    raise SystemExit(0)
mode = "reboot" if "-r" in args else "poweroff"
delay = 0
for arg in args:
    if arg.startswith("+") and arg[1:].isdigit():
        delay = int(arg[1:]) * 60
usec = int((time.time() + delay) * 1_000_000)
scheduled.parent.mkdir(parents=True, exist_ok=True)
scheduled.write_text(
    f"USEC={{usec}}\\nWARN_WALL=1\\nMODE={{mode}}\\n", encoding="utf-8")
"""


def make_power_cfg(tmp: str, command: str, scheduled: Path,
                   enabled: bool = True,
                   allow_shutdown: bool = False) -> dict:
    raw: dict = {"portal": {
        "bind": "127.0.0.1",
        "port": 8801,
        "password_hash": hash_password(PASSWORD, iterations=1000),
        "api_token_env": "SERVERPORTAL_TEST_TOKEN",
        "history_db": str(Path(tmp) / "history.sqlite3"),
        "audit_log": str(Path(tmp) / "audit.jsonl"),
    }}
    if enabled:
        raw["power"] = {
            "enabled": True,
            "allow_shutdown": allow_shutdown,
            "default_delay_minutes": 5,
            "max_delay_minutes": 120,
            "command": command,
            "scheduled_path": str(scheduled),
        }
    return validate_config(raw)


# ------------------
# 設定検証
# ------------------
class PowerConfigTest(unittest.TestCase):
    def test_legacy_config_defaults_disabled(self):
        cfg = validate_config({"portal": {"bind": "127.0.0.1"}})
        self.assertFalse(cfg["power"]["enabled"])
        self.assertFalse(cfg["power"]["allow_shutdown"])
        self.assertEqual(cfg["power"]["default_delay_minutes"], 1)

    def test_power_requires_password(self):
        with self.assertRaises(ConfigError):
            validate_config({
                "portal": {"bind": "127.0.0.1", "password_hash": ""},
                "power": {"enabled": True}})

    def test_allow_shutdown_requires_enabled(self):
        with self.assertRaises(ConfigError):
            validate_config({
                "portal": {"password_hash": hash_password(
                    PASSWORD, iterations=1000)},
                "power": {"enabled": False, "allow_shutdown": True}})

    def test_delay_range_validated(self):
        base = {"portal": {"password_hash": hash_password(
            PASSWORD, iterations=1000)}}
        with self.assertRaises(ConfigError):
            validate_config({**base, "power": {
                "enabled": True, "default_delay_minutes": 10,
                "max_delay_minutes": 5}})
        with self.assertRaises(ConfigError):
            validate_config({**base, "power": {
                "enabled": True, "max_delay_minutes": -1}})
        with self.assertRaises(ConfigError):
            validate_config({**base, "power": {
                "enabled": True, "command": "shutdown -r"}})


# ------------------
# 部品の検証
# ------------------
class PowerPartsTest(unittest.TestCase):
    def test_sanitize_message(self):
        self.assertEqual(sanitize_message("  理由\nです\t"), "理由 です")
        self.assertEqual(sanitize_message(None), "")
        self.assertEqual(sanitize_message(""), "")
        with self.assertRaises(PowerError):
            sanitize_message("あ" * 201)
        with self.assertRaises(PowerError):
            sanitize_message(123)

    def test_validate_delay(self):
        self.assertEqual(validate_delay(0, 120), 0)
        self.assertEqual(validate_delay(120, 120), 120)
        for bad in (-1, 121, 1.5, "5", True, None):
            with self.assertRaises(PowerError, msg=repr(bad)):
                validate_delay(bad, 120)

    def test_build_argv(self):
        self.assertEqual(
            build_schedule_argv("shutdown", "reboot", 0, ""),
            ["shutdown", "-r", "now"])
        self.assertEqual(
            build_schedule_argv("shutdown", "shutdown", 5, "-理由"),
            ["shutdown", "-P", "+5", "ServerPortal: -理由"])
        self.assertEqual(build_cancel_argv("shutdown", ""),
                         ["shutdown", "-c"])
        with self.assertRaises(PowerError):
            build_schedule_argv("shutdown", "suspend", 0, "")

    def test_parse_scheduled(self):
        future = int((time.time() + 600) * 1_000_000)
        parsed = parse_scheduled(
            f"USEC={future}\nWARN_WALL=1\nMODE=poweroff\n")
        self.assertIsNotNone(parsed)
        self.assertEqual(parsed["action"], "shutdown")
        self.assertAlmostEqual(parsed["at_epoch"], future / 1e6, places=3)
        self.assertIsNone(parse_scheduled("MODE=reboot\n"))
        self.assertIsNone(parse_scheduled(""))
        self.assertIsNone(parse_scheduled("USEC=abc\nMODE=reboot\n"))


# ------------------
# マネージャー（モック runner）
# ------------------
class PowerManagerTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.scheduled = Path(self._tmp.name) / "scheduled"
        self.calls: list[list[str]] = []

        def runner(argv, timeout):
            self.calls.append(list(argv))
            return 0, "", ""

        self.manager = PowerManager(
            {"enabled": True, "allow_shutdown": False,
             "default_delay_minutes": 1, "max_delay_minutes": 60,
             "command": "shutdown",
             "scheduled_path": str(self.scheduled)},
            runner=runner, hostname=lambda: HOSTNAME,
            which=lambda _c: "/usr/sbin/shutdown")

    def tearDown(self):
        self._tmp.cleanup()

    def test_reboot_schedule_and_status(self):
        result = self.manager.schedule(
            "reboot", 5, "更新のため", HOSTNAME)
        self.assertTrue(result["ok"])
        self.assertEqual(self.calls, [[
            "shutdown", "-r", "+5", "ServerPortal: 更新のため"]])
        status = self.manager.status()
        self.assertTrue(status["known"])
        self.assertFalse(status["scheduled"])
        self.assertEqual(status["hostname"], HOSTNAME)

    def test_shutdown_denied_without_allow(self):
        with self.assertRaises(PowerError) as ctx:
            self.manager.schedule("shutdown", 1, "", HOSTNAME)
        self.assertEqual(ctx.exception.status, 403)
        self.assertEqual(self.calls, [])

    def test_hostname_mismatch_denied(self):
        with self.assertRaises(PowerError) as ctx:
            self.manager.schedule("reboot", 1, "", "other-host")
        self.assertEqual(ctx.exception.status, 400)
        self.assertEqual(self.calls, [])

    def test_double_schedule_and_replace(self):
        future = int((time.time() + 600) * 1_000_000)
        self.scheduled.write_text(
            f"USEC={future}\nWARN_WALL=1\nMODE=reboot\n",
            encoding="utf-8")
        status = self.manager.status()
        self.assertTrue(status["scheduled"])
        self.assertEqual(status["action"], "reboot")
        with self.assertRaises(PowerError) as ctx:
            self.manager.schedule("reboot", 10, "", HOSTNAME)
        self.assertEqual(ctx.exception.status, 409)
        result = self.manager.schedule(
            "reboot", 10, "", HOSTNAME, replace=True)
        self.assertTrue(result["replaced"])
        self.assertEqual(self.calls[0], ["shutdown", "-c"])
        self.assertEqual(self.calls[1], ["shutdown", "-r", "+10"])

    def test_cancel(self):
        result = self.manager.cancel("やめます")
        self.assertTrue(result["ok"])
        self.assertEqual(self.calls,
                         [["shutdown", "-c", "ServerPortal: やめます"]])

    def test_unknown_when_scheduled_dir_missing(self):
        manager = PowerManager(
            {"enabled": True, "command": "shutdown",
             "scheduled_path": str(Path(self._tmp.name)
                                   / "nope" / "scheduled")},
            runner=lambda a, t: (0, "", ""),
            hostname=lambda: HOSTNAME,
            which=lambda _c: "/usr/sbin/shutdown")
        status = manager.status()
        self.assertFalse(status["known"])
        self.assertFalse(status["scheduled"])

    def test_command_failure_is_502(self):
        manager = PowerManager(
            {"enabled": True, "command": "shutdown",
             "scheduled_path": str(self.scheduled)},
            runner=lambda a, t: (1, "", "Failed token=secret123"),
            hostname=lambda: HOSTNAME,
            which=lambda _c: "/usr/sbin/shutdown")
        with self.assertRaises(PowerError) as ctx:
            manager.schedule("reboot", 1, "", HOSTNAME)
        self.assertEqual(ctx.exception.status, 502)
        self.assertNotIn("secret123", str(ctx.exception))


# ------------------
# API 統合（偽 shutdown）
# ------------------
class PowerApiTest(unittest.TestCase):
    def setUp(self):
        os.environ["SERVERPORTAL_TEST_TOKEN"] = "peer-token-for-test"
        self._tmp = tempfile.TemporaryDirectory()
        tmp = Path(self._tmp.name)
        self.log = tmp / "shutdown.log"
        self.scheduled = tmp / "run" / "scheduled"
        self.scheduled.parent.mkdir(parents=True)
        self.command = tmp / "fake-shutdown"
        self.command.write_text(
            fake_shutdown_script(self.log, self.scheduled),
            encoding="utf-8")
        self.command.chmod(self.command.stat().st_mode | stat.S_IXUSR)
        cfg = make_power_cfg(self._tmp.name, str(self.command),
                             self.scheduled)
        self.app = PortalApp(cfg)
        # ------------------
        # 実ホスト名に依存しないよう差し替える
        # ------------------
        self.app.power._hostname = lambda: HOSTNAME
        self.server = ThreadingHTTPServer(
            ("127.0.0.1", 0), make_handler(self.app))
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(
            target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base = f"http://127.0.0.1:{self.port}"
        self.jar = CookieJar()
        self.opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(self.jar))
        body = urlencode({"password": PASSWORD}).encode()
        try:
            self.opener.open(urllib.request.Request(
                self.base + "/login", data=body, method="POST"))
        except urllib.error.HTTPError:
            pass
        summary = self._get_json("/api/v1/summary")
        self.csrf = summary["csrf_token"]
        self.features = summary["features"]

    def tearDown(self):
        self.app.terminal.shutdown()
        self.server.shutdown()
        self.server.server_close()
        self._tmp.cleanup()
        os.environ.pop("SERVERPORTAL_TEST_TOKEN", None)

    def _request(self, path, method="GET", payload=None, csrf=True,
                 opener=None, headers=None):
        data = None
        all_headers = dict(headers or {})
        if payload is not None:
            data = json.dumps(payload).encode()
            all_headers["Content-Type"] = "application/json"
        if csrf and method == "POST":
            all_headers["X-CSRF-Token"] = getattr(self, "csrf", "")
        request = urllib.request.Request(
            self.base + path, data=data, method=method,
            headers=all_headers)
        try:
            with (opener or self.opener).open(request) as response:
                return response.status, response.read()
        except urllib.error.HTTPError as exc:
            return exc.code, exc.read()

    def _get_json(self, path):
        status, body = self._request(path)
        self.assertEqual(status, 200, body)
        return json.loads(body)

    def _post_json(self, path, payload, csrf=True):
        status, body = self._request(path, "POST", payload, csrf=csrf)
        return status, json.loads(body or b"{}")

    def test_features_and_status(self):
        self.assertTrue(self.features["power"]["enabled"])
        self.assertFalse(self.features["power"]["allow_shutdown"])
        status = self._get_json("/api/v1/power/status")
        self.assertEqual(status["hostname"], HOSTNAME)
        self.assertTrue(status["known"])
        self.assertFalse(status["scheduled"])

    def test_csrf_and_token_rejected(self):
        status, _ = self._post_json("/api/v1/power/reboot", {
            "delay_minutes": 5, "confirm_hostname": HOSTNAME},
            csrf=False)
        self.assertEqual(status, 403)
        anon = urllib.request.build_opener()
        status, _ = self._request(
            "/api/v1/power/status", opener=anon,
            headers={"Authorization": "Bearer peer-token-for-test"})
        self.assertEqual(status, 401)
        self.assertFalse(self.log.exists())

    def test_reboot_flow_and_audit(self):
        # ------------------
        # ホスト名不一致は拒否
        # ------------------
        status, _ = self._post_json("/api/v1/power/reboot", {
            "delay_minutes": 5, "confirm_hostname": "wrong"})
        self.assertEqual(status, 400)
        # ------------------
        # シャットダウンは分離されて拒否
        # ------------------
        status, _ = self._post_json("/api/v1/power/shutdown", {
            "delay_minutes": 5, "confirm_hostname": HOSTNAME})
        self.assertEqual(status, 403)
        # ------------------
        # 正常な予約
        # ------------------
        status, result = self._post_json("/api/v1/power/reboot", {
            "delay_minutes": 5, "message": "更新のため",
            "confirm_hostname": HOSTNAME})
        self.assertEqual(status, 200, result)
        self.assertEqual(result["action"], "reboot")
        logged = self.log.read_text(encoding="utf-8")
        self.assertIn("'-r', '+5', 'ServerPortal: 更新のため'", logged)
        status_data = self._get_json("/api/v1/power/status")
        self.assertTrue(status_data["scheduled"])
        self.assertEqual(status_data["message"], "更新のため")
        # ------------------
        # 二重予約は 409、置き換えは可
        # ------------------
        status, _ = self._post_json("/api/v1/power/reboot", {
            "delay_minutes": 10, "confirm_hostname": HOSTNAME})
        self.assertEqual(status, 409)
        status, result = self._post_json("/api/v1/power/reboot", {
            "delay_minutes": 10, "confirm_hostname": HOSTNAME,
            "replace": True})
        self.assertEqual(status, 200, result)
        self.assertTrue(result["replaced"])
        # ------------------
        # キャンセル
        # ------------------
        status, _ = self._post_json("/api/v1/power/cancel",
                                    {"confirm": True})
        self.assertEqual(status, 200)
        self.assertFalse(self.scheduled.exists())
        # ------------------
        # 監査ログ
        # ------------------
        audit = Path(self._tmp.name, "audit.jsonl").read_text(
            encoding="utf-8")
        self.assertIn('"event": "power"', audit)
        self.assertIn('"event": "power_denied"', audit)
        self.assertNotIn(PASSWORD, audit)

    def test_delay_and_message_validation(self):
        for payload in (
                {"delay_minutes": -1, "confirm_hostname": HOSTNAME},
                {"delay_minutes": 121, "confirm_hostname": HOSTNAME},
                {"delay_minutes": "5", "confirm_hostname": HOSTNAME},
                {"delay_minutes": 5, "message": "あ" * 201,
                 "confirm_hostname": HOSTNAME}):
            status, _ = self._post_json("/api/v1/power/reboot", payload)
            self.assertEqual(status, 400, payload)
        self.assertFalse(self.log.exists())


class DisabledPowerTest(unittest.TestCase):
    def test_disabled_returns_403(self):
        with tempfile.TemporaryDirectory() as tmp:
            scheduled = Path(tmp) / "scheduled"
            cfg = make_power_cfg(tmp, "shutdown", scheduled,
                                 enabled=False)
            app = PortalApp(cfg)
            server = ThreadingHTTPServer(
                ("127.0.0.1", 0), make_handler(app))
            port = server.server_address[1]
            thread = threading.Thread(target=server.serve_forever,
                                      daemon=True)
            thread.start()
            try:
                jar = CookieJar()
                opener = urllib.request.build_opener(
                    urllib.request.HTTPCookieProcessor(jar))
                body = urlencode({"password": PASSWORD}).encode()
                try:
                    opener.open(urllib.request.Request(
                        f"http://127.0.0.1:{port}/login",
                        data=body, method="POST"))
                except urllib.error.HTTPError:
                    pass
                summary = json.loads(opener.open(
                    f"http://127.0.0.1:{port}/api/v1/summary").read())
                self.assertFalse(summary["features"]["power"]["enabled"])
                csrf = summary["csrf_token"]
                for method, path, payload in (
                        ("GET", "/api/v1/power/status", None),
                        ("POST", "/api/v1/power/reboot",
                         {"delay_minutes": 1,
                          "confirm_hostname": HOSTNAME})):
                    data = json.dumps(payload).encode() \
                        if payload is not None else None
                    request = urllib.request.Request(
                        f"http://127.0.0.1:{port}{path}", data=data,
                        method=method,
                        headers={"Content-Type": "application/json",
                                 "X-CSRF-Token": csrf})
                    try:
                        opener.open(request)
                        self.fail(f"{path} が 403 ではありません")
                    except urllib.error.HTTPError as exc:
                        self.assertEqual(exc.code, 403, path)
            finally:
                app.terminal.shutdown()
                server.shutdown()
                server.server_close()


if __name__ == "__main__":
    unittest.main()
