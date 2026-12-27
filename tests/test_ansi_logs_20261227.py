# 🧪 ログのANSIカラー表示の回帰テスト
from __future__ import annotations

import unittest

from serverportal.web import INDEX_HTML


class AnsiLogTest(unittest.TestCase):
    # 🧪 ANSI変換関数が定義されている
    def test_ansi_helpers_defined(self) -> None:
        self.assertIn("function ansiHtml(text)", INDEX_HTML)
        self.assertIn("function stripAnsi(text)", INDEX_HTML)
        # 💡 HTMLエスケープを通してから色付けする
        self.assertIn("esc(chunk)", INDEX_HTML)

    # 🧪 ログ表示3箇所すべてでANSI変換を使う
    def test_all_log_views_use_ansi_html(self) -> None:
        self.assertIn(
            'pre.innerHTML = ansiHtml(data.lines.join("\\n"))',
            INDEX_HTML)
        self.assertIn(
            'pre.innerHTML = ansiHtml((data.lines || []).join("\\n"))',
            INDEX_HTML)
        self.assertIn(
            'box.querySelector("pre").innerHTML = ansiHtml(text)',
            INDEX_HTML)

    # 🧪 コピーはANSIコードを除去した平文になる
    def test_copy_strips_ansi(self) -> None:
        self.assertIn("writeText(stripAnsi(text))", INDEX_HTML)

    # 🧪 サービスログも暗色のログ表示になる
    def test_service_logs_use_log_view(self) -> None:
        self.assertIn('<pre id="logs" class="log-view" hidden>',
                      INDEX_HTML)


if __name__ == "__main__":
    unittest.main()
