# 🧪 改善第2弾のテスト
"""ポート詳細・種別別集計・更新詳細・履歴統計・再認証・監査 API・
更新確認・Cookie Secure・services 期待状態を検証する。"""

from __future__ import annotations

import http.client
import ipaddress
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
from unittest import mock
from urllib.parse import urlencode

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from serverportal import metrics
from serverportal.auth import hash_password
from serverportal.config import ConfigError, validate_config
from serverportal.history import HistoryStore, history_stats
from serverportal.metrics import (address_scope, apply_network_rates,
                                  listening_ports, parse_cgroup_unit,
                                  parse_failed_units_by_type,
                                  parse_network_dev, top_processes)
from serverportal.overview import (OverviewCollector,
                                   parse_apt_packages,
                                   parse_dnf_packages,
                                   parse_reboot_packages,
                                   parse_systemd_units,
                                   parse_systemd_units_by_type)
from serverportal.server import PortalApp, make_handler

PASSWORD = "test-password-123"


# 🧪 /proc/net 形式のアドレス符号化
def proc_hex(address: str) -> str:
    raw = ipaddress.ip_address(address).packed
    if len(raw) == 4:
        return raw[::-1].hex().upper()
    return b"".join(
        raw[i:i + 4][::-1] for i in range(0, 16, 4)).hex().upper()


def proc_line(address: str, port: int, state: str,
              inode: int) -> str:
    return (f"0: {proc_hex(address)}:{port:04X} "
            f"{proc_hex('0.0.0.0' if '.' in address else '::')}:0000 "
            f"{state} 00000000:00000000 00:00000000 00000000 "
            f"1000 0 {inode} 1 0000000000000000")


def make_stat(pid: int, comm: str, rss_pages: int) -> str:
    fields = ["S"] + ["0"] * 51
    fields[21] = str(rss_pages)
    return f"{pid} ({comm}) " + " ".join(fields)


# 📌 待ち受けポート詳細
class ListeningPortsTest(unittest.TestCase):
    def test_ports_with_scope_and_owner(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "net").mkdir()
            header = "sl local_address rem_address st\n"
            (root / "net" / "tcp").write_text(header + "\n".join([
                proc_line("127.0.0.1", 8080, "0A", 11111),
                proc_line("0.0.0.0", 22, "0A", 22222),
                proc_line("100.64.1.2", 443, "0A", 33333),
                proc_line("192.168.1.10", 80, "0A", 44444),
                # 💡 LISTEN 以外は含めない
                proc_line("127.0.0.1", 9999, "01", 55555),
            ]) + "\n")
            (root / "net" / "tcp6").write_text(header + "\n".join([
                proc_line("::1", 8802, "0A", 66666),
                proc_line("fd7a:115c:a1e0::1", 8803, "0A", 77777),
                proc_line("::", 8804, "0A", 88888),
            ]) + "\n")
            (root / "net" / "udp").write_text(
                header + proc_line("0.0.0.0", 53, "07", 99999) + "\n")
            for pid, comm, cgroup, inode in (
                    (123, "sshd", "0::/system.slice/sshd.service\n",
                     11111),
                    (124, "python3",
                     "0::/user.slice/user-1000.slice/"
                     "user@1000.service/session-3.scope\n", 33333)):
                entry = root / str(pid)
                (entry / "fd").mkdir(parents=True)
                (entry / "comm").write_text(comm + "\n")
                (entry / "cmdline").write_bytes(
                    comm.encode() + b"\x00")
                (entry / "cgroup").write_text(cgroup)
                os.symlink(f"socket:[{inode}]", entry / "fd" / "3")
            ports = listening_ports(proc_root=tmp)
        by_port = {p["port"]: p for p in ports}
        self.assertNotIn(9999, by_port)
        local = by_port[8080]
        self.assertEqual(local["address"], "127.0.0.1")
        self.assertEqual(local["scope"], "localhost")
        self.assertEqual(local["process"], "sshd")
        self.assertEqual(local["unit"], "sshd.service")
        self.assertEqual(local["pid"], 123)
        self.assertEqual(by_port[22]["scope"], "public")
        self.assertIsNone(by_port[22]["process"])
        self.assertIsNone(by_port[22]["unit"])
        self.assertIsNone(by_port[22]["pid"])
        self.assertEqual(by_port[443]["scope"], "tailnet")
        self.assertEqual(by_port[443]["unit"], "session-3.scope")
        self.assertEqual(by_port[80]["scope"], "private")
        self.assertEqual(by_port[53]["protocol"], "udp")
        self.assertEqual(by_port[8802]["address"], "::1")
        self.assertEqual(by_port[8802]["scope"], "localhost")
        self.assertEqual(by_port[8803]["scope"], "tailnet")
        self.assertEqual(by_port[8804]["scope"], "public")

    def test_address_scope(self):
        cases = {
            "8.8.8.8": "public", "0.0.0.0": "public",
            "::": "public", "127.0.0.53": "localhost",
            "::1": "localhost", "100.100.1.1": "tailnet",
            "fd7a:115c:a1e0::abcd": "tailnet",
            "10.0.0.1": "private", "172.31.0.1": "private",
            "192.168.0.1": "private", "169.254.1.1": "private",
            "fd00::1": "private", "fe80::1": "private",
        }
        for address, scope in cases.items():
            self.assertEqual(address_scope(address), scope, address)

    def test_cgroup_unit_and_top_processes_unit(self):
        self.assertEqual(
            parse_cgroup_unit("0::/system.slice/sshd.service\n"),
            "sshd.service")
        self.assertIsNone(parse_cgroup_unit("0::/\n"))
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for pid, cgroup in ((201, "0::/system.slice/a.service\n"),
                                (202, None)):
                entry = root / str(pid)
                entry.mkdir()
                (entry / "stat").write_text(
                    make_stat(pid, "python", 1000))
                (entry / "comm").write_text("python\n")
                (entry / "cmdline").write_bytes(b"python\x00")
                if cgroup:
                    (entry / "cgroup").write_text(cgroup)
            result = top_processes(proc_root=tmp)
        units = {p["pid"]: p["unit"] for p in result}
        self.assertEqual(units, {201: "a.service", 202: None})


# 🌐 ネットワーク速度
class NetworkRateTest(unittest.TestCase):
    def test_rates_and_loopback(self):
        header = "Inter-| Receive | Transmit\n face |bytes packets\n"
        text1 = header + (
            "lo: 1000 0 0 0 0 0 0 0 1000 0 0 0 0 0 0 0\n"
            "eth-rate-test: 2000 0 0 0 0 0 0 0 500 0 0 0 0 0 0 0\n")
        first = apply_network_rates(
            parse_network_dev(text1), now=1000.0)
        by_name = {n["name"]: n for n in first}
        self.assertTrue(by_name["lo"]["loopback"])
        self.assertFalse(by_name["eth-rate-test"]["loopback"])
        # 💡 初回は速度不明
        self.assertIsNone(by_name["eth-rate-test"]["rx_bps"])
        text2 = header + (
            "lo: 3000 0 0 0 0 0 0 0 3000 0 0 0 0 0 0 0\n"
            "eth-rate-test: 6000 0 0 0 0 0 0 0 1500 0 0 0 0 0 0 0\n")
        second = apply_network_rates(
            parse_network_dev(text2), now=1002.0)
        eth = {n["name"]: n for n in second}["eth-rate-test"]
        self.assertEqual(eth["rx_bps"], 2000.0)
        self.assertEqual(eth["tx_bps"], 500.0)
        # 💡 カウンタ巻き戻りは None
        third = apply_network_rates(
            parse_network_dev(text1), now=1003.0)
        eth = {n["name"]: n for n in third}["eth-rate-test"]
        self.assertIsNone(eth["rx_bps"])


# 📌 systemd 種別別集計
class SystemdByTypeTest(unittest.TestCase):
    TEXT = (
        "a.service loaded active running A\n"
        "b.service loaded active exited B\n"
        "c.service loaded failed failed C\n"
        "d.timer loaded active waiting D\n"
        "e.timer loaded failed failed E\n"
        "f.socket loaded active listening F\n"
        "g.mount loaded active mounted G\n"
        "h.scope loaded active running H\n")

    def test_parse_by_type(self):
        result = parse_systemd_units_by_type(self.TEXT)
        self.assertEqual(result["by_type"]["service"],
                         {"total": 3, "active": 2, "running": 1, "failed": 1})
        self.assertEqual(result["by_type"]["timer"],
                         {"total": 2, "active": 1, "running": 0, "failed": 1})
        self.assertEqual(result["by_type"]["socket"]["total"], 1)
        self.assertEqual(result["by_type"]["mount"]["total"], 1)
        self.assertEqual(result["by_type"]["scope"]["running"], 1)
        self.assertEqual(result["failed_units_by_type"],
                         {"service": ["c.service"],
                          "timer": ["e.timer"]})
        # 💡 従来件数は service のみの意味を保つ
        self.assertEqual(parse_systemd_units(self.TEXT),
                         {"total_units": 3, "running_units": 1,
                          "failed_units": 1})

    def test_failed_units_by_type_command(self):
        text = ("● x.service loaded failed failed X\n"
                "y.timer loaded failed failed Y\n")
        self.assertEqual(parse_failed_units_by_type(text),
                         {"service": ["x.service"],
                          "timer": ["y.timer"]})
        with mock.patch.object(
                metrics, "_run_argv", return_value=(0, text)):
            self.assertEqual(metrics.failed_units_by_type(),
                             {"service": ["x.service"],
                              "timer": ["y.timer"]})
        with mock.patch.object(
                metrics, "_run_argv", return_value=(1, "")):
            self.assertEqual(metrics.failed_units_by_type(), {})


# 📌 更新パッケージ詳細
class UpdatePackagesTest(unittest.TestCase):
    def test_apt_packages_and_limit(self):
        text = ("Listing... Done\n"
                "pkg-a/stable 1.0 amd64 [upgradable from: 0.9]\n"
                "pkg-b/stable 2.0 all [upgradable from: 1.9]\n")
        self.assertEqual(parse_apt_packages(text), [
            {"name": "pkg-a", "version": "1.0"},
            {"name": "pkg-b", "version": "2.0"}])
        many = "Listing... Done\n" + "\n".join(
            f"pkg{i}/stable 1.0 amd64 [upgradable]"
            for i in range(60))
        self.assertEqual(len(parse_apt_packages(many)), 50)

    def test_dnf_and_reboot_packages(self):
        text = ("Last metadata expiration check: 0:01:00 ago\n"
                "pkg-a.x86_64 1.0 updates\n"
                "Obsoleting Packages\n"
                "pkg-b.x86_64 2.0 updates\n")
        self.assertEqual(parse_dnf_packages(text),
                         [{"name": "pkg-a", "version": "1.0"}])
        self.assertEqual(
            parse_reboot_packages("linux-image\nlibc6\nlinux-image\n"),
            ["linux-image", "libc6"])

    def test_overview_collects_details(self):
        files = {
            "/etc/os-release": 'PRETTY_NAME="Example"\nID=example\n',
            "/proc/cpuinfo": "processor : 0\nmodel name : CPU\n",
            "/proc/stat": "btime 1700000000\n",
            "/var/run/reboot-required.pkgs": "linux-image\n",
        }

        def runner(argv, timeout):
            if argv[0] == "systemctl":
                return 0, SystemdByTypeTest.TEXT
            if argv[0] == "apt":
                return 0, ("Listing... Done\n"
                           "pkg-a/stable 1.0 amd64 [upgradable]\n")
            return 127, ""

        collector = OverviewCollector(
            runner=runner,
            read_text=lambda p: files.get(p, ""),
            which=lambda name: f"/usr/bin/{name}",
            exists=lambda p: p == "/var/run/reboot-required")
        overview = collector.collect(
            {"hostname": "h", "memory": {"total": 1},
             "disk": None, "uptime_seconds": 1},
            {"configured": False, "checks": {}},
            {}, None, 0, {})
        systemd = overview["systemd"]
        self.assertEqual(systemd["total_units"], 3)
        self.assertEqual(systemd["by_type"]["timer"]["failed"], 1)
        self.assertEqual(systemd["failed_units_by_type"]["timer"],
                         ["e.timer"])
        updates = overview["updates"]
        self.assertEqual(updates["packages"],
                         [{"name": "pkg-a", "version": "1.0"}])
        self.assertEqual(updates["reboot_packages"], ["linux-image"])
        self.assertTrue(updates["reboot_required"])


# 📊 履歴バケット集約と統計
class HistoryBucketTest(unittest.TestCase):
    def test_bucketize_and_stats(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = HistoryStore(str(Path(tmp) / "h.sqlite3"))
            now = int(time.time())
            for i in range(600):
                store.record({
                    "time": now - 600 + i, "cpu_percent": 10.0,
                    "memory": {"percent": 95.0 if i == 300 else 50.0},
                    "swap": {"percent": 35.0 + i / 30.0},
                    "disk": {"percent": 30.0}, "load": [0.5]})
            rows = store.query(hours=1, max_points=10)
            self.assertLessEqual(len(rows), 10)
            self.assertEqual(rows[-1]["ts"], now - 1)
            self.assertEqual(max(r["memory_max"] for r in rows), 95.0)
            self.assertTrue(all(r["memory"] < 60 for r in rows))
            stats = history_stats(rows)
            self.assertEqual(stats["memory_max"], 95.0)
            self.assertTrue(stats["memory_warn"])
            self.assertTrue(stats["swap_rising"])
            self.assertGreaterEqual(stats["swap_delta"], 5)
            # 💡 集約なしでも max フィールドを持つ
            few = store.query(hours=0.01, max_points=240)
            self.assertTrue(
                all("memory_max" in r and "swap_max" in r
                    for r in few))

    def test_empty_stats(self):
        stats = history_stats([])
        self.assertIsNone(stats["memory_avg"])
        self.assertIsNone(stats["swap_delta"])
        self.assertFalse(stats["memory_warn"])
        self.assertFalse(stats["swap_rising"])


# ⚙️ 設定検証（services テーブル形式・更新確認先）
class ConfigExtensionTest(unittest.TestCase):
    def test_services_table_form(self):
        cfg = validate_config({"portal": {
            "bind": "127.0.0.1",
            "services": [
                "a.service",
                {"unit": "b.service", "expected": "stopped",
                 "label": "止まってて正常"},
                {"unit": "c.service"}]}})
        # 💡 従来互換: services はユニット名一覧のまま
        self.assertEqual(cfg["services"],
                         ["a.service", "b.service", "c.service"])
        settings = {e["unit"]: e for e in cfg["service_settings"]}
        self.assertEqual(settings["a.service"]["expected"], "running")
        self.assertEqual(settings["a.service"]["label"], "a.service")
        self.assertEqual(settings["b.service"]["expected"], "stopped")
        self.assertEqual(settings["b.service"]["label"],
                         "止まってて正常")
        self.assertEqual(settings["c.service"]["expected"], "running")

    def test_services_invalid_expected(self):
        for services in (
                [{"unit": "a.service", "expected": "up"}],
                [{"unit": "a.service", "expected": True}],
                [{"expected": "running"}],
                [{"unit": "--help"}],
                [123]):
            with self.assertRaises(ConfigError, msg=str(services)):
                validate_config({"portal": {"services": services}})

    def test_update_check_repo_validation(self):
        cfg = validate_config({"portal": {}})
        self.assertEqual(cfg["update_check_repo"], "")
        cfg = validate_config({"portal": {
            "update_check_repo": "owner/repository"}})
        self.assertEqual(cfg["update_check_repo"],
                         "owner/repository")
        for bad in ("owner", "owner/repo/extra", "owner/re po",
                    "https://github.com/owner/repo", True, 123):
            with self.assertRaises(ConfigError, msg=str(bad)):
                validate_config({"portal": {
                    "update_check_repo": bad}})


# 🌐 HTTP 統合
class ServerFixture:
    """ログイン済み Portal を一時ディレクトリで起動する。"""

    def __init__(self, portal_overrides=None):
        self._tmp = tempfile.TemporaryDirectory()
        tmp = Path(self._tmp.name)
        fake_shutdown = tmp / "fake-shutdown"
        fake_shutdown.write_text("#!/bin/sh\nexit 0\n",
                                 encoding="utf-8")
        fake_shutdown.chmod(fake_shutdown.stat().st_mode
                            | stat.S_IXUSR)
        portal = {
            "bind": "127.0.0.1",
            "port": 8801,
            "password_hash": hash_password(PASSWORD,
                                           iterations=1000),
            "api_token_env": "SERVERPORTAL_TEST_TOKEN",
            "services": [
                "example.service",
                {"unit": "stopped.service", "expected": "stopped",
                 "label": "停止が正常"}],
            "history_db": str(tmp / "history.sqlite3"),
            "audit_log": str(tmp / "audit.jsonl"),
        }
        portal.update(portal_overrides or {})
        cfg = validate_config({
            "portal": portal,
            "terminal": {"enabled": True, "shell": "/bin/sh",
                         "shell_args": [], "max_sessions": 2},
            "power": {"enabled": True,
                      "command": str(fake_shutdown),
                      "scheduled_path": str(tmp / "scheduled")},
        })
        os.environ["SERVERPORTAL_TEST_TOKEN"] = "peer-secret-token"
        self.app = PortalApp(cfg)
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
        self.manual_cookie = ""
        self._login()
        status, body = self.request("/api/v1/summary")
        if status != 200:
            # 💡 Secure Cookie は http で CookieJar が送らないため
            # 手動で Cookie ヘッダーを付ける
            for cookie in self.jar:
                if cookie.name == "serverportal_session":
                    self.manual_cookie = \
                        f"{cookie.name}={cookie.value}"
            status, body = self.request("/api/v1/summary")
        assert status == 200, body
        summary = json.loads(body)
        self.csrf = summary["csrf_token"]
        self.summary = summary

    def _login(self):
        body = urlencode({"password": PASSWORD}).encode()
        try:
            self.opener.open(urllib.request.Request(
                self.base + "/login", data=body, method="POST"),
                timeout=10).read()
        except urllib.error.HTTPError:
            pass

    def request(self, path, method="GET", payload=None, csrf=True,
                opener=None, headers=None):
        all_headers = dict(headers or {})
        if getattr(self, "manual_cookie", "") and opener is None:
            all_headers.setdefault("Cookie", self.manual_cookie)
        data = None
        if payload is not None:
            data = json.dumps(payload).encode()
            all_headers["Content-Type"] = "application/json"
        if csrf and method == "POST":
            all_headers["X-CSRF-Token"] = getattr(self, "csrf", "")
        request = urllib.request.Request(
            self.base + path, data=data, method=method,
            headers=all_headers)
        open_fn = (opener or self.opener).open
        try:
            with open_fn(request, timeout=10) as response:
                return response.status, response.read()
        except urllib.error.HTTPError as exc:
            return exc.code, exc.read()

    def get_json(self, path, **kwargs):
        status, body = self.request(path, **kwargs)
        assert status == 200, (path, status, body)
        return json.loads(body)

    def post_json(self, path, payload, **kwargs):
        status, body = self.request(path, "POST", payload, **kwargs)
        return status, json.loads(body or b"{}")

    def reauth(self):
        status, body = self.post_json(
            "/api/v1/reauth", {"password": PASSWORD})
        assert status == 200, body
        return body

    def close(self):
        self.app.terminal.shutdown()
        self.server.shutdown()
        self.server.server_close()
        self._tmp.cleanup()
        os.environ.pop("SERVERPORTAL_TEST_TOKEN", None)


class ReauthAndAuditTest(unittest.TestCase):
    def setUp(self):
        self.fx = ServerFixture()

    def tearDown(self):
        self.fx.close()

    def test_reauth_required_then_allowed(self):
        fx = self.fx
        # 🔐 再認証なしではターミナル作成・電源操作が 403
        status, body = fx.post_json(
            "/api/v1/terminal/sessions", {"cols": 80, "rows": 24})
        self.assertEqual(status, 403)
        self.assertEqual(body["error"], "reauth_required")
        status, body = fx.post_json(
            "/api/v1/power/cancel", {"confirm": True})
        self.assertEqual(status, 403)
        self.assertEqual(body["error"], "reauth_required")
        # 🔐 CSRF なし・誤パスワードは拒否
        status, _ = fx.post_json(
            "/api/v1/reauth", {"password": PASSWORD}, csrf=False)
        self.assertEqual(status, 403)
        status, body = fx.post_json(
            "/api/v1/reauth", {"password": "wrong-password"})
        self.assertEqual(status, 401)
        self.assertEqual(body["error"], "invalid_password")
        # 🔐 正しい再認証で期限が返り、操作できるようになる
        before = int(time.time())
        body = fx.reauth()
        self.assertTrue(body["ok"])
        self.assertGreaterEqual(body["reauth_until"], before + 290)
        self.assertLessEqual(body["reauth_until"], before + 310)
        status, created = fx.post_json(
            "/api/v1/terminal/sessions", {"cols": 80, "rows": 24})
        self.assertEqual(status, 201, created)
        status, _ = fx.post_json(
            f"/api/v1/terminal/sessions/{created['id']}/close", {})
        self.assertEqual(status, 200)
        status, _ = fx.post_json(
            "/api/v1/power/cancel", {"confirm": True})
        self.assertEqual(status, 200)
        # 📝 監査 API（新しい順・マスク・トークン不可）
        fx.app.audit({"event": "dummy", "password": "secret123",
                      "nested": {"api_token": "abc123"}})
        status, raw = fx.request("/api/v1/audit?limit=100")
        self.assertEqual(status, 200)
        self.assertNotIn(b"secret123", raw)
        self.assertNotIn(b"abc123", raw)
        entries = json.loads(raw)["entries"]
        events = [e.get("event") for e in entries]
        self.assertEqual(events[0], "dummy")
        self.assertIn("reauth_success", events)
        self.assertIn("reauth_failure", events)
        dummy = entries[0]
        self.assertEqual(dummy["password"], "***")
        self.assertEqual(dummy["nested"]["api_token"], "***")
        anon = urllib.request.build_opener()
        status, _ = fx.request(
            "/api/v1/audit", opener=anon,
            headers={"Authorization": "Bearer peer-secret-token"})
        self.assertEqual(status, 401)
        status, _ = fx.request("/api/v1/audit", opener=anon)
        self.assertEqual(status, 401)
        # 🔐 未認証の再認証も 401
        status, _ = fx.request(
            "/api/v1/reauth", "POST", {"password": PASSWORD},
            opener=anon, csrf=False)
        self.assertEqual(status, 401)

    def test_reauth_rate_limited(self):
        fx = self.fx
        for _ in range(5):
            status, _ = fx.post_json(
                "/api/v1/reauth", {"password": "wrong-password"})
            self.assertEqual(status, 401)
        status, body = fx.post_json(
            "/api/v1/reauth", {"password": PASSWORD})
        self.assertEqual(status, 429)
        self.assertEqual(body["error"], "too_many_attempts")


class SecurityAndServicesApiTest(unittest.TestCase):
    def setUp(self):
        self.fx = ServerFixture()

    def tearDown(self):
        self.fx.close()

    def test_summary_security_and_cookie_secure(self):
        fx = self.fx
        self.assertEqual(fx.summary["security"]["https"], False)
        self.assertEqual(fx.summary["security"]["cookie_secure"],
                         False)
        summary = fx.get_json(
            "/api/v1/summary",
            headers={"X-Forwarded-Proto": "https"})
        self.assertTrue(summary["security"]["https"])
        self.assertTrue(summary["security"]["cookie_secure"])
        # 🌐 ログイン Cookie への Secure 自動付与
        for headers, expect_secure in (
                ({}, False),
                ({"X-Forwarded-Proto": "https"}, True)):
            conn = http.client.HTTPConnection(
                "127.0.0.1", fx.port, timeout=10)
            conn.request(
                "POST", "/login",
                body=urlencode({"password": PASSWORD}),
                headers={"Content-Type":
                         "application/x-www-form-urlencoded",
                         **headers})
            response = conn.getresponse()
            response.read()
            cookie = response.getheader("Set-Cookie") or ""
            conn.close()
            self.assertEqual("Secure" in cookie, expect_secure,
                             cookie)

    def test_cookie_secure_config_forces_secure(self):
        fx = ServerFixture({"cookie_secure": True})
        try:
            self.assertTrue(fx.summary["security"]["cookie_secure"])
            self.assertFalse(fx.summary["security"]["https"])
        finally:
            fx.close()

    def test_services_expected_label_ok(self):
        fx = self.fx

        def fake_status(unit):
            states = {"example.service": ("active", "running"),
                      "stopped.service": ("inactive", "dead")}
            active, sub = states[unit]
            return {"unit": unit, "active_state": active,
                    "sub_state": sub, "description": "",
                    "main_pid": "", "available": True}

        with mock.patch("serverportal.server.service_status",
                        side_effect=fake_status), \
                mock.patch("serverportal.server.failed_units",
                           return_value=[]), \
                mock.patch(
                    "serverportal.server.failed_units_by_type",
                    return_value={"timer": ["e.timer"]}):
            data = fx.get_json("/api/v1/services")
        services = {s["unit"]: s for s in data["services"]}
        self.assertEqual(services["example.service"]["expected"],
                         "running")
        self.assertTrue(services["example.service"]["ok"])
        self.assertEqual(services["stopped.service"]["expected"],
                         "stopped")
        self.assertEqual(services["stopped.service"]["label"],
                         "停止が正常")
        self.assertTrue(services["stopped.service"]["ok"])
        self.assertEqual(data["failed_units_by_type"],
                         {"timer": ["e.timer"]})

    def test_history_endpoint_stats(self):
        fx = self.fx
        now = int(time.time())
        for i, (memory, swap) in enumerate(
                ((50.0, 30.0), (90.0, 38.0), (60.0, 45.0))):
            fx.app.history.record({
                "time": now - 120 + i * 60, "cpu_percent": 1.0,
                "memory": {"percent": memory},
                "swap": {"percent": swap},
                "disk": {"percent": 10.0}, "load": [0.1]})
        data = fx.get_json("/api/v1/history?hours=1")
        self.assertEqual(len(data["samples"]), 3)
        stats = data["stats"]
        self.assertEqual(stats["memory_max"], 90.0)
        self.assertTrue(stats["memory_warn"])
        self.assertEqual(stats["swap_first"], 30.0)
        self.assertEqual(stats["swap_last"], 45.0)
        self.assertEqual(stats["swap_delta"], 15.0)
        self.assertTrue(stats["swap_rising"])


class UpdateCheckTest(unittest.TestCase):
    def test_unconfigured(self):
        fx = ServerFixture()
        try:
            self.assertEqual(fx.get_json("/api/v1/update-check"),
                             {"configured": False})
            # 💡 summary には更新確認を含めない
            self.assertNotIn("update_check", fx.summary)
        finally:
            fx.close()

    def test_configured_cached_and_error(self):
        fx = ServerFixture(
            {"update_check_repo": "owner/repository"})
        try:
            calls = []

            def fetcher(repo):
                calls.append(repo)
                return {"tag_name": "v99.0.0",
                        "html_url": "https://github.com/"
                                    "owner/repository/releases/v99"}

            fx.app.update_fetcher = fetcher
            data = fx.get_json("/api/v1/update-check")
            self.assertTrue(data["configured"])
            self.assertTrue(data["available"])
            self.assertEqual(data["latest"], "99.0.0")
            self.assertTrue(data["url"].startswith(
                "https://github.com/"))
            self.assertIn("current", data)
            # ⚡ 2 回目はキャッシュで取得しない
            fx.get_json("/api/v1/update-check")
            self.assertEqual(len(calls), 1)
            # 💡 取得失敗でも 200 で error を返す
            fx.app._update_cache = None

            def broken(repo):
                raise RuntimeError("boom")

            fx.app.update_fetcher = broken
            data = fx.get_json("/api/v1/update-check")
            self.assertTrue(data["configured"])
            self.assertIn("error", data)
        finally:
            fx.close()


if __name__ == "__main__":
    unittest.main()
