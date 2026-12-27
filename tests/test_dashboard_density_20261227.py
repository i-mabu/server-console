# 🧪 ダッシュボード密度・ボタン境界の回帰テスト
from __future__ import annotations

import unittest

from serverportal.web import INDEX_HTML


class DashboardDensityTest(unittest.TestCase):
    # 🧪 サービスは表ではなく密度の高いグリッドで表示する
    def test_service_grid(self) -> None:
        for marker in (
            "service-grid", "service-item", "service-actions",
            "service-summary", "dash-services", "異常 ",
            "意図的停止 ", "件を表示",
        ):
            self.assertIn(marker, INDEX_HTML)
        self.assertIn(
            "grid-template-columns:repeat(3,minmax(0,1fr))",
            INDEX_HTML)
        self.assertIn("@media (max-width:760px)", INDEX_HTML)

    # 🧪 長い一覧は初期表示を絞り、残りは折りたたみで開ける
    def test_long_lists_are_compact(self) -> None:
        for marker in (
            "events.slice(0, 5)", "entries.slice(0, 10)",
            "list.slice(0, 8)", "sorted.slice(0, 12)",
            "compact-details", "残り ",
            "ok のチェック", "dash-audit", "list-summary",
        ):
            self.assertIn(marker, INDEX_HTML)

    # 🧪 ボタン境界と状態バッジを視覚的に区別する
    def test_button_boundaries(self) -> None:
        for marker in (
            "--button-line", "--button-shadow",
            "border:1.5px solid var(--button-line)",
            "button:active:not(:disabled)",
            "header button.sub", "rgba(255,255,255,.48)",
            ".badge,.runtime-badge,.status-pill",
            "box-shadow:none",
        ):
            self.assertIn(marker, INDEX_HTML)

    # 🧪 安全側の表示と操作経路を維持する
    def test_safety_presentation_kept(self) -> None:
        for marker in (
            'class="card power dash-power"',
            'id="banner"', "data-log", "data-action",
            "apiJsonWithReauth", "意図的停止",
        ):
            self.assertIn(marker, INDEX_HTML)


if __name__ == "__main__":
    unittest.main()
