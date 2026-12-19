# ------------------
# ターミナルテスト
# ------------------
"""pty セッションの生成・入出力・上限・自動終了を検証する。"""

from __future__ import annotations

import base64
import os
import re
import shutil
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from serverportal.terminal import TerminalError, TerminalManager

SH = "/bin/sh"


def make_cfg(**overrides):
    cfg = {
        "enabled": True,
        "shell": SH,
        "shell_args": [],
        "cwd": "",
        "max_sessions": 2,
        "idle_timeout_seconds": 60.0,
        "max_lifetime_seconds": 60.0,
        "scrollback_bytes": 64 * 1024,
    }
    cfg.update(overrides)
    return cfg


@unittest.skipUnless(os.access(SH, os.X_OK), "/bin/sh がありません")
class TerminalTest(unittest.TestCase):
    def make_manager(self, **overrides):
        manager = TerminalManager(make_cfg(**overrides))
        self.addCleanup(manager.shutdown)
        return manager

    def wait_output(self, manager, owner, session_id, needle,
                    timeout=10.0):
        since = 0
        text = ""
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            result = manager.output(owner, session_id, since)
            since = result["next"]
            text += base64.b64decode(
                result["data_b64"]).decode("utf-8", "replace")
            if needle in text:
                return text
            time.sleep(0.02)
        self.fail(f"出力に {needle!r} が現れませんでした: {text!r}")

    def wait_dead(self, manager, owner, session_id, timeout=10.0):
        deadline = time.monotonic() + timeout
        result = None
        while time.monotonic() < deadline:
            result = manager.output(owner, session_id, 0)
            if not result["alive"]:
                return result
            time.sleep(0.02)
        self.fail(f"セッションが終了しませんでした: {result!r}")

    # ------------------
    # 基本の入出力と終了
    # ------------------
    def test_echo_and_close(self):
        manager = self.make_manager()
        session = manager.create("alice", 80, 24)
        self.assertEqual(session["cols"], 80)
        self.assertEqual(session["rows"], 24)
        self.assertGreater(session["created_at"], 0)
        self.assertEqual(manager.active_count("alice"), 1)
        manager.write("alice", session["id"],
                      b"echo hello-$((6*7))\n")
        self.wait_output(manager, "alice", session["id"], "hello-42")
        self.assertTrue(manager.close("alice", session["id"]))
        self.assertFalse(manager.close("alice", session["id"]))
        self.assertEqual(manager.active_count(), 0)

    def test_cols_rows_clamped(self):
        manager = self.make_manager()
        session = manager.create("alice", 1, 99999)
        self.assertEqual(session["cols"], 10)
        self.assertEqual(session["rows"], 200)
        self.assertTrue(manager.close("alice", session["id"]))

    # ------------------
    # 所有者分離と上限
    # ------------------
    def test_other_owner_is_not_found(self):
        manager = self.make_manager()
        session = manager.create("alice", 80, 24)
        for call in (
                lambda: manager.output("bob", session["id"], 0),
                lambda: manager.write("bob", session["id"], b"x\n"),
                lambda: manager.resize("bob", session["id"], 80, 24)):
            with self.assertRaises(TerminalError) as ctx:
                call()
            self.assertEqual(ctx.exception.status, 404)
        self.assertFalse(manager.close("bob", session["id"]))
        self.assertEqual(manager.active_count("alice"), 1)
        with self.assertRaises(TerminalError) as ctx:
            manager.output("alice", "no-such-session", 0)
        self.assertEqual(ctx.exception.status, 404)
        self.assertTrue(manager.close("alice", session["id"]))

    def test_max_sessions_per_owner(self):
        manager = self.make_manager(max_sessions=1)
        first = manager.create("alice", 80, 24)
        with self.assertRaises(TerminalError) as ctx:
            manager.create("alice", 80, 24)
        self.assertEqual(ctx.exception.status, 429)
        other = manager.create("bob", 80, 24)
        self.assertTrue(manager.close("alice", first["id"]))
        again = manager.create("alice", 80, 24)
        self.assertTrue(manager.close("alice", again["id"]))
        self.assertTrue(manager.close("bob", other["id"]))

    def test_disabled_rejected(self):
        manager = self.make_manager(enabled=False)
        with self.assertRaises(TerminalError) as ctx:
            manager.create("alice", 80, 24)
        self.assertEqual(ctx.exception.status, 403)

    # ------------------
    # リサイズと割り込み
    # ------------------
    def test_resize_reflected_in_stty(self):
        manager = self.make_manager()
        session = manager.create("alice", 80, 24)
        manager.resize("alice", session["id"], 120, 40)
        manager.write("alice", session["id"], b"stty size\n")
        self.wait_output(manager, "alice", session["id"], "40 120")
        self.assertTrue(manager.close("alice", session["id"]))

    @unittest.skipUnless(shutil.which("sleep"), "sleep がありません")
    def test_ctrl_c_interrupts_foreground(self):
        manager = self.make_manager()
        session = manager.create("alice", 80, 24)
        manager.write("alice", session["id"], b"sleep 30\n")
        self.wait_output(manager, "alice", session["id"], "sleep 30")
        time.sleep(0.3)
        manager.write("alice", session["id"], b"\x03")
        manager.write("alice", session["id"], b"echo ctrlc-ok\n")
        self.wait_output(manager, "alice", session["id"], "ctrlc-ok")
        self.assertTrue(manager.close("alice", session["id"]))

    @unittest.skipUnless(shutil.which("sleep"), "sleep がありません")
    def test_close_kills_background_job(self):
        manager = self.make_manager()
        session = manager.create("alice", 80, 24)
        manager.write("alice", session["id"],
                      b"sleep 30 & echo BG-PID-$!\n")
        since = 0
        text = ""
        bg_pid = None
        deadline = time.monotonic() + 10.0
        while time.monotonic() < deadline and bg_pid is None:
            result = manager.output("alice", session["id"], since)
            since = result["next"]
            text += base64.b64decode(
                result["data_b64"]).decode("utf-8", "replace")
            match = re.search(r"BG-PID-(\d+)", text)
            if match:
                bg_pid = int(match.group(1))
            time.sleep(0.02)
        self.assertIsNotNone(bg_pid)
        self.assertTrue(manager.close("alice", session["id"]))
        deadline = time.monotonic() + 5.0
        while time.monotonic() < deadline:
            try:
                with open(f"/proc/{bg_pid}/stat",
                          encoding="ascii") as fh:
                    state = fh.read().rsplit(")", 1)[1].split()[0]
            except OSError:
                break
            if state == "Z":
                break
            time.sleep(0.02)
        else:
            self.fail("バックグラウンドジョブが残っています")

    # ------------------
    # 終了後の操作
    # ------------------
    def test_write_after_exit_conflict(self):
        manager = self.make_manager()
        session = manager.create("alice", 80, 24)
        manager.write("alice", session["id"], b"exit\n")
        result = self.wait_dead(manager, "alice", session["id"])
        self.assertEqual(result["exit_code"], 0)
        with self.assertRaises(TerminalError) as ctx:
            manager.write("alice", session["id"], b"echo late\n")
        self.assertEqual(ctx.exception.status, 409)
        self.assertEqual(manager.active_count("alice"), 0)
        self.assertTrue(manager.close("alice", session["id"]))

    # ------------------
    # スクロールバック上限
    # ------------------
    def test_scrollback_truncated(self):
        manager = self.make_manager(scrollback_bytes=128)
        session = manager.create("alice", 80, 24)
        manager.write(
            "alice", session["id"],
            b"i=0; while [ $i -lt 50 ]; do "
            b"echo 0123456789abcdef; i=$((i+1)); done; "
            b"echo DONE-MARKER; exit\n")
        self.wait_dead(manager, "alice", session["id"])
        result = manager.output("alice", session["id"], 0)
        data = base64.b64decode(result["data_b64"])
        self.assertTrue(result["truncated"])
        self.assertLessEqual(len(data), 128)
        self.assertGreater(result["next"], 128)
        self.assertIn(b"DONE-MARKER", data)
        tail = manager.output("alice", session["id"], result["next"])
        self.assertEqual(tail["data_b64"], "")
        self.assertFalse(tail["truncated"])

    # ------------------
    # 自動終了
    # ------------------
    def test_idle_timeout_terminates(self):
        manager = self.make_manager(idle_timeout_seconds=0.3)
        session = manager.create("alice", 80, 24)
        result = self.wait_dead(manager, "alice", session["id"],
                                timeout=5.0)
        self.assertIsNotNone(result["exit_code"])
        self.assertEqual(manager.active_count("alice"), 0)
        with self.assertRaises(TerminalError) as ctx:
            manager.write("alice", session["id"], b"echo late\n")
        self.assertEqual(ctx.exception.status, 409)

    def test_max_lifetime_terminates_despite_input(self):
        manager = self.make_manager(idle_timeout_seconds=60.0,
                                    max_lifetime_seconds=0.5)
        session = manager.create("alice", 80, 24)
        deadline = time.monotonic() + 5.0
        alive = True
        while time.monotonic() < deadline:
            try:
                manager.write("alice", session["id"], b"\n")
            except TerminalError as exc:
                self.assertEqual(exc.status, 409)
                alive = False
                break
            if not manager.output(
                    "alice", session["id"], 0)["alive"]:
                alive = False
                break
            time.sleep(0.1)
        self.assertFalse(alive)
        self.assertEqual(manager.active_count("alice"), 0)

    # ------------------
    # 一括終了
    # ------------------
    def test_close_owner_and_shutdown(self):
        manager = self.make_manager(max_sessions=3)
        manager.create("alice", 80, 24)
        manager.create("alice", 80, 24)
        manager.create("bob", 80, 24)
        self.assertEqual(manager.close_owner("alice"), 2)
        self.assertEqual(manager.active_count(), 1)
        self.assertEqual(manager.active_count("bob"), 1)
        manager.shutdown()
        self.assertEqual(manager.active_count(), 0)
        with self.assertRaises(TerminalError) as ctx:
            manager.create("alice", 80, 24)
        self.assertEqual(ctx.exception.status, 503)


if __name__ == "__main__":
    unittest.main()
