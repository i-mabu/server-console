# 🎨 ログイン画面
# 💡 serverportal.web が連結して配信する。単体では完結しない断片

from __future__ import annotations

LOGIN_HTML = r"""<!DOCTYPE html>
<html lang="ja">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>ServerPortal ログイン</title>
<script>
try{var t=localStorage.getItem("serverportal-theme");
if(t==="dark"||t==="light")
document.documentElement.dataset.theme=t;}catch(e){}
</script>
<style>
:root{--bg:#edf0f4;--surface:#ffffff;--surface-2:#f4f7fa;
--text:#15212e;--muted:#4e6379;--line:#d8e1ea;--accent:#1668b4;
--accent-strong:#0e5494;--accent-soft:#e1edf8;--ng:#b42318;
--ng-soft:#fae6e3;--radius:14px;
--shadow:0 1px 2px rgba(18,38,58,.05),0 12px 36px rgba(18,38,58,.10);
color-scheme:light}
@media (prefers-color-scheme:dark){
:root:not([data-theme="light"]){--bg:#0c1218;--surface:#151e28;
--surface-2:#1a2531;--text:#e7eef5;--muted:#a5b8ca;--line:#2a3a49;
--accent:#5ea9e6;--accent-strong:#8ac2f0;--accent-soft:#17334d;
--ng:#ff8f7d;--ng-soft:#3c1a15;
--shadow:0 1px 2px rgba(0,0,0,.35),0 12px 36px rgba(0,0,0,.4);
color-scheme:dark}}
:root[data-theme="dark"]{--bg:#0c1218;--surface:#151e28;
--surface-2:#1a2531;--text:#e7eef5;--muted:#a5b8ca;--line:#2a3a49;
--accent:#5ea9e6;--accent-strong:#8ac2f0;--accent-soft:#17334d;
--ng:#ff8f7d;--ng-soft:#3c1a15;
--shadow:0 1px 2px rgba(0,0,0,.35),0 12px 36px rgba(0,0,0,.4);
color-scheme:dark}
*{box-sizing:border-box}
body{margin:0;font-family:system-ui,-apple-system,"Segoe UI",
"Hiragino Kaku Gothic ProN","Hiragino Sans","Noto Sans JP",Meiryo,
sans-serif;background:var(--bg);color:var(--text);line-height:1.55;
display:grid;place-items:center;min-height:100vh;padding:1rem}
.card{width:min(380px,100%);background:var(--surface);
border:1px solid var(--line);border-radius:var(--radius);
padding:1.8rem 1.7rem;box-shadow:var(--shadow)}
.brand{display:flex;align-items:center;gap:.7rem;margin-bottom:.4rem}
.brand-mark{flex:none;width:40px;height:40px;border-radius:11px;
display:grid;place-items:center;color:#fff;
background:linear-gradient(140deg,var(--accent),var(--accent-strong))}
.brand-mark svg{width:22px;height:22px}
h1{font-size:1.25rem;margin:0;line-height:1.3}
.sub{color:var(--muted);font-size:.88rem;margin:.5rem 0 1.1rem}
label{display:block;margin:0 0 .35rem;font-size:.88rem;font-weight:600;
color:var(--muted)}
input{width:100%;padding:.65rem .75rem;border-radius:9px;
border:1px solid var(--line);background:var(--surface-2);
color:var(--text);font-size:1rem;min-height:48px;font-family:inherit}
input:focus{outline:none;border-color:var(--accent);
box-shadow:0 0 0 3px var(--accent-soft)}
button{width:100%;margin-top:1.1rem;padding:.7rem;border:0;
border-radius:9px;background:var(--accent);color:#fff;font-size:1rem;
font-weight:700;cursor:pointer;min-height:48px;font-family:inherit}
button:hover{background:var(--accent-strong)}
button.ghost{background:transparent;color:var(--muted);
border:1px solid var(--line);font-weight:600;min-height:42px;
font-size:.88rem}
button.ghost:hover{background:var(--surface-2);color:var(--text)}
:focus-visible{outline:3px solid var(--accent);outline-offset:2px}
.error{background:var(--ng-soft);color:var(--ng);border-radius:9px;
padding:.7rem .85rem;font-size:.9rem;font-weight:600;margin:0 0 1rem}
</style>
</head>
<body>
<main class="card">
<div class="brand">
<span class="brand-mark" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 12h4l2.5-6 4 12L16 12h5"/></svg></span>
<h1>ServerPortal</h1>
</div>
<p class="sub">サーバー管理ポータルへログインします。</p>
__ERROR__
<form method="post" action="/login">
<label for="password">パスワード</label>
<input id="password" name="password" type="password" autocomplete="current-password" required autofocus>
<button type="submit">ログイン</button>
</form>
<button type="button" class="ghost" id="theme-toggle">テーマ: 自動</button>
</main>
<script>
(function () {
  var labels = {auto: "テーマ: 自動", light: "テーマ: ライト",
    dark: "テーマ: ダーク"};
  function current() {
    try {
      return localStorage.getItem("serverportal-theme") || "auto";
    } catch (e) { return "auto"; }
  }
  function apply(theme) {
    if (theme === "dark" || theme === "light") {
      document.documentElement.dataset.theme = theme;
    } else {
      delete document.documentElement.dataset.theme;
    }
    try {
      if (theme === "auto") {
        localStorage.removeItem("serverportal-theme");
      } else {
        localStorage.setItem("serverportal-theme", theme);
      }
    } catch (e) {}
    document.getElementById("theme-toggle").textContent =
      labels[theme] || labels.auto;
  }
  document.getElementById("theme-toggle")
    .addEventListener("click", function () {
      var order = ["auto", "dark", "light"];
      apply(order[(order.indexOf(current()) + 1) % 3]);
    });
  apply(current());
})();
</script>
</body>
</html>
"""
