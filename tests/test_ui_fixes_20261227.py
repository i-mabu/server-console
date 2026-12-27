# 🧪 実画面確認で見つかったUI不具合の回帰テスト
"""警告バナー・ファイル・コンテナ・Botログ・ターミナルの表示修正を検証する。"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from serverportal.web import INDEX_HTML


class UiFixes20261227Test(unittest.TestCase):
    # 📌 警告バナーは折り返し、閉じるボタンが常に見える
    def test_banner_wraps_and_close_visible(self):
        self.assertIn(".banner.compact{padding:.35rem .7rem;"
                      "font-size:.82rem}", INDEX_HTML)
        self.assertIn(".banner>span{flex:1 1 auto;min-width:0;"
                      "overflow-wrap:anywhere}", INDEX_HTML)
        self.assertIn(".banner .banner-close{margin-left:auto;flex:none}",
                      INDEX_HTML)

    # 📁 一括削除は危険色、現在地に実パスを表示
    def test_files_bulk_delete_danger_and_real_path(self):
        self.assertIn('class="sub danger" id="file-bulk-delete"',
                      INDEX_HTML)
        self.assertIn("現在地: <code>", INDEX_HTML)
        self.assertIn("esc(fullPath)", INDEX_HTML)

    # 🐳 コンテナ無効時は操作部を無効化し、空表示と手順の左寄せ
    def test_docker_disabled_controls_and_empty(self):
        self.assertIn("if (!features.docker.enabled)", INDEX_HTML)
        for control in ("docker-reload", "docker-filter",
                        "docker-running-only", "docker-log-tail",
                        "docker-log-ts"):
            self.assertIn(f'"{control}"', INDEX_HTML)
        self.assertIn("document.getElementById(id).disabled = true",
                      INDEX_HTML)
        self.assertGreaterEqual(
            INDEX_HTML.count('<p class="empty">なし</p>'), 3)
        self.assertIn(".docker-disabled{text-align:left}", INDEX_HTML)
        self.assertIn(".docker-disabled ol{", INDEX_HTML)

    # 🤖 Botログは最新へボタンと表示時の末尾スクロール
    def test_bot_log_latest_button_and_autoscroll(self):
        self.assertIn('id="bot-log-latest"', INDEX_HTML)
        self.assertIn("最新へ", INDEX_HTML)
        self.assertIn("requestAnimationFrame(function () {", INDEX_HTML)
        self.assertIn("pre.scrollTop = pre.scrollHeight", INDEX_HTML)

    # 📌 ターミナル未接続時は折り返して横スクロールバーを出さない
    def test_terminal_idle_wraps(self):
        self.assertIn(".term.idle{white-space:pre-wrap;"
                      "overflow-wrap:anywhere;overflow-x:hidden}",
                      INDEX_HTML)
        self.assertIn('class="term idle" id="term-screen"', INDEX_HTML)
        self.assertIn('el.classList.remove("idle")', INDEX_HTML)


if __name__ == "__main__":
    unittest.main()
