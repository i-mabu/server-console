# 🧪 追加機能 API 統合テスト
"""ターミナル・ファイル・Docker の opt-in、CSRF、監査を検証する。"""

from __future__ import annotations

import base64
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
from serverportal.server import PortalApp, make_handler

PASSWORD = "test-password-123"

# 🤖 偽 docker コマンド
FAKE_DOCKER = """#!/bin/sh
case "$1" in
  version) echo "27.0.0" ;;
  ps) echo '{"ID":"abc123","Names":"web","Image":"nginx:latest","State":"running","Status":"Up 2 hours","Ports":"80/tcp","CreatedAt":"2026-12-14 10:00:00 +0900 JST"}' ;;
  stats) echo '{"ID":"abc123","Name":"web","CPUPerc":"1.50%","MemUsage":"10MiB / 1GiB","MemPerc":"1.00%","NetIO":"1kB / 2kB","BlockIO":"0B / 0B","PIDs":"3"}' ;;
  images) echo '{"Repository":"nginx","Tag":"latest","ID":"sha256:abc","Size":"100MB","CreatedAt":"2026-12-01"}' ;;
  volume) echo '{"Name":"data","Driver":"local"}' ;;
  network) echo '{"ID":"net1","Name":"bridge","Driver":"bridge","Scope":"local"}' ;;
  inspect) echo '[{"Id":"abc123","Name":"/web","Created":"2026-12-14T10:00:00Z","Config":{"Image":"nginx:latest","Env":["SECRET=hidden"]},"State":{"Status":"running","Running":true,"ExitCode":0},"RestartCount":0,"NetworkSettings":{"Ports":{"80/tcp":[{"HostIp":"0.0.0.0","HostPort":"8080"}]},"Networks":{"bridge":{}}},"Mounts":[]}]' ;;
  logs) echo "hello from container" ;;
  start|stop|restart) echo "$2" ;;
  *) echo "unknown" >&2; exit 1 ;;
esac
"""


def make_cfg(tmp: str, root: Path, docker_cmd: str,
             enabled: bool = True) -> dict:
    portal = {
        "bind": "127.0.0.1",
        "port": 8801,
        "password_hash": hash_password(PASSWORD, iterations=1000),
        "history_db": str(Path(tmp) / "history.sqlite3"),
        "audit_log": str(Path(tmp) / "audit.jsonl"),
    }
    raw = {"portal": portal}
    if enabled:
        raw["terminal"] = {"enabled": True, "shell": "/bin/sh",
                           "shell_args": [], "max_sessions": 2}
        raw["files"] = {"enabled": True, "roots": [str(root)],
                        "allow_write": True}
        raw["docker"] = {"enabled": True, "allow_actions": True,
                         "command": docker_cmd}
    return validate_config(raw)


class FeatureConfigTest(unittest.TestCase):
    # 🔐 有効化にはパスワード必須
    def test_features_require_password(self):
        for section in ("terminal", "files", "docker"):
            raw = {"portal": {"bind": "127.0.0.1", "password_hash": ""},
                   section: {"enabled": True,
                             "roots": ["/srv"]}}
            with self.assertRaises(ConfigError, msg=section):
                validate_config(raw)

    # ⚙️ 旧設定（新項目なし）は無効で通る
    def test_legacy_config_defaults_disabled(self):
        cfg = validate_config({"portal": {"bind": "127.0.0.1"}})
        for section in ("terminal", "files", "docker"):
            self.assertFalse(cfg[section]["enabled"])

    # 🔐 文字列 "false" 等の非bool値で危険機能を有効化させない
    def test_non_bool_flags_rejected(self):
        password = hash_password(PASSWORD, iterations=1000)
        cases = [
            {"terminal": {"enabled": "false"}},
            {"terminal": {"enabled": 1}},
            {"files": {"enabled": "false", "roots": ["/srv"]}},
            {"files": {"enabled": True, "roots": ["/srv"],
                       "allow_write": "false"}},
            {"files": {"trash": "false"}},
            {"docker": {"enabled": "false"}},
            {"docker": {"enabled": True, "allow_actions": "false"}},
            {"power": {"enabled": "false"}},
            {"power": {"enabled": True, "allow_shutdown": "false"}},
            {"portal": {"allow_actions": "false",
                        "services": ["example.service"]}},
            {"portal": {"cookie_secure": "false"}},
        ]
        for extra in cases:
            raw = {"portal": {"bind": "127.0.0.1",
                              "password_hash": password}}
            for key, value in extra.items():
                if key == "portal":
                    raw["portal"].update(value)
                else:
                    raw[key] = value
            with self.assertRaises(ConfigError, msg=str(extra)):
                validate_config(raw)

    # 📌 files は roots 必須
    def test_files_require_roots(self):
        with self.assertRaises(ConfigError):
            validate_config({
                "portal": {"password_hash": hash_password(
                    PASSWORD, iterations=1000)},
                "files": {"enabled": True, "roots": []}})


class FeatureApiTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        tmp = Path(self._tmp.name)
        self.root = tmp / "root"
        self.root.mkdir()
        (self.root / "hello.txt").write_text("hello\n", encoding="utf-8")
        self.docker_cmd = tmp / "fake-docker"
        self.docker_cmd.write_text(FAKE_DOCKER, encoding="utf-8")
        self.docker_cmd.chmod(self.docker_cmd.stat().st_mode
                              | stat.S_IXUSR)
        cfg = make_cfg(self._tmp.name, self.root, str(self.docker_cmd))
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
        self._login()
        summary = self._get_json("/api/v1/summary")
        self.csrf = summary["csrf_token"]
        # 🔐 電源・ターミナルは再認証必須のため先に通す
        status, _ = self._post_json("/api/v1/reauth",
                                    {"password": PASSWORD})
        self.assertEqual(status, 200)
        self.features = summary["features"]

    def tearDown(self):
        self.app.terminal.shutdown()
        self.server.shutdown()
        self.server.server_close()
        self._tmp.cleanup()

    # 🌐 HTTP ヘルパー
    def _login(self):
        body = urlencode({"password": PASSWORD}).encode()
        request = urllib.request.Request(
            self.base + "/login", data=body, method="POST")
        try:
            self.opener.open(request)
        except urllib.error.HTTPError:
            pass

    def _request(self, path, method="GET", payload=None, raw=None,
                 csrf=True, opener=None):
        headers = {}
        data = raw
        if payload is not None:
            data = json.dumps(payload).encode()
            headers["Content-Type"] = "application/json"
        if csrf and method == "POST":
            headers["X-CSRF-Token"] = getattr(self, "csrf", "")
        request = urllib.request.Request(
            self.base + path, data=data, method=method, headers=headers)
        open_fn = (opener or self.opener).open
        try:
            with open_fn(request) as response:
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

    # 🔄 summary に機能状態が出る
    def test_features_in_summary(self):
        self.assertTrue(self.features["terminal"]["enabled"])
        self.assertTrue(self.features["files"]["enabled"])
        self.assertEqual(self.features["files"]["roots"][0]["name"],
                         "root")
        self.assertTrue(self.features["docker"]["allow_actions"])

    # 📌 CSRF なし変更は 403
    def test_csrf_required(self):
        status, _ = self._post_json(
            "/api/v1/files/mkdir", {"root": 0, "path": "x"}, csrf=False)
        self.assertEqual(status, 403)
        status, _ = self._post_json(
            "/api/v1/terminal/sessions", {}, csrf=False)
        self.assertEqual(status, 403)

    # 🔐 未認証は 401
    def test_unauthenticated(self):
        anon = urllib.request.build_opener()
        status, _ = self._request("/api/v1/files/list?root=0",
                                  opener=anon)
        self.assertEqual(status, 401)
        status, _ = self._request("/api/v1/docker/containers",
                                  opener=anon)
        self.assertEqual(status, 401)

    # 🤖 ターミナルでコマンド実行
    def test_terminal_echo(self):
        status, created = self._post_json(
            "/api/v1/terminal/sessions", {"cols": 100, "rows": 30})
        self.assertEqual(status, 201, created)
        session_id = created["id"]
        status, _ = self._post_json(
            f"/api/v1/terminal/sessions/{session_id}/input",
            {"data": "echo hello-$((6*7))\n"})
        self.assertEqual(status, 200)
        output = b""
        since = 0
        for _ in range(50):
            data = self._get_json(
                f"/api/v1/terminal/sessions/{session_id}/output"
                f"?since={since}")
            since = data["next"]
            output += base64.b64decode(data["data_b64"])
            if b"hello-42" in output:
                break
            time.sleep(0.1)
        self.assertIn(b"hello-42", output)
        status, closed = self._post_json(
            f"/api/v1/terminal/sessions/{session_id}/close", {})
        self.assertEqual(status, 200)
        self.assertTrue(closed["ok"])

    # 📁 ファイル一式
    def test_files_flow(self):
        listing = self._get_json("/api/v1/files/list?root=0")
        names = [e["name"] for e in listing["entries"]]
        self.assertIn("hello.txt", names)
        read = self._get_json("/api/v1/files/read?root=0&path=hello.txt")
        self.assertEqual(read["content"], "hello\n")
        status, _ = self._post_json("/api/v1/files/write", {
            "root": 0, "path": "hello.txt", "content": "updated\n",
            "overwrite": True})
        self.assertEqual(status, 200)
        status, _ = self._request(
            "/api/v1/files/upload?root=0&path=&name=up.txt",
            "POST", raw=b"uploaded")
        self.assertEqual(status, 200)
        status, body = self._request(
            "/api/v1/files/download?root=0&path=up.txt")
        self.assertEqual(status, 200)
        self.assertEqual(body, b"uploaded")
        # 🧭 ルート外は拒否
        status, _ = self._request(
            "/api/v1/files/read?root=0&path=../secret")
        self.assertEqual(status, 403)
        status, _ = self._post_json("/api/v1/files/delete", {
            "root": 0, "path": "up.txt", "confirm": True})
        self.assertEqual(status, 200)
        self.assertFalse((self.root / "up.txt").exists())

    # 🤖 Docker 一式（偽コマンド）
    def test_docker_flow(self):
        containers = self._get_json("/api/v1/docker/containers")
        self.assertEqual(containers["containers"][0]["name"], "web")
        inspect = self._get_json(
            "/api/v1/docker/containers/abc123/inspect")
        self.assertEqual(inspect["name"], "web")
        self.assertNotIn("SECRET", json.dumps(inspect))
        logs = self._get_json("/api/v1/docker/containers/abc123/logs")
        self.assertIn("hello from container", logs["lines"][0])
        images = self._get_json("/api/v1/docker/images")
        self.assertEqual(images["images"][0]["repository"], "nginx")
        status, _ = self._post_json(
            "/api/v1/docker/containers/abc123/action",
            {"action": "restart", "confirm": True})
        self.assertEqual(status, 200)
        status, _ = self._post_json(
            "/api/v1/docker/containers/--privileged/action",
            {"action": "restart", "confirm": True})
        self.assertIn(status, (400, 404))


class DisabledFeatureTest(unittest.TestCase):
    # 📌 無効時は 403
    def test_disabled_returns_403(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "root"
            root.mkdir()
            cfg = make_cfg(tmp, root, "docker", enabled=False)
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
                for path in ("/api/v1/files/list?root=0",
                             "/api/v1/docker/containers",
                             "/api/v1/terminal/sessions/x/output"):
                    try:
                        opener.open(f"http://127.0.0.1:{port}{path}")
                        self.fail(f"{path} が 403 ではありません")
                    except urllib.error.HTTPError as exc:
                        self.assertEqual(exc.code, 403, path)
            finally:
                app.terminal.shutdown()
                server.shutdown()
                server.server_close()


if __name__ == "__main__":
    unittest.main()
