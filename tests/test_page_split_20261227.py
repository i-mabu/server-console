# 🧪 ページ切り分けの回帰テスト
from __future__ import annotations

import re
import unittest

from serverportal.web import INDEX_HTML

TABS = (
    "dashboard", "services", "bots", "docker", "guard",
    "processes", "ports", "audit", "terminal", "files", "power",
)


def panel_html(name: str) -> str:
    # 💡 パネル開始から次のパネル開始までを切り取る
    start = INDEX_HTML.index(f'id="panel-{name}"')
    nxt = INDEX_HTML.find('id="panel-', start + 1)
    return INDEX_HTML[start:nxt if nxt >= 0 else len(INDEX_HTML)]


class PageSplitTest(unittest.TestCase):
    # 🧪 全タブにナビボタンとパネルが対である
    def test_tabs_and_panels(self) -> None:
        for tab in TABS:
            self.assertIn(f'data-tab="{tab}"', INDEX_HTML)
            self.assertIn(f'id="panel-{tab}"', INDEX_HTML)
        # 💡 ナビはグループ見出しで整理されている
        for group in ("概要", "運用", "監視", "操作"):
            self.assertIn(
                f'<div class="nav-group">{group}</div>', INDEX_HTML)

    # 🧪 ダッシュボードは概要・指標・履歴だけである
    def test_dashboard_is_overview_only(self) -> None:
        dash = panel_html("dashboard")
        for marker in ("dash-overview", 'id="metrics"',
                       "dash-history"):
            self.assertIn(marker, dash)
        for marker in ("dash-services", "dash-guard", "dash-peers",
                       "dash-processes", "dash-ports", "dash-audit",
                       "dash-power"):
            self.assertNotIn(marker, dash)

    # 🧪 各セクションが専用ページへ移っている
    def test_sections_on_own_pages(self) -> None:
        self.assertIn("dash-services", panel_html("services"))
        self.assertIn('id="logs"', panel_html("services"))
        self.assertIn("dash-guard", panel_html("guard"))
        self.assertIn("dash-peers", panel_html("guard"))
        self.assertIn("dash-processes", panel_html("processes"))
        self.assertIn("dash-ports", panel_html("ports"))
        self.assertIn("dash-audit", panel_html("audit"))
        self.assertIn("dash-power", panel_html("power"))

    # 🧪 Bot一覧と詳細は別パネルである
    def test_bot_list_and_detail_split(self) -> None:
        self.assertIn('id="bots-list-wrap"', panel_html("bots"))
        self.assertNotIn('id="bot-detail"', panel_html("bots"))
        self.assertIn('id="bot-detail"', panel_html("bot-detail"))
        self.assertIn(
            'getElementById("panel-bot-detail").hidden = false',
            INDEX_HTML)
        self.assertIn(
            'getElementById("panel-bot-detail").hidden = true',
            INDEX_HTML)

    # 🧪 ショートカットとハッシュが全ページに追随している
    def test_shortcuts_and_hash(self) -> None:
        self.assertIn('"1234567890-"', INDEX_HTML)
        for tab in TABS:
            self.assertIn(f'"{tab}"', INDEX_HTML)
        self.assertIn("画面切替", INDEX_HTML)

    # 🧪 モバイルナビは横スクロールで全項目に届く
    def test_mobile_nav_scroll(self) -> None:
        self.assertIn("nav.tabs{overflow-x:auto", INDEX_HTML)
        self.assertRegex(
            INDEX_HTML, re.escape(".nav-group{display:none}"))


if __name__ == "__main__":
    unittest.main()
