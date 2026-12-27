# 🧪 ターミナル・ファイル・Docker改善テスト
"""セッション一覧、再帰検索、プレビュー、コピー、Docker状態を検証する。"""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from serverportal.docker import (
    DockerClient, DockerError, _docker_env, parse_containers)
from serverportal.files import FileError, FileManager
from serverportal.terminal import TerminalError, TerminalManager


def make_files(root: Path) -> FileManager:
    return FileManager({"enabled": True, "roots": [str(root)],
                        "allow_write": True, "max_edit_bytes": 64})


class TerminalImprovementsTest(unittest.TestCase):
    # 📌 一覧は自分の分だけ・残り時間つき
    def test_list_sessions_owner_only(self):
        manager = TerminalManager({
            "enabled": True, "shell": "/bin/sh", "shell_args": [],
            "max_sessions": 2, "idle_timeout_seconds": 600,
            "max_lifetime_seconds": 3600})
        self.addCleanup(manager.shutdown)
        mine = manager.create("alice", 80, 24)
        manager.create("bob", 80, 24)
        listed = manager.list_sessions("alice")
        self.assertEqual([s["id"] for s in listed], [mine["id"]])
        self.assertTrue(listed[0]["alive"])
        self.assertIsNotNone(listed[0]["idle_remaining_seconds"])
        self.assertIsNotNone(listed[0]["lifetime_remaining_seconds"])
        attached = manager.attach("alice", mine["id"])
        self.assertEqual(attached["id"], mine["id"])
        with self.assertRaises(TerminalError):
            manager.attach("bob", mine["id"])
        out = manager.output("alice", mine["id"], 0)
        self.assertIn("idle_remaining_seconds", out)


class FilesImprovementsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        (self.root / "sub" / "deep").mkdir(parents=True)
        (self.root / "sub" / "deep" / "app.log").write_text(
            "x" * 500 + "\nlast line\n")
        (self.root / "sub" / "note.txt").write_text("hello")
        (self.root / ".hidden-note.txt").write_text("secret")
        self.files = make_files(self.root)

    # 🔍 再帰検索は隠しファイルを既定で除く
    def test_search_recursive(self):
        result = self.files.search(0, "", "note")
        paths = [r["path"] for r in result["results"]]
        self.assertEqual(paths, ["sub/note.txt"])
        result = self.files.search(0, "", "note", show_hidden=True)
        self.assertEqual(len(result["results"]), 2)
        with self.assertRaises(FileError):
            self.files.search(0, "", "  ")

    # 📌 末尾表示は編集上限を超えても読める
    def test_read_tail(self):
        result = self.files.read_tail(0, "sub/deep/app.log", 1024)
        self.assertIn("last line", result["content"])
        self.assertGreater(result["size"], 64)

    # 🖼️ 画像プレビューはマジックバイトで確認する
    def test_preview_target(self):
        png = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
        (self.root / "img.png").write_bytes(png)
        _target, _name, _size, ctype = self.files.preview_target(
            0, "img.png")
        self.assertEqual(ctype, "image/png")
        (self.root / "fake.png").write_text("not an image")
        with self.assertRaises(FileError):
            self.files.preview_target(0, "fake.png")
        with self.assertRaises(FileError):
            self.files.preview_target(0, "sub/note.txt")

    # 📌 コピーは上書きせず、リンクは辿らない
    def test_copy(self):
        result = self.files.copy(0, "sub/note.txt", "sub/copy.txt")
        self.assertEqual(result["path"], "sub/copy.txt")
        self.assertEqual(
            (self.root / "sub" / "copy.txt").read_text(), "hello")
        with self.assertRaises(FileError):
            self.files.copy(0, "sub/note.txt", "sub/copy.txt")
        self.files.copy(0, "sub", "sub2")
        self.assertTrue((self.root / "sub2" / "note.txt").exists())
        with self.assertRaises(FileError):
            self.files.copy(0, "sub", "sub/inner")


class DockerImprovementsTest(unittest.TestCase):
    # 📌 一覧に稼働時間・ネットワーク・healthが入る
    def test_parse_containers_extra_fields(self):
        rows = parse_containers(
            '{"ID":"a","Names":"web","Image":"nginx","State":"running",'
            '"Status":"Up 2 hours (healthy)","Ports":"80/tcp",'
            '"RunningFor":"2 hours ago","Networks":"bridge",'
            '"Size":"1MB"}')
        self.assertEqual(rows[0]["health"], "healthy")
        self.assertEqual(rows[0]["running_for"], "2 hours ago")
        self.assertEqual(rows[0]["networks"], "bridge")

    # 📌 状態まとめとログ引数検証
    def test_status_and_logs_args(self):
        calls = []

        def runner(argv, timeout):
            calls.append(argv)
            if argv[1] == "version":
                return 0, "27.0.0\n", ""
            if argv[1] == "ps":
                return 0, (
                    '{"ID":"a","Names":"web","State":"running"}\n'
                    '{"ID":"b","Names":"db","State":"exited"}\n'), ""
            if argv[1] == "logs":
                return 0, "line\n", ""
            return 1, "", "unknown"

        client = DockerClient({"enabled": True, "allow_actions": True},
                              runner=runner)
        status = client.status()
        self.assertTrue(status["available"])
        self.assertEqual(status["containers"], 2)
        self.assertEqual(status["running"], 1)
        client.logs("web", 10, timestamps=True, since="10m")
        self.assertIn("--timestamps", calls[-1])
        self.assertIn("--since", calls[-1])
        with self.assertRaises(DockerError):
            client.logs("web", 10, since="10m; rm -rf /")

    # 🔐 接続先環境変数を除去し、コマンド記号を拒否する
    def test_env_sanitized_and_command_validated(self):
        os.environ["DOCKER_HOST"] = "tcp://example.invalid:2375"
        try:
            self.assertNotIn("DOCKER_HOST", _docker_env())
        finally:
            del os.environ["DOCKER_HOST"]
        with self.assertRaises(ValueError):
            DockerClient({"enabled": True, "command": "docker;id"})

    # 📌 デーモン停止時は理由つきで unavailable
    def test_status_unavailable(self):
        def runner(argv, timeout):
            return 1, "", "Cannot connect to the Docker daemon"

        client = DockerClient({"enabled": True}, runner=runner)
        status = client.status()
        self.assertFalse(status["available"])
        self.assertIn("Cannot connect", status["error"])


if __name__ == "__main__":
    unittest.main()
