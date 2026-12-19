# ------------------
# UI 設計テスト
# ------------------
"""デザイントークン・テーマ切替・状態表現が画面に含まれることを検証する。"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from serverportal.web import INDEX_HTML, LOGIN_HTML


class UiDesignTest(unittest.TestCase):
    # ------------------
    # デザイントークンとダークモード
    # ------------------
    def test_design_tokens_and_dark_mode(self):
        for token in ("--bg:", "--surface:", "--accent:", "--ok-soft:",
                      "--warn-soft:", "--ng-soft:", "--radius:",
                      "--shadow:"):
            self.assertIn(token, INDEX_HTML)
        self.assertIn("prefers-color-scheme:dark", INDEX_HTML)
        self.assertIn('[data-theme="dark"]', INDEX_HTML)
        self.assertIn('[data-theme="light"]', INDEX_HTML)

    # ------------------
    # テーマ手動切替と保持
    # ------------------
    def test_theme_toggle_persists(self):
        self.assertIn('id="theme-toggle"', INDEX_HTML)
        self.assertIn("serverportal-theme", INDEX_HTML)
        self.assertIn("localStorage.setItem", INDEX_HTML)
        self.assertIn('id="theme-toggle"', LOGIN_HTML)
        self.assertIn("serverportal-theme", LOGIN_HTML)

    # ------------------
    # ヘッダーとステータス表示
    # ------------------
    def test_header_status_pill(self):
        self.assertIn('id="status-pill"', INDEX_HTML)
        self.assertIn('id="hostname"', INDEX_HTML)
        self.assertIn("status-pill ok", INDEX_HTML)
        self.assertIn("障害あり", INDEX_HTML)

    # ------------------
    # メトリクスの閾値色
    # ------------------
    def test_metric_threshold_levels(self):
        self.assertIn("metricLevel", INDEX_HTML)
        self.assertIn("level-warn", INDEX_HTML)
        self.assertIn("level-ng", INDEX_HTML)
        self.assertIn('role="progressbar"', INDEX_HTML)

    # ------------------
    # テーブルと状態バッジ
    # ------------------
    def test_table_and_badge_styles(self):
        self.assertIn("thead th{position:sticky", INDEX_HTML)
        self.assertIn("tbody tr:hover", INDEX_HTML)
        self.assertIn('class="badge ', INDEX_HTML)
        self.assertIn("td.num", INDEX_HTML)

    # ------------------
    # 空状態・読み込み・エラー表示
    # ------------------
    def test_state_displays(self):
        self.assertIn('class="empty"', INDEX_HTML)
        self.assertIn('class="loading"', INDEX_HTML)
        self.assertIn("state-box warn", INDEX_HTML)
        self.assertIn("state-box ng", INDEX_HTML)

    # ------------------
    # アクセシビリティとレスポンシブ
    # ------------------
    def test_accessibility_and_responsive(self):
        self.assertIn(":focus-visible", INDEX_HTML)
        self.assertIn("prefers-reduced-motion", INDEX_HTML)
        self.assertIn("@media (max-width:560px)", INDEX_HTML)
        self.assertIn("@media (pointer:coarse)", INDEX_HTML)
        self.assertIn('role="tablist"', INDEX_HTML)

    # ------------------
    # 外部アセットなし
    # ------------------
    def test_no_external_assets(self):
        for html in (INDEX_HTML, LOGIN_HTML):
            self.assertNotIn("http://", html)
            self.assertNotIn("https://", html)
            self.assertNotIn("<link", html)
            self.assertNotIn("@import", html)


if __name__ == "__main__":
    unittest.main()
