# 🎨 UI一新（2026-12-27）の回帰テスト
import unittest

from serverportal.web import INDEX_HTML, LOGIN_HTML


class UiRenewalTest(unittest.TestCase):
    # 💡 新しい配色トークンとグラデーション背景が入っている
    def test_new_palette(self):
        self.assertIn("UI一新（2026-12-27）", INDEX_HTML)
        self.assertIn("--accent:#4f46e5", INDEX_HTML)
        self.assertIn("--accent-2:#0d9488", INDEX_HTML)
        self.assertIn("radial-gradient", INDEX_HTML)

    # 💡 デスクトップは左ナビ、スマホは下部ナビになる
    def test_navigation_layout(self):
        self.assertIn("@media (min-width:1024px)", INDEX_HTML)
        self.assertIn("grid-template-columns:224px", INDEX_HTML)
        self.assertIn("nav.tabs{position:fixed", INDEX_HTML)

    # 💡 ダーク・ライト両対応を維持する
    def test_dark_light(self):
        self.assertIn('[data-theme="dark"]', INDEX_HTML)
        self.assertIn("prefers-color-scheme:dark", INDEX_HTML)
        self.assertIn("UI一新（2026-12-27）", LOGIN_HTML)

    # 💡 既存機能のDOMを落としていない
    def test_features_kept(self):
        for marker in ('id="panel-dashboard"', 'id="panel-bots"',
                       'id="panel-terminal"', 'id="panel-files"',
                       'id="panel-docker"', 'id="banner"',
                       'class="card power dash-power"'):
            self.assertIn(marker, INDEX_HTML)


if __name__ == "__main__":
    unittest.main()
