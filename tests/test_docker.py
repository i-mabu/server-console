# ------------------
# Docker バックエンドのテスト
# ------------------
"""docker CLI はフィクスチャと runner 注入で検証する（実機不要）。"""

from __future__ import annotations

import json
import subprocess
import unittest

from serverportal.docker import (
    DockerClient,
    DockerError,
    parse_containers,
    parse_images,
    parse_json_lines,
    parse_networks,
    parse_stats,
    parse_volumes,
    validate_container_ref,
)


# ------------------
# フィクスチャ
# ------------------
CONTAINERS_TEXT = "\n".join([
    json.dumps({
        "ID": "a1b2c3d4e5f6", "Image": "nginx:1.27",
        "Command": "\"nginx -g 'daemon off;'\"",
        "CreatedAt": "2026-12-14 10:00:00 +0900 JST",
        "Status": "Up 2 hours", "Ports": "0.0.0.0:8080->80/tcp",
        "Names": "web", "State": "running",
    }),
    json.dumps({
        "ID": "f6e5d4c3b2a1", "Image": "postgres:16",
        "CreatedAt": "2026-12-13 09:00:00 +0900 JST",
        "Status": "Exited (0) 3 days ago", "Ports": "",
        "Names": "db", "State": "exited",
    }),
    # ------------------
    # 壊れた行と欠落フィールド
    # ------------------
    "not json at all",
    json.dumps({"ID": "only-id"}),
    "",
])

IMAGES_TEXT = "\n".join([
    json.dumps({
        "Repository": "nginx", "Tag": "1.27", "ID": "sha256:aaa",
        "CreatedAt": "2026-12-01 00:00:00 +0900 JST", "Size": "192MB",
    }),
    json.dumps({
        "Repository": "<none>", "Tag": "<none>", "ID": "sha256:bbb",
        "CreatedAt": "2026-11-01 00:00:00 +0900 JST", "Size": "10MB",
    }),
])

VOLUMES_TEXT = "\n".join([
    json.dumps({"Name": "db-data", "Driver": "local",
                "Mountpoint": "/var/lib/docker/volumes/db-data/_data"}),
    json.dumps({"Name": "cache", "Driver": "local"}),
])

NETWORKS_TEXT = "\n".join([
    json.dumps({"ID": "net1", "Name": "bridge", "Driver": "bridge",
                "Scope": "local"}),
    json.dumps({"ID": "net2", "Name": "host", "Driver": "host",
                "Scope": "local"}),
])

STATS_TEXT = "\n".join([
    json.dumps({
        "ID": "a1b2c3d4e5f6", "Name": "web", "CPUPerc": "1.25%",
        "MemUsage": "50MiB / 1GiB", "MemPerc": "4.88%",
        "NetIO": "1kB / 2kB", "BlockIO": "0B / 0B", "PIDs": "5",
    }),
])

INSPECT_TEXT = json.dumps([{
    "Id": "a1b2c3d4e5f6" + "0" * 52,
    "Name": "/web",
    "Image": "sha256:aaa",
    "Created": "2026-12-14T10:00:00.123456789Z",
    "RestartCount": 2,
    "State": {
        "Status": "running", "Running": True, "ExitCode": 0,
        "StartedAt": "2026-12-14T10:00:01Z",
        "FinishedAt": "0001-01-01T00:00:00Z",
    },
    "Config": {
        "Image": "nginx:1.27",
        "Env": ["SECRET_TOKEN=do-not-leak"],
        "Labels": {"com.example.secret": "do-not-leak-either"},
    },
    "HostConfig": {"PortBindings": {}},
    "NetworkSettings": {
        "Ports": {
            "443/tcp": None,
            "80/tcp": [{"HostIp": "0.0.0.0", "HostPort": "8080"},
                       {"HostIp": "::", "HostPort": "8080"}],
        },
        "Networks": {"bridge": {}, "app-net": {}},
    },
    "Mounts": [
        {"Type": "volume", "Source": "/var/lib/docker/volumes/x/_data",
         "Destination": "/data", "Mode": "rw", "RW": True},
        {"Type": "bind", "Source": "/srv/site",
         "Destination": "/usr/share/nginx/html", "Mode": "",
         "RW": False},
    ],
}])


# ------------------
# runner 注入用の偽実行器
# ------------------
class FakeRunner:
    """呼び出しを記録し、決めた応答（または例外）を返す。"""

    def __init__(self, code: int = 0, stdout: str = "",
                 stderr: str = "",
                 error: Exception | None = None) -> None:
        self.code = code
        self.stdout = stdout
        self.stderr = stderr
        self.error = error
        self.calls: list[tuple[list[str], float]] = []

    def __call__(self, argv: list[str],
                 timeout: float) -> tuple[int, str, str]:
        self.calls.append((list(argv), timeout))
        if self.error is not None:
            raise self.error
        return self.code, self.stdout, self.stderr


def make_client(runner: FakeRunner, **overrides: object) -> DockerClient:
    cfg: dict[str, object] = {"enabled": True, "allow_actions": True,
                              "command": "docker",
                              "timeout_seconds": 7.5}
    cfg.update(overrides)
    return DockerClient(cfg, runner=runner)


# ------------------
# 参照検証
# ------------------
class ValidateContainerRefTest(unittest.TestCase):
    def test_valid_refs(self) -> None:
        for ref in ("web", "a1b2c3d4e5f6", "my-app_1.2", "A",
                    "9lives", "a" * 128):
            self.assertTrue(validate_container_ref(ref), ref)

    def test_invalid_refs(self) -> None:
        for ref in ("", "-web", "--help", "web app", "web;rm -rf /",
                    "web/app", "web:app", "$(reboot)", "web|cat",
                    "_web", ".web", "a" * 129, "web\nnext", "ウェブ"):
            self.assertFalse(validate_container_ref(ref), ref)


# ------------------
# 解析関数
# ------------------
class ParseTest(unittest.TestCase):
    def test_parse_json_lines_skips_broken(self) -> None:
        text = '{"a": 1}\n壊れた行\n[1, 2]\n\n{"b": 2}\n'
        self.assertEqual(parse_json_lines(text), [{"a": 1}, {"b": 2}])

    def test_parse_containers(self) -> None:
        rows = parse_containers(CONTAINERS_TEXT)
        self.assertEqual(len(rows), 3)
        self.assertEqual(rows[0], {
            "id": "a1b2c3d4e5f6", "name": "web", "image": "nginx:1.27",
            "state": "running", "status": "Up 2 hours",
            "ports": "0.0.0.0:8080->80/tcp",
            "created_at": "2026-12-14 10:00:00 +0900 JST",
        })
        self.assertEqual(rows[1]["state"], "exited")
        # ------------------
        # 欠落フィールドは空文字
        # ------------------
        self.assertEqual(rows[2], {
            "id": "only-id", "name": "", "image": "", "state": "",
            "status": "", "ports": "", "created_at": "",
        })

    def test_parse_images_includes_dangling(self) -> None:
        rows = parse_images(IMAGES_TEXT)
        self.assertEqual(rows[0], {
            "id": "sha256:aaa", "repository": "nginx", "tag": "1.27",
            "size": "192MB",
            "created_at": "2026-12-01 00:00:00 +0900 JST",
        })
        self.assertEqual(rows[1]["repository"], "<none>")
        self.assertEqual(rows[1]["tag"], "<none>")

    def test_parse_volumes_and_networks(self) -> None:
        self.assertEqual(parse_volumes(VOLUMES_TEXT), [
            {"name": "db-data", "driver": "local"},
            {"name": "cache", "driver": "local"},
        ])
        self.assertEqual(parse_networks(NETWORKS_TEXT), [
            {"id": "net1", "name": "bridge", "driver": "bridge",
             "scope": "local"},
            {"id": "net2", "name": "host", "driver": "host",
             "scope": "local"},
        ])

    def test_parse_stats(self) -> None:
        self.assertEqual(parse_stats(STATS_TEXT), [{
            "id": "a1b2c3d4e5f6", "name": "web",
            "cpu_percent": "1.25%",
            "memory_usage": "50MiB / 1GiB", "mem_percent": "4.88%",
            "net_io": "1kB / 2kB", "block_io": "0B / 0B", "pids": 5,
        }])


# ------------------
# 一覧取得の argv
# ------------------
class ListCommandTest(unittest.TestCase):
    def test_containers_argv_and_timeout(self) -> None:
        runner = FakeRunner(stdout=CONTAINERS_TEXT)
        rows = make_client(runner).containers()
        self.assertEqual(len(rows), 3)
        self.assertEqual(runner.calls, [(
            ["docker", "ps", "-a", "--format", "{{json .}}"], 7.5)])

    def test_images_volumes_networks_argv(self) -> None:
        runner = FakeRunner(stdout="")
        client = make_client(runner)
        client.images()
        client.volumes()
        client.networks()
        self.assertEqual([call[0] for call in runner.calls], [
            ["docker", "images", "--format", "{{json .}}"],
            ["docker", "volume", "ls", "--format", "{{json .}}"],
            ["docker", "network", "ls", "--format", "{{json .}}"],
        ])

    def test_stats_argv_with_and_without_ref(self) -> None:
        runner = FakeRunner(stdout=STATS_TEXT)
        client = make_client(runner)
        client.stats()
        client.stats("web")
        self.assertEqual([call[0] for call in runner.calls], [
            ["docker", "stats", "--no-stream",
             "--format", "{{json .}}"],
            ["docker", "stats", "--no-stream",
             "--format", "{{json .}}", "web"],
        ])

    def test_stats_rejects_injection_ref(self) -> None:
        runner = FakeRunner(stdout=STATS_TEXT)
        with self.assertRaises(DockerError) as caught:
            make_client(runner).stats("--all")
        self.assertEqual(caught.exception.status, 400)
        self.assertEqual(runner.calls, [])

    def test_custom_command_path_and_defaults(self) -> None:
        runner = FakeRunner(stdout="")
        client = DockerClient(
            {"enabled": True, "command": "/usr/bin/docker"},
            runner=runner)
        client.containers()
        self.assertEqual(runner.calls[0][0][0], "/usr/bin/docker")
        # ------------------
        # timeout 未指定時は既定値が渡る
        # ------------------
        self.assertEqual(runner.calls[0][1], 30.0)

    def test_disabled_client_refuses_without_running(self) -> None:
        runner = FakeRunner(stdout=CONTAINERS_TEXT)
        client = make_client(runner, enabled=False)
        with self.assertRaises(DockerError) as caught:
            client.containers()
        self.assertEqual(caught.exception.status, 403)
        self.assertEqual(runner.calls, [])


# ------------------
# inspect
# ------------------
class InspectTest(unittest.TestCase):
    def test_inspect_summary(self) -> None:
        runner = FakeRunner(stdout=INSPECT_TEXT)
        summary = make_client(runner).inspect("web")
        self.assertEqual(runner.calls[0][0],
                         ["docker", "inspect", "--", "web"])
        self.assertEqual(summary["name"], "web")
        self.assertEqual(summary["image"], "nginx:1.27")
        self.assertEqual(summary["created"],
                         "2026-12-14T10:00:00.123456789Z")
        self.assertEqual(summary["state"], {
            "status": "running", "running": True, "exit_code": 0,
            "started_at": "2026-12-14T10:00:01Z",
            "finished_at": "0001-01-01T00:00:00Z",
        })
        self.assertEqual(summary["restart_count"], 2)
        self.assertEqual(summary["ports"], [
            {"container_port": "80/tcp", "host_ip": "0.0.0.0",
             "host_port": "8080", "protocol": "tcp"},
            {"container_port": "80/tcp", "host_ip": "::",
             "host_port": "8080", "protocol": "tcp"},
            {"container_port": "443/tcp", "host_ip": "",
             "host_port": "", "protocol": "tcp"},
        ])
        self.assertEqual(summary["mounts"], [
            {"type": "volume",
             "source": "/var/lib/docker/volumes/x/_data",
             "destination": "/data", "mode": "rw"},
            {"type": "bind", "source": "/srv/site",
             "destination": "/usr/share/nginx/html", "mode": "ro"},
        ])
        self.assertEqual(summary["networks"], ["app-net", "bridge"])
        # ------------------
        # env・labels の秘密は一切含めない
        # ------------------
        self.assertNotIn("do-not-leak", json.dumps(summary))
        self.assertNotIn("env", summary)
        self.assertNotIn("labels", summary)

    def test_inspect_invalid_ref_and_bad_output(self) -> None:
        runner = FakeRunner(stdout="[]")
        client = make_client(runner)
        with self.assertRaises(DockerError) as caught:
            client.inspect("-f")
        self.assertEqual(caught.exception.status, 400)
        self.assertEqual(runner.calls, [])
        with self.assertRaises(DockerError) as caught:
            client.inspect("web")
        self.assertEqual(caught.exception.status, 502)


# ------------------
# ログ
# ------------------
class LogsTest(unittest.TestCase):
    def test_logs_combines_stdout_and_stderr(self) -> None:
        runner = FakeRunner(stdout="out1\nout2",
                            stderr="err1\nerr2\n")
        result = make_client(runner).logs("web", tail=50)
        self.assertEqual(runner.calls[0][0],
                         ["docker", "logs", "--tail", "50", "--", "web"])
        self.assertEqual(result, {"lines": ["out1", "out2",
                                            "err1", "err2"]})

    def test_logs_tail_clamped(self) -> None:
        runner = FakeRunner(stdout="x\n")
        client = make_client(runner)
        client.logs("web", tail=0)
        client.logs("web", tail=99999)
        self.assertEqual(runner.calls[0][0][3], "1")
        self.assertEqual(runner.calls[1][0][3], "2000")

    def test_logs_truncated_by_bytes(self) -> None:
        # ------------------
        # 1 行 1KB × 1000 行でバイト上限を超えさせる
        # ------------------
        stdout = "\n".join(f"line{i:04d}-" + "x" * 1000
                           for i in range(1000)) + "\n"
        runner = FakeRunner(stdout=stdout)
        lines = make_client(runner).logs("web", tail=2000)["lines"]
        total = sum(len(line.encode("utf-8")) + 1 for line in lines)
        self.assertLessEqual(total, 256 * 1024)
        # ------------------
        # 直近の行が残る
        # ------------------
        self.assertTrue(lines[-1].startswith("line0999-"))


# ------------------
# 操作
# ------------------
class ActionTest(unittest.TestCase):
    def test_action_argv_and_message(self) -> None:
        runner = FakeRunner(stdout="web\n")
        result = make_client(runner).action("web", "restart")
        self.assertEqual(runner.calls[0][0],
                         ["docker", "restart", "--", "web"])
        self.assertTrue(result["ok"])
        self.assertIn("web", result["message"])
        self.assertIn("restart", result["message"])

    def test_action_not_allowed_is_403(self) -> None:
        runner = FakeRunner()
        client = make_client(runner, allow_actions=False)
        with self.assertRaises(DockerError) as caught:
            client.action("web", "start")
        self.assertEqual(caught.exception.status, 403)
        self.assertEqual(runner.calls, [])

    def test_invalid_action_is_400(self) -> None:
        runner = FakeRunner()
        client = make_client(runner)
        for action in ("rm", "kill", "exec", "", "START"):
            with self.assertRaises(DockerError) as caught:
                client.action("web", action)
            self.assertEqual(caught.exception.status, 400, action)
        self.assertEqual(runner.calls, [])

    def test_action_invalid_ref_is_400(self) -> None:
        runner = FakeRunner()
        with self.assertRaises(DockerError) as caught:
            make_client(runner).action("web;reboot", "stop")
        self.assertEqual(caught.exception.status, 400)
        self.assertEqual(runner.calls, [])


# ------------------
# エラー変換
# ------------------
class ErrorConversionTest(unittest.TestCase):
    def test_missing_command_is_503(self) -> None:
        runner = FakeRunner(error=FileNotFoundError("docker"))
        with self.assertRaises(DockerError) as caught:
            make_client(runner).containers()
        self.assertEqual(caught.exception.status, 503)
        self.assertIn("見つかりません", str(caught.exception))

    def test_daemon_error_is_502_with_summary(self) -> None:
        runner = FakeRunner(
            code=1,
            stderr="Cannot connect to the Docker daemon at "
                   "unix:///var/run/docker.sock. Is the docker daemon "
                   "running?\n")
        with self.assertRaises(DockerError) as caught:
            make_client(runner).containers()
        self.assertEqual(caught.exception.status, 502)
        self.assertIn("Cannot connect", str(caught.exception))

    def test_stderr_summary_truncated_and_masked(self) -> None:
        runner = FakeRunner(
            code=1, stderr="token=hunter2 " + "x" * 1000)
        with self.assertRaises(DockerError) as caught:
            make_client(runner).containers()
        message = str(caught.exception)
        self.assertNotIn("hunter2", message)
        self.assertLess(len(message), 500)

    def test_timeout_is_504(self) -> None:
        runner = FakeRunner(
            error=subprocess.TimeoutExpired(cmd=["docker"], timeout=7.5))
        with self.assertRaises(DockerError) as caught:
            make_client(runner).containers()
        self.assertEqual(caught.exception.status, 504)


# ------------------
# 利用可否確認
# ------------------
class AvailableTest(unittest.TestCase):
    def test_available_success(self) -> None:
        runner = FakeRunner(stdout="27.3.1\n")
        result = make_client(runner).available()
        self.assertEqual(runner.calls[0][0],
                         ["docker", "version", "--format",
                          "{{.Server.Version}}"])
        self.assertEqual(result, {"available": True,
                                  "version": "27.3.1", "error": ""})

    def test_available_never_raises(self) -> None:
        for runner in (
                FakeRunner(error=FileNotFoundError("docker")),
                FakeRunner(code=1, stderr="daemon down"),
                FakeRunner(stdout="")):
            result = make_client(runner).available()
            self.assertFalse(result["available"])
            self.assertEqual(result["version"], "")
            self.assertTrue(result["error"])

    def test_available_checks_even_when_disabled(self) -> None:
        # ------------------
        # doctor 用に enabled 無効でも確認できる
        # ------------------
        runner = FakeRunner(stdout="27.3.1\n")
        result = make_client(runner, enabled=False).available()
        self.assertTrue(result["available"])
        self.assertEqual(len(runner.calls), 1)


if __name__ == "__main__":
    unittest.main()
