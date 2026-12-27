# 🧪 ServerGuard 改善テスト
"""http リダイレクト非追従、file_age 拡張、file_size glob、
apt_updates、public_ports、bool 型検証を検証する。"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from serverguard import checks, state as state_mod
from serverguard.config import ConfigError, load_config, validate_config
from serverguard.doctor import run_doctor
from serverguard.runner import run_once


def make_cfg(check_list, state_dir="/tmp/x", **guard_overrides):
    raw = {"guard": {"state_dir": state_dir, "failure_threshold": 1,
                     "cooldown_seconds": 0},
           "checks": check_list, "notifications": []}
    raw["guard"].update(guard_overrides)
    return validate_config(raw)


# 🌐 リダイレクト先と通常応答を持つローカルサーバー
class _Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/redirect":
            self.send_response(302)
            self.send_header("Location", "/ok")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        body = b"status ok"
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        return


class HttpCheckTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = HTTPServer(("127.0.0.1", 0), _Handler)
        cls.thread = threading.Thread(
            target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = f"http://127.0.0.1:{cls.server.server_address[1]}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()

    def test_redirect_is_not_followed(self):
        ok, detail, value = checks.run_check(
            {"name": "h", "type": "http", "url": f"{self.base}/redirect",
             "expect_status": 200})
        self.assertFalse(ok)
        self.assertIn("302", detail)
        self.assertEqual(value, 302.0)

    def test_redirect_status_can_be_expected(self):
        ok, _detail, _value = checks.run_check(
            {"name": "h", "type": "http", "url": f"{self.base}/redirect",
             "expect_status": 302})
        self.assertTrue(ok)

    def test_default_expect_status_and_keyword(self):
        ok, _detail, _value = checks.run_check(
            {"name": "h", "type": "http", "url": f"{self.base}/ok",
             "keyword": "ok", "timeout_seconds": 5})
        self.assertTrue(ok)


class FileAgeTest(unittest.TestCase):
    def test_max_age_hours_and_status_prefix_ok(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "last-status"
            target.write_text("ok 2026-12-27T12:22:20+09:00\n")
            ok, detail, _value = checks.run_check(
                {"name": "b", "type": "file_age", "path": str(target),
                 "max_age_hours": 25, "status_prefix": "ok"})
            self.assertTrue(ok, detail)
            self.assertIn("時間", detail)

    def test_status_prefix_mismatch_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "last-status"
            target.write_text("failed 2026-12-27T12:22:20+09:00\n")
            ok, detail, _value = checks.run_check(
                {"name": "b", "type": "file_age", "path": str(target),
                 "max_age_hours": 25, "status_prefix": "ok"})
            self.assertFalse(ok)
            self.assertIn("一致しません", detail)

    def test_stale_file_fails_with_elapsed_detail(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "last-status"
            target.write_text("ok old\n")
            old = time.time() - 30 * 3600
            os.utime(target, (old, old))
            ok, detail, value = checks.run_check(
                {"name": "b", "type": "file_age", "path": str(target),
                 "max_age_hours": 25, "status_prefix": "ok"})
            self.assertFalse(ok)
            self.assertIn("30.00 時間", detail)
            self.assertGreater(value, 29 * 3600)

    def test_legacy_max_age_seconds_still_works(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "f"
            target.write_text("x")
            ok, _detail, _value = checks.run_check(
                {"name": "b", "type": "file_age", "path": str(target),
                 "max_age_seconds": 3600})
            self.assertTrue(ok)


class FileSizeGlobTest(unittest.TestCase):
    def test_glob_total_and_largest(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "a.log").write_text("x" * 100)
            (Path(tmp) / "b.log").write_text("y" * 50)
            (Path(tmp) / "c.txt").write_text("z" * 999)
            ok, detail, value = checks.run_check(
                {"name": "l", "type": "file_size",
                 "path_glob": str(Path(tmp) / "*.log"), "max_bytes": 200})
            self.assertTrue(ok, detail)
            self.assertEqual(value, 150.0)
            self.assertIn("一致 2 件", detail)
            self.assertIn("最大 100", detail)

    def test_glob_total_over_and_single_over(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "a.log").write_text("x" * 100)
            (Path(tmp) / "b.log").write_text("y" * 50)
            ok, _d, _v = checks.run_check(
                {"name": "l", "type": "file_size",
                 "path_glob": str(Path(tmp) / "*.log"), "max_bytes": 120})
            self.assertFalse(ok)
            ok2, detail2, _v2 = checks.run_check(
                {"name": "l", "type": "file_size",
                 "path_glob": str(Path(tmp) / "*.log"),
                 "max_bytes": 1000, "max_file_bytes": 80})
            self.assertFalse(ok2)
            self.assertIn("単体上限", detail2)

    def test_glob_no_match_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            ok, detail, _v = checks.run_check(
                {"name": "l", "type": "file_size",
                 "path_glob": str(Path(tmp) / "*.log"), "max_bytes": 1})
            self.assertFalse(ok)
            self.assertIn("一致するファイルがありません", detail)


# 📦 apt_updates は参照先パスを一時ディレクトリへ差し替えて検証する
class AptUpdatesTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.reboot = root / "reboot-required"
        self.pkgs = root / "reboot-required.pkgs"
        self.updates = root / "updates-available"
        self.cache = root / "apt-cache.json"
        patchers = [
            mock.patch.object(checks, "_REBOOT_REQUIRED_PATH", self.reboot),
            mock.patch.object(
                checks, "_REBOOT_REQUIRED_PKGS_PATH", self.pkgs),
            mock.patch.object(checks, "_UPDATES_AVAILABLE_PATH", self.updates),
            mock.patch.object(checks, "_APT_CACHE_PATH", self.cache),
            mock.patch.object(checks, "_apt_memory_cache", None),
        ]
        for patcher in patchers:
            patcher.start()
            self.addCleanup(patcher.stop)
        self.addCleanup(self.tmp.cleanup)

    def run_apt(self, **extra):
        check = {"name": "a", "type": "apt_updates"}
        check.update(extra)
        return checks.run_check(check)

    def test_updates_available_count_and_threshold(self):
        self.updates.write_text(
            "3 packages can be updated.\n"
            "1 update is a security update.\n")
        ok, detail, value = self.run_apt()
        self.assertFalse(ok)
        self.assertEqual(value, 3.0)
        self.assertIn("updates-available", detail)
        ok2, _d, _v = self.run_apt(threshold_count=3)
        self.assertTrue(ok2)

    def test_zero_updates_ok(self):
        self.updates.write_text("0 packages can be updated.\n")
        ok, _d, value = self.run_apt()
        self.assertTrue(ok)
        self.assertEqual(value, 0.0)

    def test_reboot_required_fails_by_default(self):
        self.updates.write_text("0 packages can be updated.\n")
        self.reboot.write_text("")
        self.pkgs.write_text("linux-image-6.8\nlibc6\n")
        ok, detail, _v = self.run_apt()
        self.assertFalse(ok)
        self.assertIn("再起動が必要です", detail)
        self.assertIn("linux-image-6.8", detail)
        ok2, _d, _v = self.run_apt(fail_on_reboot_required=False)
        self.assertTrue(ok2)

    def test_apt_fallback_counts_and_caches(self):
        output = ("Listing... Done\n"
                  "pkg-a/stable 1.0 amd64 [upgradable from: 0.9]\n"
                  "pkg-b/stable 2.0 amd64 [upgradable from: 1.0]\n")
        with mock.patch.object(
                checks, "_run_argv", return_value=(0, output)) as run:
            ok, detail, value = self.run_apt(threshold_count=5)
            self.assertTrue(ok, detail)
            self.assertEqual(value, 2.0)
            self.assertIn("updates-available なし", detail)
            # 💡 2 回目はキャッシュで apt を再実行しない
            ok2, detail2, _v = self.run_apt(threshold_count=5)
            self.assertTrue(ok2)
            self.assertIn("キャッシュ", detail2)
            self.assertEqual(run.call_count, 1)
        self.assertTrue(self.cache.is_file())

    def test_apt_unavailable_fails_with_detail(self):
        with mock.patch.object(
                checks, "_run_argv",
                return_value=(127, "コマンドが見つかりません: apt")):
            ok, detail, value = self.run_apt(cache_seconds=0)
        self.assertFalse(ok)
        self.assertIsNone(value)
        self.assertIn("取得できません", detail)
        self.assertIn("updates-available なし", detail)


# 🌐 public_ports は /proc/net 相当を一時ファイルで再現する
def _proc_line(addr_hex, port, state):
    return (f"  0: {addr_hex}:{port:04X} 00000000:0000 {state} "
            "00000000:00000000 00:00000000 00000000 0 0 0")


class PublicPortsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.proc = Path(self.tmp.name)
        header = "  sl  local_address rem_address   st\n"
        # 💡 IPv4 はリトルエンディアン: 0.0.0.0 / 127.0.0.1 / 192.168.1.10 /
        # 203.0.113.5（ドキュメント用だが is_global は False のため
        # グローバル例には 8.8.8.8 を使う）
        (self.proc / "tcp").write_text(header + "\n".join([
            _proc_line("00000000", 22, "0A"),
            _proc_line("0100007F", 8080, "0A"),
            _proc_line("0A01A8C0", 9000, "0A"),
            _proc_line("08080808", 8443, "0A"),
            _proc_line("00000000", 12345, "01"),
        ]) + "\n")
        (self.proc / "udp").write_text(header + "\n".join([
            _proc_line("00000000", 53, "07"),
            _proc_line("0100007F", 5353, "07"),
            _proc_line("00000000", 12346, "01"),
        ]) + "\n")
        # 💡 IPv6 ::: / ::1 の格納形式
        (self.proc / "tcp6").write_text(header + "\n".join([
            _proc_line("0" * 32, 443, "0A"),
            _proc_line("00000000000000000000000001000000", 8081, "0A"),
        ]) + "\n")
        (self.proc / "udp6").write_text(header)
        patcher = mock.patch.object(checks, "_PROC_NET_DIR", self.proc)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_allowed_public_ports_ok(self):
        ok, detail, value = checks.run_check(
            {"name": "p", "type": "public_ports",
             "allowed_ports": [22, 53, 443, 8443]})
        self.assertTrue(ok, detail)
        self.assertEqual(value, 0.0)

    def test_unexpected_listed_with_protocol(self):
        ok, detail, value = checks.run_check(
            {"name": "p", "type": "public_ports",
             "allowed_ports": [22, 443]})
        self.assertFalse(ok)
        self.assertEqual(value, 2.0)
        self.assertIn("udp 0.0.0.0:53", detail)
        self.assertIn("tcp 8.8.8.8:8443", detail)
        # 💡 ループバック・プライベート・非待ち受けは列挙しない
        self.assertNotIn("8080", detail)
        self.assertNotIn("9000", detail)
        self.assertNotIn("12345", detail)
        self.assertNotIn("8081", detail)

    def test_empty_allowlist_fails_on_any_public(self):
        ok, _detail, value = checks.run_check(
            {"name": "p", "type": "public_ports", "allowed_ports": []})
        self.assertFalse(ok)
        self.assertEqual(value, 4.0)


class BoolValidationTest(unittest.TestCase):
    def test_fail_on_reboot_required_string_rejected(self):
        with self.assertRaises(ConfigError):
            make_cfg([{"name": "a", "type": "apt_updates",
                       "fail_on_reboot_required": "false"}])

    def test_action_enabled_string_rejected(self):
        with self.assertRaises(ConfigError):
            make_cfg([{"name": "d", "type": "disk",
                       "action": {"type": "command",
                                  "argv": ["/bin/true"],
                                  "enabled": "false"}}])

    def test_bool_rejected_where_int_expected(self):
        cases = [
            [{"name": "a", "type": "apt_updates", "threshold_count": True}],
            [{"name": "p", "type": "public_ports",
              "allowed_ports": [True]}],
            [{"name": "d", "type": "disk", "failure_threshold": True}],
            [{"name": "h", "type": "http", "url": "http://127.0.0.1/",
              "expect_status": True}],
            [{"name": "f", "type": "file_age", "path": "/tmp/x",
              "max_age_hours": True}],
            [{"name": "f", "type": "file_size", "path": "/tmp/x",
              "max_bytes": True}],
        ]
        for check_list in cases:
            with self.subTest(check_list=check_list):
                with self.assertRaises(ConfigError):
                    make_cfg(check_list)

    def test_state_dir_non_string_rejected(self):
        with self.assertRaises(ConfigError):
            make_cfg([{"name": "d", "type": "disk"}], state_dir=False)

    def test_new_check_configs_valid(self):
        cfg = make_cfg([
            {"name": "a", "type": "apt_updates", "threshold_count": 0,
             "fail_on_reboot_required": True, "cache_seconds": 3600},
            {"name": "p", "type": "public_ports",
             "allowed_ports": [22, 8080]},
            {"name": "b", "type": "file_age", "path": "/tmp/last-status",
             "max_age_hours": 25, "status_prefix": "ok"},
            {"name": "l", "type": "file_size", "path_glob": "/tmp/*.log",
             "max_bytes": 100, "max_file_bytes": 50},
        ])
        self.assertEqual(cfg["warnings"], [])

    def test_file_size_path_and_glob_conflict_rejected(self):
        with self.assertRaises(ConfigError):
            make_cfg([{"name": "l", "type": "file_size", "path": "/tmp/a",
                       "path_glob": "/tmp/*.log", "max_bytes": 1}])

    def test_example_config_loads_without_warnings(self):
        example = (Path(__file__).resolve().parent.parent
                   / "config" / "serverguard.example.toml")
        cfg = load_config(example)
        self.assertEqual(cfg["warnings"], [])
        types = {c["type"] for c in cfg["checks"]}
        self.assertTrue({"apt_updates", "public_ports"} <= types)


class DoctorAndRunnerTest(unittest.TestCase):
    def test_doctor_handles_new_types(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "last-status"
            target.write_text("ok now\n")
            cfg = make_cfg([
                {"name": "a", "type": "apt_updates"},
                {"name": "p", "type": "public_ports",
                 "allowed_ports": [22]},
                {"name": "b", "type": "file_age", "path": str(target),
                 "max_age_hours": 25, "status_prefix": "ok"},
                {"name": "l", "type": "file_size",
                 "path_glob": str(Path(tmp) / "*.log"),
                 "max_bytes": 100},
            ], state_dir=str(Path(tmp) / "state"))
            results = run_doctor(cfg, str(Path(tmp) / "missing.toml"))
            names = [r["name"] for r in results]
            self.assertIn("apt 更新件数の取得元", names)
            self.assertIn("公開ポート列挙", names)
            self.assertIn("対象ファイル b", names)
            self.assertIn("対象ファイル l", names)

    def test_runner_records_failure_and_recovery_events(self):
        with tempfile.TemporaryDirectory() as tmp:
            state_dir = str(Path(tmp) / "state")
            proc = Path(tmp) / "proc"
            proc.mkdir()
            header = "  sl  local_address rem_address   st\n"
            (proc / "tcp").write_text(
                header + _proc_line("00000000", 9999, "0A") + "\n")
            for name in ("udp", "tcp6", "udp6"):
                (proc / name).write_text(header)
            cfg = make_cfg(
                [{"name": "p", "type": "public_ports",
                  "allowed_ports": [22]}],
                state_dir=state_dir)
            with mock.patch.object(checks, "_PROC_NET_DIR", proc):
                report = run_once(cfg)
                self.assertFalse(report["ok"])
                events = state_mod.load_events(state_dir)
                self.assertEqual(events[-1]["event"], "failure")
                self.assertEqual(events[-1]["check"], "p")
                # 💡 許可リストへ足すと復旧イベントが記録される
                cfg["checks"][0]["allowed_ports"] = [22, 9999]
                report2 = run_once(cfg)
                self.assertTrue(report2["ok"])
                events2 = state_mod.load_events(state_dir)
                self.assertEqual(events2[-1]["event"], "recovery")
            raw = (Path(state_dir) / "events.jsonl").read_text()
            kinds = [json.loads(line)["event"]
                     for line in raw.splitlines() if line.strip()]
            self.assertEqual(kinds, ["failure", "recovery"])


if __name__ == "__main__":
    unittest.main()
