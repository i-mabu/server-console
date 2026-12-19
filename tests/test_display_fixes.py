# ------------------
# 表示不具合の回帰テスト
# ------------------
"""実機スクリーンショットで見つかった表示不具合の回帰テスト。"""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

from serverportal.metrics import (
    is_virtual_interface,
    parse_network_dev,
    parse_proc_stat,
    process_display_name,
    top_processes,
)
from serverportal.web import INDEX_HTML


def make_stat(pid: int, comm: str, rss_pages: int,
              vsize: int = 98765432101) -> str:
    # ------------------
    # field3以降を52フィールド分作る
    # ------------------
    fields = ["S"] + ["0"] * 51
    # ------------------
    # utime（field14）
    # ------------------
    fields[11] = "100"
    # ------------------
    # stime（field15）
    # ------------------
    fields[12] = "50"
    # ------------------
    # vsize（field23、バイト）
    # ------------------
    fields[20] = str(vsize)
    # ------------------
    # rss（field24、ページ）
    # ------------------
    fields[21] = str(rss_pages)
    return f"{pid} ({comm}) " + " ".join(fields)


class ProcStatTest(unittest.TestCase):
    # ------------------
    # 空白入りcommでRSSを誤読しない
    # ------------------
    def test_comm_with_spaces(self) -> None:
        rss, ticks = parse_proc_stat(
            make_stat(224352, "node /opt/bots/", 23456))
        self.assertEqual(rss, 23456)
        self.assertEqual(ticks, 150)

    def test_comm_with_parens_and_spaces(self) -> None:
        rss, _ticks = parse_proc_stat(
            make_stat(3373500, "PM2 v7.1.2: God", 33100))
        self.assertEqual(rss, 33100)

    def test_plain_comm(self) -> None:
        rss, _ticks = parse_proc_stat(make_stat(1, "systemd", 3000))
        self.assertEqual(rss, 3000)

    def test_negative_rss_clamped(self) -> None:
        rss, _ticks = parse_proc_stat(make_stat(2, "kthreadd", -5))
        self.assertEqual(rss, 0)

    # ------------------
    # 表示名は実行ファイル名だけ
    # ------------------
    def test_display_name(self) -> None:
        self.assertEqual(
            process_display_name("node /opt/bots/",
                                 "node /opt/bots/atlasbot/dist/index.js"),
            "node")
        self.assertEqual(
            process_display_name("PM2 v7.1.2: God",
                                 "PM2 v7.1.2: God Daemon (/root/.pm2)"),
            "PM2")
        self.assertEqual(
            process_display_name("postgres", "postgres: idle"),
            "postgres")
        self.assertEqual(
            process_display_name("", "/usr/bin/python3 -m app"),
            "python3")

    # ------------------
    # フィクスチャprocでソートと値を確認
    # ------------------
    def test_top_processes_fixture(self) -> None:
        page = os.sysconf("SC_PAGE_SIZE")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            specs = [
                (101, "node /opt/bots/", "node /opt/bots/x/index.js",
                 23456),
                (102, "python", "/usr/local/bin/python -m app", 92160),
                (103, "celery", "celery -A app worker", 40960),
            ]
            for pid, comm, cmdline, rss in specs:
                entry = root / str(pid)
                entry.mkdir()
                (entry / "stat").write_text(make_stat(pid, comm, rss))
                (entry / "comm").write_text(comm + "\n")
                (entry / "cmdline").write_bytes(
                    cmdline.replace(" ", "\x00").encode() + b"\x00")
            result = top_processes(proc_root=tmp)
        self.assertEqual([p["pid"] for p in result], [102, 103, 101])
        self.assertEqual(result[0]["rss_bytes"], 92160 * page)
        self.assertLess(result[0]["rss_bytes"], 2 * 1024 ** 3)
        self.assertEqual(result[2]["name"], "node")


class NetworkTest(unittest.TestCase):
    def test_virtual_detection(self) -> None:
        for name in ("veth1234", "br-798da1c", "docker0", "virbr0"):
            self.assertTrue(is_virtual_interface(name), name)
        for name in ("eth0", "tailscale0", "ens3", "wlan0", "lo"):
            self.assertFalse(is_virtual_interface(name), name)

    def test_parse_and_sort(self) -> None:
        header = "Inter-| Receive | Transmit\n face |bytes packets\n"
        rows = []
        for name, rx, tx in (("vethaaa", 10 ** 12, 10 ** 12),
                             ("eth0", 500, 300),
                             ("tailscale0", 900, 100),
                             ("br-abc", 10 ** 11, 10 ** 11)):
            rows.append(f"{name}: {rx} 0 0 0 0 0 0 0 {tx} "
                        "0 0 0 0 0 0 0")
        result = parse_network_dev(header + "\n".join(rows))
        # ------------------
        # 主要IFが仮想IFより先に来る
        # ------------------
        self.assertEqual([n["name"] for n in result[:2]],
                         ["tailscale0", "eth0"])
        self.assertTrue(all(n["virtual"] for n in result[2:]))


class WebDisplayTest(unittest.TestCase):
    def test_network_collapsed_and_command_title(self) -> None:
        self.assertIn("details", INDEX_HTML)
        self.assertIn("その他", INDEX_HTML)
        self.assertIn('class="cmd" title=', INDEX_HTML)
        self.assertIn("value small", INDEX_HTML)
        self.assertIn("align-items:start", INDEX_HTML)


if __name__ == "__main__":
    unittest.main()
