# 🎨 Web画面の先頭（テーマ初期化）
# 💡 serverportal.web が連結して配信する。単体では完結しない断片

from __future__ import annotations

INDEX_HEAD = r"""<!DOCTYPE html>
<html lang="ja">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>ServerPortal</title>
<script>
try{var t=localStorage.getItem("serverportal-theme");if(t==="dark"||t==="light")document.documentElement.dataset.theme=t;}catch(e){}
</script>
"""
