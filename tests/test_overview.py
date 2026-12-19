# ------------------
# サーバー概要テスト
# ------------------
"""概要パーサー、コレクタのキャッシュ、API 認証を検証する。"""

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
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlencode

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from serverguard import __version__ as guard_version
from serverguard.state import load_state, save_state
from serverportal.metrics import guard_summary
from serverportal.overview import (OverviewCollector,
                                   parse_apt_upgradable,
                                   parse_boot_time, parse_cpuinfo,
                                   parse_dnf_check_update,
                                   parse_ip_addr_json,
                                   parse_os_release,
                                   parse_systemd_units)
from serverportal.server import PortalApp, make_handler
from tests.test_serverportal import make_cfg


# ------------------
# パーサー
# ------------------
class ParserTest(unittest.TestCase):
    def test_os_release(self):
        info = parse_os_release(
            'PRETTY_NAME="Debian GNU/Linux 12 (bookworm)"\n'
            'NAME="Debian GNU/Linux"\nVERSION_ID="12"\nID=debian\n')
        self.assertEqual(info["pretty_name"],
                         "Debian GNU/Linux 12 (bookworm)")
        self.assertEqual(info["version_id"], "12")
        self.assertEqual(info["id"], "debian")

    def test_cpuinfo(self):
        info = parse_cpuinfo(
            "processor\t: 0\nmodel name\t: Example CPU X1000\n\n"
            "processor\t: 1\nmodel name\t: Example CPU X1000\n")
        self.assertEqual(info["model"], "Example CPU X1000")
        self.assertEqual(info["processors"], 2)

    def test_boot_time(self):
        self.assertEqual(
            parse_boot_time("cpu 1 2 3\nbtime 1700000000\n"), 1700000000)
        self.assertIsNone(parse_boot_time("cpu 1 2 3\n"))

    def test_ip_addr_json_excludes_mac(self):
        text = json.dumps([
            {"ifname": "eth0", "address": "aa:bb:cc:dd:ee:ff",
             "addr_info": [
                 {"family": "inet", "local": "192.0.2.10",
                  "prefixlen": 24},
                 {"family": "inet6", "local": "2001:db8::1",
                  "prefixlen": 64},
                 {"family": "inet6", "local": "fe80::1",
                  "prefixlen": 64}]},
            {"ifname": "veth1234", "address": "aa:bb:cc:dd:ee:00",
             "addr_info": [{"family": "inet", "local": "172.17.0.2",
                            "prefixlen": 16}]},
            {"ifname": "lo", "addr_info": [
                {"family": "inet", "local": "127.0.0.1",
                 "prefixlen": 8}]},
        ])
        interfaces = parse_ip_addr_json(text)
        self.assertEqual(interfaces[0]["name"], "eth0")
        self.assertEqual(interfaces[0]["addresses"],
                         ["192.0.2.10/24", "2001:db8::1/64"])
        self.assertNotIn("aa:bb", json.dumps(interfaces))
        virtual = [n for n in interfaces if n["virtual"]]
        self.assertEqual([n["name"] for n in virtual], ["veth1234"])
        self.assertEqual(parse_ip_addr_json("broken"), [])

    def test_systemd_units(self):
        counts = parse_systemd_units(
            "a.service loaded active running A\n"
            "b.service loaded active exited B\n"
            "c.service loaded failed failed C\n"
            "not-a-unit-line\n")
        self.assertEqual(counts, {"total_units": 3,
                                  "running_units": 1,
                                  "failed_units": 1})

    def test_package_updates(self):
        self.assertEqual(parse_apt_upgradable(
            "Listing... Done\n"
            "pkg-a/stable 1.0 amd64 [upgradable from: 0.9]\n"
            "pkg-b/stable 2.0 amd64 [upgradable from: 1.9]\n"), 2)
        self.assertEqual(parse_dnf_check_update(
            "Last metadata expiration check: 0:01:00 ago\n"
            "pkg-a.x86_64 1.0 updates\n"
            "pkg-b.noarch 2.0 updates\n"), 2)


# ------------------
# コレクタ
# ------------------
class CollectorTest(unittest.TestCase):
    def _collector(self, calls):
        files = {
            "/etc/os-release": 'PRETTY_NAME="Example Linux 1"\n'
                               'NAME="Example Linux"\nID=example\n',
            "/proc/cpuinfo": "processor : 0\n"
                             "model name : Example CPU\n",
            "/proc/stat": "btime 1700000000\n",
        }

        def runner(argv, timeout):
            calls.append(tuple(argv))
            if argv[:2] == ["ip", "-j"]:
                return 0, json.dumps([{
                    "ifname": "eth0",
                    "addr_info": [{"local": "192.0.2.10",
                                   "prefixlen": 24}]}])
            if argv[0] == "systemd-detect-virt":
                return 0, "kvm\n"
            if argv[0] == "systemctl":
                return 0, "a.service loaded active running A\n"
            if argv[0] == "apt":
                return 0, ("Listing... Done\n"
                           "pkg/stable 1.0 amd64 [upgradable]\n")
            return 127, ""

        return OverviewCollector(
            runner=runner,
            read_text=lambda p: files.get(p, ""),
            which=lambda name: f"/usr/bin/{name}",
            exists=lambda p: p == "/var/run/reboot-required")

    def test_collect_and_cache(self):
        calls = []
        collector = self._collector(calls)
        metrics = {"hostname": "host-a", "uptime_seconds": 3600,
                   "memory": {"total": 1024},
                   "disk": {"total": 2048, "free": 1024,
                            "percent": 50.0}}
        guard = {"configured": True, "available": True,
                 "guard_version": "1.4.0", "stale": False,
                 "checks": {"a": {"status": "ok"},
                            "b": {"status": "down"}}}
        features = {"terminal": {"enabled": True},
                    "files": {"enabled": True, "allow_write": False},
                    "docker": {"enabled": False,
                               "allow_actions": False}}
        docker = {"enabled": False, "present": True,
                  "available": None, "version": None,
                  "containers_total": None,
                  "containers_running": None}
        overview = collector.collect(
            metrics, guard, features,
            [{"ok": True}, {"ok": False}], 2, docker)
        self.assertEqual(overview["os"]["pretty_name"],
                         "Example Linux 1")
        self.assertEqual(overview["cpu"]["model"], "Example CPU")
        self.assertEqual(overview["virtualization"], "kvm")
        self.assertEqual(overview["interfaces"][0]["addresses"],
                         ["192.0.2.10/24"])
        self.assertEqual(overview["systemd"]["running_units"], 1)
        self.assertEqual(overview["updates"]["available_count"], 1)
        self.assertTrue(overview["updates"]["reboot_required"])
        self.assertEqual(overview["guard"]["ok"], 1)
        self.assertEqual(overview["guard"]["down"], 1)
        self.assertEqual(overview["peers"], {"configured": 2, "ok": 1})
        self.assertTrue(overview["features"]["terminal"])
        self.assertEqual(overview["versions"]["guard"], "1.4.0")
        self.assertEqual(overview["boot_time"], 1700000000)
        # ------------------
        # 2 回目はキャッシュで外部コマンドを叩かない
        # ------------------
        call_count = len(calls)
        collector.collect(metrics, guard, features, [], 0, docker)
        self.assertEqual(len(calls), call_count)


# ------------------
# Guard バージョン記録
# ------------------
class GuardVersionTest(unittest.TestCase):
    def test_state_records_guard_version(self):
        with tempfile.TemporaryDirectory() as tmp:
            save_state(tmp, {"version": 1, "checks": {}})
            state = load_state(tmp)
            self.assertEqual(state["guard_version"], guard_version)
            summary = guard_summary(tmp)
            self.assertEqual(summary["guard_version"], guard_version)


# ------------------
# API
# ------------------
class OverviewApiTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        os.environ["SERVERPORTAL_TEST_TOKEN"] = "peer-secret-token"
        self.app = PortalApp(make_cfg(self._tmp.name))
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
                return resp.status, resp.read()
        except urllib.error.HTTPError as exc:
            return exc.code, exc.read()

    def test_overview_requires_auth_and_in_summary(self):
        status, _body = self._get("/api/v1/overview")
        self.assertEqual(status, 401)
        jar = CookieJar()
        opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(jar))
        data = urlencode({"password": "test-password-123"}).encode()
        with opener.open(
                urllib.request.Request(self.base + "/login", data=data),
                timeout=10) as resp:
            self.assertEqual(resp.status, 200)
        status, body = self._get("/api/v1/overview", opener=opener)
        self.assertEqual(status, 200)
        overview = json.loads(body)
        self.assertIn("os", overview)
        self.assertIn("interfaces", overview)
        self.assertIn("updates", overview)
        self.assertEqual(overview["versions"]["portal"], "1.5.0")
        status, body = self._get("/api/v1/summary", opener=opener)
        self.assertEqual(status, 200)
        self.assertIn("overview", json.loads(body))

    def test_overview_via_api_token(self):
        status, body = self._get(
            "/api/v1/overview",
            headers={"Authorization": "Bearer peer-secret-token"})
        self.assertEqual(status, 200)
        # ------------------
        # トークン経由ではピア集約しない（再帰防止）
        # ------------------
        self.assertIsNone(json.loads(body)["peers"]["ok"])


if __name__ == "__main__":
    unittest.main()
