# 🧪 新UI実画面の崩れ修正（左ナビ位置・幅・バナー・テーブル）
import unittest

from serverportal.web import INDEX_HTML


class UiLayoutFixesTest(unittest.TestCase):
    # 🧭 左ナビとパネルはレイアウトラッパー内で上部から揃う
    def test_layout_wrapper(self):
        self.assertIn('<div class="layout">', INDEX_HTML)
        self.assertLess(INDEX_HTML.index('<div class="layout">'),
                        INDEX_HTML.index('<nav class="tabs"'))
        self.assertIn("grid-template-columns:224px minmax(0,1fr)",
                      INDEX_HTML)
        self.assertNotIn("grid-row:5/span 8", INDEX_HTML)
        self.assertIn("position:sticky;top:86px", INDEX_HTML)

    # 🖥️ コンテンツ幅は画面を活かす
    def test_content_width(self):
        self.assertIn("main{max-width:1680px}", INDEX_HTML)

    # 📌 バナー左端アイコンが切れない（太い左ボーダーを使わない）
    def test_banner_icon_not_clipped(self):
        self.assertIn("box-shadow:inset 6px 0 0 var(--ok)", INDEX_HTML)
        self.assertNotIn("border-left:6px solid", INDEX_HTML)

    # 🗄️ コンテナ・ファイル表は横スクロールなしで収まる
    def test_tables_fit(self):
        self.assertIn("#docker-containers table", INDEX_HTML)
        self.assertIn("min-width:0;table-layout:auto", INDEX_HTML)
        self.assertIn("#file-list{max-height:none", INDEX_HTML)

    # 🖱️ 内側スクロールをやめページ全体スクロールに統一
    def test_no_inner_scroll(self):
        self.assertIn(".scroll{max-height:none;overflow-x:auto;"
                      "overflow-y:visible", INDEX_HTML)
        self.assertIn("overscroll-behavior:contain", INDEX_HTML)

    # 📱 スマホ幅の下部ナビは維持
    def test_mobile_bottom_nav_kept(self):
        self.assertIn("@media (max-width:760px)", INDEX_HTML)
        self.assertIn("nav.tabs{position:fixed", INDEX_HTML)
        self.assertIn(".layout{display:block}", INDEX_HTML)


if __name__ == "__main__":
    unittest.main()
