# 🎨 Web 画面（埋め込み HTML/CSS/JS）
"""外部アセットなしの単一ページ画面。CDN・外部フォント・外部画像を
一切読み込まないため、オフライン環境でも表示できる。

💡 巨大化した画面文字列は関心ごとに web_* モジュールへ分割し、
ここで元の順序どおり連結する（配信内容は従来と同一）。
"""

from __future__ import annotations

from .web_head import INDEX_HEAD
from .web_login import LOGIN_HTML
from .web_markup import INDEX_MARKUP
from .web_script_core import INDEX_SCRIPT_CORE
from .web_script_files import INDEX_SCRIPT_FILES
from .web_script_power import INDEX_SCRIPT_POWER
from .web_script_terminal import INDEX_SCRIPT_TERMINAL
from .web_style import INDEX_STYLE

INDEX_HTML = (
    INDEX_HEAD
    + INDEX_STYLE
    + INDEX_MARKUP
    + INDEX_SCRIPT_CORE
    + INDEX_SCRIPT_POWER
    + INDEX_SCRIPT_TERMINAL
    + INDEX_SCRIPT_FILES
)

__all__ = ["INDEX_HTML", "LOGIN_HTML"]
