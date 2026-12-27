# 🎨 Web 画面（埋め込み HTML/CSS/JS）
"""外部アセットなしの単一ページ画面。CDN・外部フォント・外部画像を
一切読み込まないため、オフライン環境でも表示できる。"""

from __future__ import annotations

INDEX_HTML = """<!DOCTYPE html>
<html lang="ja">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>ServerPortal</title>
<script>
try{var t=localStorage.getItem("serverportal-theme");if(t==="dark"||t==="light")document.documentElement.dataset.theme=t;}catch(e){}
</script>
<style>
/*
 * 🔐 デザイントークン
 */
:root{
--bg:#edf0f4;--surface:#ffffff;--surface-2:#f4f7fa;--surface-3:#e9eff5;
--text:#15212e;--muted:#4e6379;--faint:#7d92a8;--line:#d8e1ea;
--accent:#1668b4;--accent-strong:#0e5494;--accent-soft:#e1edf8;
--ok:#12753f;--ok-soft:#e0f1e6;--warn:#96600a;--warn-soft:#f9eed3;
--ng:#b42318;--ng-soft:#fae6e3;--info-soft:#e1edf8;
--chart-cpu:#1668b4;--chart-memory:#1a8a4c;--chart-disk:#cf7d12;
--radius:14px;--radius-s:9px;
--shadow:0 1px 2px rgba(18,38,58,.05),0 6px 20px rgba(18,38,58,.05);
--shadow-pop:0 10px 32px rgba(18,38,58,.14);
--font:system-ui,-apple-system,"Segoe UI","Hiragino Kaku Gothic ProN",
"Hiragino Sans","Noto Sans JP",Meiryo,sans-serif;
--mono:ui-monospace,SFMono-Regular,Menlo,Consolas,"Noto Sans Mono",monospace;
color-scheme:light}
@media (prefers-color-scheme:dark){
:root:not([data-theme="light"]){
--bg:#0c1218;--surface:#151e28;--surface-2:#1a2531;--surface-3:#22303f;
--text:#e7eef5;--muted:#a5b8ca;--faint:#7e95ab;--line:#2a3a49;
--accent:#5ea9e6;--accent-strong:#8ac2f0;--accent-soft:#17334d;
--ok:#4cc38a;--ok-soft:#12301f;--warn:#e5b84e;--warn-soft:#372b0f;
--ng:#ff8f7d;--ng-soft:#3c1a15;--info-soft:#17334d;
--chart-cpu:#5ea9e6;--chart-memory:#4cc38a;--chart-disk:#e5a13c;
--shadow:0 1px 2px rgba(0,0,0,.35),0 6px 20px rgba(0,0,0,.28);
--shadow-pop:0 10px 32px rgba(0,0,0,.45);color-scheme:dark}}
:root[data-theme="dark"]{
--bg:#0c1218;--surface:#151e28;--surface-2:#1a2531;--surface-3:#22303f;
--text:#e7eef5;--muted:#a5b8ca;--faint:#7e95ab;--line:#2a3a49;
--accent:#5ea9e6;--accent-strong:#8ac2f0;--accent-soft:#17334d;
--ok:#4cc38a;--ok-soft:#12301f;--warn:#e5b84e;--warn-soft:#372b0f;
--ng:#ff8f7d;--ng-soft:#3c1a15;--info-soft:#17334d;
--chart-cpu:#5ea9e6;--chart-memory:#4cc38a;--chart-disk:#e5a13c;
--shadow:0 1px 2px rgba(0,0,0,.35),0 6px 20px rgba(0,0,0,.28);
--shadow-pop:0 10px 32px rgba(0,0,0,.45);color-scheme:dark}
/*
 * 📌 基本
 */
*{box-sizing:border-box}
html{scroll-behavior:smooth}
body{margin:0;font-family:var(--font);background:var(--bg);
color:var(--text);line-height:1.55;font-size:15px;
-webkit-font-smoothing:antialiased}
::selection{background:var(--accent-soft)}
:focus-visible{outline:3px solid var(--accent);outline-offset:2px;
border-radius:4px}
@media (prefers-reduced-motion:reduce){
*{transition:none!important;animation:none!important}
html{scroll-behavior:auto}}
/*
 * 📌 ヘッダー
 */
header{position:sticky;top:0;z-index:30;display:flex;flex-wrap:wrap;
gap:.6rem 1rem;align-items:center;justify-content:space-between;
padding:.65rem 1.1rem;background:var(--surface);
background:color-mix(in srgb,var(--surface) 88%,transparent);
backdrop-filter:blur(10px);border-bottom:1px solid var(--line)}
.brand{display:flex;align-items:center;gap:.7rem;min-width:0}
.brand-mark{flex:none;width:36px;height:36px;border-radius:10px;
display:grid;place-items:center;color:#fff;
background:linear-gradient(140deg,var(--accent),var(--accent-strong));
box-shadow:var(--shadow)}
.brand-mark svg{width:20px;height:20px}
h1{font-size:1.08rem;margin:0;line-height:1.25;letter-spacing:.01em;
overflow-wrap:anywhere}
.host-sub{color:var(--muted);font-size:.8rem;line-height:1.3;
font-variant-numeric:tabular-nums;overflow-wrap:anywhere}
.header-actions{display:flex;flex-wrap:wrap;gap:.45rem;align-items:center}
.status-pill{display:inline-flex;align-items:center;gap:.42rem;
padding:.32rem .7rem;border-radius:999px;font-size:.82rem;font-weight:600;
background:var(--surface-2);border:1px solid var(--line);color:var(--muted)}
.status-pill::before{content:"";width:.55rem;height:.55rem;flex:none;
border-radius:50%;background:var(--faint)}
.status-pill.ok{background:var(--ok-soft);color:var(--ok);
border-color:transparent}
.status-pill.ok::before{background:var(--ok)}
.status-pill.warn{background:var(--warn-soft);color:var(--warn);
border-color:transparent}
.status-pill.warn::before{background:var(--warn)}
.status-pill.ng{background:var(--ng-soft);color:var(--ng);
border-color:transparent}
.status-pill.ng::before{background:var(--ng)}
.updated{color:var(--faint);font-size:.8rem;
font-variant-numeric:tabular-nums}
/*
 * 📌 ボタン
 */
button{white-space:nowrap;background:var(--accent);color:#fff;border:1px solid
transparent;border-radius:var(--radius-s);padding:.42rem .85rem;
cursor:pointer;font-size:.86rem;font-family:inherit;font-weight:600;
min-height:40px;transition:background .15s,border-color .15s,color .15s}
button:hover{background:var(--accent-strong)}
button.sub{background:var(--surface);color:var(--accent);
border-color:var(--line)}
button.sub:hover{background:var(--accent-soft);border-color:var(--accent)}
button.danger{background:var(--surface);color:var(--ng);
border-color:var(--line)}
button.danger:hover{background:var(--ng-soft);border-color:var(--ng)}
button:disabled{opacity:.45;cursor:not-allowed}
button:disabled:hover{background:var(--accent)}
button.sub:disabled:hover{background:var(--surface)}
@media (pointer:coarse){button{min-height:44px}}
/*
 * 🎨 レイアウト
 */
main{max-width:1240px;margin:0 auto;padding:1.1rem;display:grid;
gap:1rem}
.panel{display:grid;gap:1rem;min-width:0}
.panel[hidden]{display:none}
.panel>*{min-width:0}
.card{background:var(--surface);border:1px solid var(--line);
border-radius:var(--radius);padding:1.05rem 1.1rem;min-width:0;
box-shadow:var(--shadow)}
.section-head{display:flex;flex-wrap:wrap;gap:.3rem .8rem;
align-items:baseline;justify-content:space-between;margin-bottom:.75rem}
h2{font-size:.99rem;margin:0;letter-spacing:.02em}
h3{font-size:.92rem;margin:1.1rem 0 .5rem}
.section-note{color:var(--faint);font-size:.8rem}
.muted{color:var(--muted);font-size:.86rem}
.ok{color:var(--ok)}.ng{color:var(--ng)}.warn{color:var(--warn)}
code{font-family:var(--mono);font-size:.85em;background:var(--surface-3);
padding:.08rem .38rem;border-radius:6px;overflow-wrap:anywhere}
/*
 * 📌 バナー
 */
.banner{display:flex;gap:.7rem;align-items:flex-start;
border-radius:var(--radius);padding:.85rem 1rem;border:1px solid var(--line);
background:var(--surface);box-shadow:var(--shadow);font-size:.93rem}
.banner::before{flex:none;width:1.45rem;height:1.45rem;border-radius:50%;
display:grid;place-items:center;font-size:.85rem;font-weight:800;
background:var(--surface-3);color:var(--muted);content:"i"}
.banner.compact{padding:.35rem .7rem;font-size:.82rem}
.banner>span{flex:1 1 auto;min-width:0;overflow-wrap:anywhere}
.banner .banner-close{margin-left:auto;flex:none}
button.danger{color:var(--ng);border-color:var(--ng)}
.banner.ok{background:var(--ok-soft);border-color:transparent;
color:var(--ok);font-weight:600}
.banner.ok::before{content:"✓";background:var(--ok);color:#fff}
.banner.warn{background:var(--warn-soft);border-color:transparent;
color:var(--warn);font-weight:700}
.banner.warn::before{content:"!";background:var(--warn);color:#fff}
.banner.ng{background:var(--ng-soft);border-color:transparent;
color:var(--ng);font-weight:700}
.banner.ng::before{content:"!";background:var(--ng);color:#fff}
/*
 * 📌 タブ
 */
nav.tabs{display:flex;gap:.3rem;padding:.32rem;background:var(--surface);
border:1px solid var(--line);border-radius:12px;box-shadow:var(--shadow)}
nav.tabs button{flex:1;display:inline-flex;align-items:center;
justify-content:center;gap:.45rem;background:transparent;
color:var(--muted);border:0;border-radius:9px;min-height:42px}
nav.tabs button svg{width:17px;height:17px;flex:none}
nav.tabs button:hover{background:var(--surface-2);color:var(--text)}
nav.tabs button[aria-selected="true"]{background:var(--accent);
color:#fff;box-shadow:var(--shadow)}
/*
 * 📌 メトリクス
 */
.grid{display:grid;grid-template-columns:repeat(3,1fr);gap:.9rem;
align-items:start}
.metric{padding:.95rem 1.05rem;transition:border-color .15s}
.metric:hover{border-color:var(--faint)}
.metric .label{display:flex;align-items:center;gap:.45rem;
color:var(--muted);font-size:.82rem;font-weight:600;letter-spacing:.04em}
.metric .label::before{content:"";width:.5rem;height:.5rem;flex:none;
border-radius:50%;background:var(--accent)}
.metric.level-warn .label::before{background:var(--warn)}
.metric.level-ng .label::before{background:var(--ng)}
.metric.level-none .label::before{background:var(--faint)}
.metric .value{font-size:1.95rem;font-weight:750;line-height:1.2;
margin:.18rem 0 .1rem;font-variant-numeric:tabular-nums;
overflow-wrap:anywhere}
.metric .value.small{font-size:1.3rem;white-space:nowrap;
overflow-wrap:normal;padding:.34rem 0}
.metric.level-warn .value{color:var(--warn)}
.metric.level-ng .value{color:var(--ng)}
.metric .sub{color:var(--muted);font-size:.83rem;
font-variant-numeric:tabular-nums;overflow-wrap:anywhere;min-height:1.3em}
.metric .sub div{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.bar{height:7px;background:var(--surface-3);border-radius:99px;
overflow:hidden;margin-top:.55rem}
.bar>i{display:block;height:100%;border-radius:99px;background:var(--accent);
transition:width .6s ease}
.metric.level-warn .bar>i{background:var(--warn)}
.metric.level-ng .bar>i{background:var(--ng)}
.metric.level-none .bar{visibility:hidden}
.metric.wide{grid-column:span 2}
.net-row{display:flex;justify-content:space-between;gap:1rem}
.net-row .ifname{font-family:var(--mono);font-size:.8rem;color:var(--text)}
details.net{margin-top:.35rem;font-size:.82rem;color:var(--muted)}
details.net summary{cursor:pointer;padding:.25rem 0;color:var(--accent);
font-weight:600}
details.net div{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
/*
 * 📌 サーバー概要
 */
.overview-grid{display:grid;grid-template-columns:repeat(4,1fr);gap:1rem 1.4rem}
.overview-group h3{margin:0 0 .55rem;font-size:.8rem;color:var(--faint);
letter-spacing:.06em;text-transform:uppercase}
.overview-group dl{margin:0;display:grid;gap:.42rem}
.overview-group .row-item{display:flex;justify-content:space-between;
gap:.8rem;align-items:baseline;font-size:.89rem}
.overview-group dt{color:var(--muted);flex:none}
.overview-group dd{margin:0;text-align:right;font-weight:600;
overflow-wrap:anywhere;font-variant-numeric:tabular-nums}
.overview-group dd .sub{display:block;color:var(--faint);
font-size:.79rem;font-weight:400}
.overview-group dd.mono{font-weight:500}
.feature-chips{display:flex;flex-wrap:wrap;gap:.35rem;justify-content:flex-end}
@media (max-width:900px){.overview-grid{grid-template-columns:repeat(2,1fr)}}
@media (max-width:560px){.overview-grid{grid-template-columns:1fr;gap:.9rem}}
/*
 * ⚠️ 電源コマンド（危険操作）
 */
.card.power{border-color:var(--ng);border-width:1.5px}
.card.power h2{color:var(--ng)}
.power-status{border-radius:10px;padding:.85rem 1rem;font-size:.93rem;
background:var(--surface-2);border:1px solid var(--line);
margin-bottom:.85rem}
.power-status.scheduled{background:var(--ng-soft);color:var(--ng);
font-weight:700;border-color:transparent}
.power-status.unknown{background:var(--warn-soft);color:var(--warn);
font-weight:600;border-color:transparent}
.power-controls{display:flex;flex-wrap:wrap;gap:.6rem;align-items:end}
.power-controls label{display:grid;gap:.3rem;color:var(--muted);
font-size:.84rem;font-weight:600}
.power-controls .grow{flex:1;min-width:200px}
.power-controls label[hidden]{display:none}
.power-controls input,.power-controls select{width:100%}
button.danger-solid{background:var(--ng);color:#fff;border-color:transparent}
button.danger-solid:hover{background:var(--ng);filter:brightness(.92)}
button.danger-solid:disabled:hover{background:var(--ng)}
.modal-overlay{position:fixed;inset:0;z-index:60;display:grid;
place-items:center;padding:1rem;
background:rgba(8,15,22,.55);backdrop-filter:blur(3px)}
.modal-overlay[hidden]{display:none}
.modal{width:min(460px,100%);background:var(--surface);color:var(--text);
border:1.5px solid var(--ng);border-radius:var(--radius);
padding:1.3rem 1.35rem;box-shadow:var(--shadow-pop)}
.modal h2{color:var(--ng);font-size:1.1rem;margin-bottom:.6rem}
.modal dl{display:grid;gap:.45rem;margin:.8rem 0}
.modal .row-item{display:flex;justify-content:space-between;gap:1rem;
font-size:.93rem}
.modal dt{color:var(--muted);flex:none}
.modal dd{margin:0;font-weight:700;text-align:right;
overflow-wrap:anywhere}
.modal label{display:grid;gap:.35rem;color:var(--muted);
font-size:.87rem;font-weight:600;margin-top:.9rem}
.modal .row{justify-content:flex-end;margin-top:1.15rem}
/*
 * 📌 グラフ
 */
.legend{display:flex;gap:.5rem;flex-wrap:wrap;margin:0;
color:var(--muted);font-size:.83rem}
.legend span{display:inline-flex;align-items:center;gap:.38rem;
background:var(--surface-2);border:1px solid var(--line);
padding:.18rem .6rem;border-radius:999px}
.legend i{width:.7rem;height:.7rem;border-radius:3px}
canvas{width:100%;height:190px;display:block}
/*
 * 🗄️ テーブル
 */
.scroll{overflow:auto;max-width:100%;max-height:540px;
border:1px solid var(--line);border-radius:10px;background:var(--surface)}
.scroll table{min-width:560px}
table{width:100%;border-collapse:collapse;font-size:.9rem}
thead th{position:sticky;top:0;z-index:2;background:var(--surface-2);
color:var(--muted);font-size:.78rem;font-weight:700;letter-spacing:.05em;
text-align:left;padding:.55rem .65rem;border-bottom:1px solid var(--line);
white-space:nowrap}
tbody td{padding:.55rem .65rem;border-bottom:1px solid var(--line);
overflow-wrap:anywhere;vertical-align:middle}
tbody tr:last-child td{border-bottom:0}
tbody tr:hover{background:var(--surface-2)}
td.num,th.num{text-align:right;font-variant-numeric:tabular-nums;
white-space:nowrap}
td.cmd{max-width:430px;white-space:nowrap;overflow:hidden;
text-overflow:ellipsis;font-family:var(--mono);font-size:.82rem;
color:var(--muted)}
td.desc{max-width:340px;white-space:nowrap;overflow:hidden;
text-overflow:ellipsis;color:var(--muted)}
td.mono,.mono{font-family:var(--mono);font-size:.84rem}
#services td:first-child,#guard td:first-child{white-space:nowrap}
.nowrap{white-space:nowrap}
.badge{display:inline-flex;align-items:center;gap:.36rem;
padding:.14rem .6rem;border-radius:999px;font-size:.79rem;font-weight:600;
background:var(--surface-3);color:var(--muted);white-space:nowrap}
.badge::before{content:"";width:.45rem;height:.45rem;border-radius:50%;
background:currentColor;flex:none}
.badge.ok{background:var(--ok-soft);color:var(--ok)}
.badge.warn{background:var(--warn-soft);color:var(--warn)}
.badge.ng{background:var(--ng-soft);color:var(--ng)}
.badge.muted-badge{background:var(--surface-2,#eee);color:var(--muted)}
.ng-text{color:var(--ng);font-weight:600}
tr.row-ng td{background:var(--ng-soft)}
.detail-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:.4rem 1.2rem}
.log-view{max-height:480px;overflow:auto;white-space:pre-wrap;word-break:break-all}
.badge.plain::before{display:none}
.port-chip{display:inline-block;font-family:var(--mono);font-size:.8rem;
background:var(--surface-2);border:1px solid var(--line);
border-radius:8px;padding:.22rem .55rem;margin:.14rem .1rem}
/* 📌 取得失敗・控えめな注意・更新確認 */
.fetch-errors{color:var(--warn);font-size:.82rem;margin:-.4rem .2rem 0}
.fetch-errors[hidden],.small-note[hidden]{display:none}
.small-note{color:var(--muted);font-size:.84rem;margin:-.4rem .2rem 0}
.small-note a{color:var(--accent);font-weight:600}
.period-toggle{display:inline-flex;gap:.3rem;flex-wrap:wrap}
.period-toggle button{min-height:36px;padding:.3rem .7rem;font-size:.83rem}
.period-toggle button[aria-pressed="true"]{background:var(--accent);
color:#fff;border-color:transparent}
.history-stats{color:var(--muted);font-size:.84rem;margin:.55rem 0 0;
font-variant-numeric:tabular-nums}
.history-stats .warn{font-weight:700}
details.packages{margin-top:.9rem;font-size:.88rem;color:var(--muted)}
details.packages summary{cursor:pointer;color:var(--accent);
font-weight:600;padding:.25rem 0}
details.packages ul{margin:.35rem 0;padding-left:1.2rem}
details.packages li{margin:.18rem 0;overflow-wrap:anywhere}
.modal.neutral{border-color:var(--accent)}
.modal.neutral h2{color:var(--text)}
.modal .error-text{color:var(--ng);font-size:.88rem;font-weight:600;
margin:.7rem 0 0}
.modal .error-text[hidden]{display:none}
.password-row{display:flex;gap:.45rem;align-items:stretch}
.password-row input{flex:1;min-width:0}
.audit-kind{white-space:nowrap;font-weight:600}
.metric.alert-card{border-color:var(--warn);border-width:1.5px}
/*
 * 🎨 状態表示
 */
.empty p{margin:.25rem 0}
.empty{border:1.5px dashed var(--line);border-radius:10px;
padding:1.1rem;text-align:center;color:var(--muted);font-size:.9rem;
background:var(--surface-2)}
.state-box{border-radius:10px;padding:.9rem 1rem;font-size:.92rem}
.docker-disabled{text-align:left}
.docker-disabled ol{margin:.4rem 0 .8rem;padding-left:1.5rem}
.docker-disabled li{margin:.3rem 0;line-height:1.55}
.docker-disabled pre{text-align:left}
.state-box.warn{background:var(--warn-soft);color:var(--warn)}
.state-box.ng{background:var(--ng-soft);color:var(--ng)}
.loading{display:flex;align-items:center;gap:.6rem;color:var(--muted);
font-size:.9rem;padding:.4rem 0}
.loading::before{content:"";width:1rem;height:1rem;flex:none;
border-radius:50%;border:2.5px solid var(--line);
border-top-color:var(--accent);animation:spin .8s linear infinite}
@keyframes spin{to{transform:rotate(360deg)}}
pre{white-space:pre-wrap;overflow-wrap:anywhere;background:var(--surface-2);
border:1px solid var(--line);border-radius:10px;padding:.75rem .85rem;
max-height:340px;overflow:auto;font-size:.81rem;font-family:var(--mono);
line-height:1.5}
ul.events{margin:.4rem 0;padding-left:1.2rem;color:var(--muted);
font-size:.87rem}
ul.events li{margin:.22rem 0;overflow-wrap:anywhere}
/*
 * 📌 ツールバー・入力
 */
.row{display:flex;flex-wrap:wrap;gap:.5rem;align-items:center}
.toolbar{background:var(--surface-2);border:1px solid var(--line);
border-radius:10px;padding:.6rem .7rem;margin-bottom:.8rem}
.toolbar label{display:inline-flex;align-items:center;gap:.4rem;
color:var(--muted);font-size:.86rem;font-weight:600}
input[type="text"],input[type="search"],input[type="password"],select{
padding:.45rem .65rem;border:1px solid var(--line);border-radius:var(--radius-s);
background:var(--surface);color:var(--text);min-height:42px;max-width:100%;
font-family:inherit;font-size:.92rem}
input:focus,select:focus,textarea:focus{outline:none;
border-color:var(--accent);box-shadow:0 0 0 3px var(--accent-soft)}
input[type="checkbox"]{width:1.15rem;height:1.15rem;accent-color:var(--accent)}
input[type="file"]{font-size:.86rem;max-width:100%}
textarea.editor{width:100%;min-height:320px;font-family:var(--mono);
font-size:.86rem;line-height:1.55;background:var(--surface-2);
color:var(--text);border:1px solid var(--line);border-radius:10px;
padding:.8rem}
.crumbs{gap:.3rem;margin-bottom:.7rem;color:var(--faint)}
.crumbs button{padding:.2rem .6rem;min-height:34px;font-size:.86rem}
button.file-name{background:none;border:0;color:var(--accent);
font-weight:600;padding:.3rem .2rem;min-height:36px;text-align:left}
button.file-name:hover{background:var(--accent-soft)}
/*
 * 📌 ターミナル
 */
.term{background:#0b1017;color:#e6edf3;border:1px solid #26313d;
border-radius:12px;padding:.8rem .9rem;font-family:var(--mono);
font-size:.84rem;line-height:1.4;height:440px;overflow:auto;
white-space:pre;outline:none;box-shadow:inset 0 2px 14px rgba(0,0,0,.45)}
.term.idle{white-space:pre-wrap;overflow-wrap:anywhere;overflow-x:hidden}
.term:focus{box-shadow:inset 0 2px 14px rgba(0,0,0,.45),
0 0 0 3px var(--accent-soft);border-color:var(--accent)}
.term-input{margin-top:.7rem}
.term-keys{display:flex;flex-wrap:wrap;gap:.35rem;margin-top:.5rem}
.drop-zone{border:1.5px dashed var(--border);border-radius:10px;
padding:.7rem;margin:.5rem 0;color:var(--muted)}
.drop-zone.over{border-color:var(--accent);color:var(--text)}
.file-preview img{max-width:100%;max-height:70vh;border-radius:8px}
.editor-meta{color:var(--muted);font-size:.82rem}
.term-input input{flex:1;min-width:0;font-family:var(--mono)}
/*
 * 📁 ファイル・Docker 表
 */
#file-list table,#docker-containers table,#docker-images table,
#docker-volumes table,#docker-networks table{min-width:660px}
#file-list th,#file-list td,#docker-containers th,#docker-containers td,
#docker-images th,#docker-images td{white-space:nowrap}
#file-list td:first-child{max-width:280px;overflow:hidden;
text-overflow:ellipsis}
/*
 * 📌 レスポンシブ
 */
@media (max-width:900px){
.grid{grid-template-columns:repeat(2,1fr)}
.metric.wide{grid-column:span 2}}
@media (max-width:560px){
main{padding:.65rem;gap:.7rem}
header{padding:.55rem .7rem}
.updated{display:none}
#pause{display:none}
.header-actions{gap:.35rem}
.header-actions button{padding:.42rem .6rem;font-size:.82rem}
.brand-mark{width:32px;height:32px}
h1{font-size:1rem}
.card{padding:.9rem}
.grid{gap:.6rem}
.metric{padding:.8rem .85rem}
.metric .value{font-size:1.5rem}
.metric .value.small{font-size:1.08rem}
nav.tabs button{gap:.3rem;font-size:.84rem;padding:.42rem .2rem}
nav.tabs button svg{display:none}
.term{height:330px;font-size:.76rem;padding:.65rem}
canvas{height:160px}
thead th,tbody td{padding:.5rem .55rem}}

/*
 * 🎨 UI一新（2026-12-27）
 */
:root{--accent:#4f46e5;--accent-strong:#4338ca;--accent-soft:#e6e6fb;
--accent-2:#0d9488;--radius:18px;--radius-s:11px;
--bg:#e8ebf3;--surface:#ffffff;--surface-2:#f3f5fb;--surface-3:#e6eaf4;
--line:#d5dbe9;--info-soft:#e6e6fb;--chart-cpu:#4f46e5}
@media (prefers-color-scheme:dark){
:root:not([data-theme="light"]){--accent:#818cf8;--accent-strong:#a5b4fc;
--accent-soft:#23264d;--accent-2:#2dd4bf;--bg:#0a0e1a;--surface:#131a2c;
--surface-2:#182136;--surface-3:#202a45;--line:#2a3552;
--info-soft:#23264d;--chart-cpu:#818cf8}}
:root[data-theme="dark"]{--accent:#818cf8;--accent-strong:#a5b4fc;
--accent-soft:#23264d;--accent-2:#2dd4bf;--bg:#0a0e1a;--surface:#131a2c;
--surface-2:#182136;--surface-3:#202a45;--line:#2a3552;
--info-soft:#23264d;--chart-cpu:#818cf8}
body{background:
radial-gradient(900px 420px at 85% -120px,var(--accent-soft),transparent 65%),
radial-gradient(700px 380px at -10% 0,var(--ok-soft),transparent 60%),
var(--bg);background-attachment:fixed}
header{background:linear-gradient(100deg,#141b34,#1e2a52 55%,#123f4a);
color:#eef1fb;border-bottom:0;box-shadow:0 6px 24px rgba(10,16,40,.28)}
header .host-sub{color:#aebadd}
header .updated{color:#8fa0c4}
header button.sub{background:rgba(255,255,255,.08);color:#e6ebfa;
border-color:rgba(255,255,255,.22)}
header button.sub:hover{background:rgba(255,255,255,.18);
border-color:rgba(255,255,255,.4)}
.brand-mark{background:linear-gradient(140deg,#6366f1,#0d9488);
border-radius:12px}
button{background:linear-gradient(135deg,var(--accent),var(--accent-strong));
border-radius:var(--radius-s)}
button:hover{filter:brightness(1.08);background:linear-gradient(135deg,
var(--accent),var(--accent-strong))}
button.sub{background:var(--surface);color:var(--accent)}
button.sub:hover{background:var(--accent-soft);filter:none}
button.danger{background:var(--surface);color:var(--ng)}
button.danger:hover{background:var(--ng-soft);filter:none}
.card{border-radius:var(--radius);padding:1.15rem 1.2rem}
.section-head h2{display:flex;align-items:center;gap:.55rem;
font-size:1.02rem}
.section-head h2::before{content:"";width:.32rem;height:1.05rem;
border-radius:99px;background:linear-gradient(180deg,var(--accent),
var(--accent-2));flex:none}
.banner{border-radius:var(--radius);
box-shadow:inset 6px 0 0 var(--accent),var(--shadow)}
.banner.ok{box-shadow:inset 6px 0 0 var(--ok),var(--shadow)}
.banner.warn{box-shadow:inset 6px 0 0 var(--warn),var(--shadow)}
.banner.ng{box-shadow:inset 6px 0 0 var(--ng),var(--shadow)}
.metric{position:relative;overflow:hidden}
.metric::after{content:"";position:absolute;inset:0 0 auto 0;height:4px;
background:linear-gradient(90deg,var(--accent),var(--accent-2))}
.metric.level-warn::after{background:var(--warn)}
.metric.level-ng::after{background:var(--ng)}
.metric.level-none::after{background:var(--line)}
.metric .value{font-size:2.15rem;letter-spacing:-.01em}
nav.tabs{border-radius:16px;padding:.45rem;gap:.4rem}
nav.tabs button{border-radius:12px;font-weight:650}
nav.tabs button[aria-selected="true"]{
background:linear-gradient(135deg,var(--accent),var(--accent-2));
box-shadow:0 6px 16px rgba(79,70,229,.35)}
thead th{background:var(--surface-3)}
tbody tr:hover{background:var(--accent-soft)}
.scroll{border-radius:14px}
.toolbar{border-radius:14px}
.term{border-radius:16px}
/* 🧭 左ナビ＋右コンテンツの2カラム（上部から揃える） */
main{max-width:1680px}
.layout{display:grid;gap:1rem;align-items:start;min-width:0}
.layout>.panel{min-width:0}
.banner{padding-left:1.15rem}
.banner::before{margin-top:.05rem}
.overview-grid{gap:1.2rem 2rem}
.overview-group dl{gap:.55rem}
.overview-group .row-item{font-size:.93rem;gap:1rem}
.feature-chips{justify-content:flex-start}
#docker-containers table,#docker-images table,#docker-volumes table,
#docker-networks table{min-width:0;table-layout:auto}
#docker-containers th,#docker-containers td{white-space:normal;
overflow-wrap:anywhere;padding:.5rem .5rem}
#docker-containers td:last-child{white-space:nowrap}
/* 🖱️ 内側スクロールはやめ、ページ全体スクロールに統一する */
.scroll{max-height:none;overflow-x:auto;overflow-y:visible;
overscroll-behavior:auto;scrollbar-width:thin}
.log-view,pre,.term{overscroll-behavior:contain;scrollbar-width:thin}
#file-list{max-height:none;overflow-x:auto;overflow-y:visible}
#file-list table{min-width:0}
#file-list th,#file-list td{white-space:normal;overflow-wrap:anywhere}
@media (min-width:1024px){
.layout{grid-template-columns:224px minmax(0,1fr);gap:1.2rem}
nav.tabs{flex-direction:column;position:sticky;top:86px;padding:.6rem}
nav.tabs button{justify-content:flex-start;padding:.62rem .8rem;
min-height:48px;font-size:.95rem}
nav.tabs button svg{width:19px;height:19px}}
@media (max-width:760px){
main{padding-bottom:104px}
.layout{display:block}
nav.tabs{position:fixed;left:.55rem;right:.55rem;bottom:.55rem;z-index:40;
box-shadow:var(--shadow-pop)}
nav.tabs button{flex-direction:column;gap:.12rem;font-size:.72rem;
padding:.4rem .1rem;min-height:54px}
nav.tabs button svg{display:block;width:20px;height:20px}
.metric .value{font-size:1.65rem}}

/* 🎨 本格UI（2026-12-27）: 情報階層・操作導線・密度の作り込み */
:root{--sidebar:#111936;--sidebar-2:#1a2450;--focus-ring:0 0 0 3px var(--accent-soft);
--card-border:color-mix(in srgb,var(--line) 82%,transparent)}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){--sidebar:#0d1328;--sidebar-2:#162044}}
:root[data-theme="dark"]{--sidebar:#0d1328;--sidebar-2:#162044}
body{font-size:15px}
header{padding:.72rem 1.25rem}
main{padding:1.25rem}
.card{border-color:var(--card-border);box-shadow:0 1px 2px rgba(15,23,42,.04),0 12px 32px rgba(15,23,42,.055)}
.section-head{margin-bottom:.95rem}
.section-head h2{font-size:1.06rem;letter-spacing:.015em}
.section-note{font-size:.79rem}
button{min-height:40px}
button.sub{box-shadow:0 1px 2px rgba(15,23,42,.04)}
input[type="text"],input[type="search"],input[type="password"],select,textarea{box-shadow:inset 0 1px 2px rgba(15,23,42,.03)}
.nav-label{display:none}
.nav-foot{display:none}
@media (min-width:1024px){
.layout{grid-template-columns:248px minmax(0,1fr);gap:1.35rem}
nav.tabs{top:88px;padding:.75rem;background:linear-gradient(165deg,var(--sidebar),var(--sidebar-2) 62%,#0d3b42);border:0;color:#dbe4ff;box-shadow:0 18px 42px rgba(10,16,40,.28)}
.nav-label{display:block;padding:.25rem .65rem .65rem;color:#93a4cf;font-size:.72rem;font-weight:800;letter-spacing:.14em;text-transform:uppercase}
nav.tabs button{color:#c6d2f2;border-radius:13px;padding:.72rem .85rem}
nav.tabs button:hover{background:rgba(255,255,255,.09);color:#fff}
nav.tabs button[aria-selected="true"]{background:linear-gradient(135deg,#6366f1,#0d9488);color:#fff;box-shadow:0 10px 24px rgba(45,212,191,.22)}
.nav-foot{display:block;margin-top:.85rem;padding:.8rem .65rem .2rem;border-top:1px solid rgba(255,255,255,.13);color:#93a4cf;font-size:.76rem;line-height:1.65}
.nav-foot kbd{display:inline-grid;place-items:center;min-width:1.35rem;height:1.35rem;padding:0 .25rem;border:1px solid rgba(255,255,255,.22);border-bottom-width:2px;border-radius:5px;background:rgba(255,255,255,.08);color:#e6ebfa;font-family:var(--mono);font-size:.72rem}
}
/* 🖥️ ダッシュボード: 概要ヒーローと2カラム情報設計 */
#panel-dashboard{gap:1.15rem}
.dash-overview{position:relative;overflow:hidden;padding:1.35rem 1.4rem}
.dash-overview::before{content:"";position:absolute;inset:0 0 auto;height:5px;background:linear-gradient(90deg,var(--accent),var(--accent-2),var(--ok))}
.overview-hero{display:grid;grid-template-columns:minmax(0,1.35fr) repeat(4,minmax(128px,.65fr));gap:.8rem;margin-bottom:1.15rem}
.hero-main{padding:1rem 1.05rem;border-radius:16px;color:#eef2ff;background:linear-gradient(135deg,#1e2a52,#27306a 55%,#0f4c4c);box-shadow:0 14px 30px rgba(30,42,82,.22)}
.hero-kicker{color:#aebadd;font-size:.74rem;font-weight:800;letter-spacing:.13em;text-transform:uppercase}
.hero-host{margin:.25rem 0 .15rem;font-size:1.65rem;line-height:1.15;font-weight:800;letter-spacing:-.02em;overflow-wrap:anywhere}
.hero-meta{color:#c6d2f2;font-size:.86rem}
.hero-stat{display:grid;align-content:center;gap:.12rem;padding:.95rem 1rem;border:1px solid var(--line);border-radius:16px;background:var(--surface-2)}
.hero-stat .k{color:var(--muted);font-size:.78rem;font-weight:750;letter-spacing:.05em}
.hero-stat .v{font-size:1.28rem;font-weight:800;line-height:1.25;font-variant-numeric:tabular-nums;overflow-wrap:anywhere}
.hero-stat .s{color:var(--faint);font-size:.79rem}
.hero-stat.ok .v{color:var(--ok)}.hero-stat.warn .v{color:var(--warn)}.hero-stat.ng .v{color:var(--ng)}
.overview-group{padding:1rem;border:1px solid var(--line);border-radius:16px;background:color-mix(in srgb,var(--surface-2) 72%,var(--surface))}
.overview-group h3{margin-bottom:.75rem;color:var(--muted)}
#metrics{grid-template-columns:repeat(4,1fr)}
.metric{min-height:154px;padding:1.05rem 1.1rem}
.metric .label{font-size:.8rem;text-transform:uppercase;letter-spacing:.07em}
.metric .value{font-size:2.25rem}
.metric .spark{display:block;width:100%;height:30px;margin-top:.55rem}
.metric.wide{grid-column:span 2}
@media (min-width:1280px){
#panel-dashboard{grid-template-columns:repeat(2,minmax(0,1fr))}
#panel-dashboard>.dash-overview,#panel-dashboard>#metrics,#panel-dashboard>.dash-history,#panel-dashboard>.dash-power{grid-column:1/-1}
}
@media (max-width:1180px){.overview-hero{grid-template-columns:repeat(2,1fr)}.hero-main{grid-column:1/-1}}
@media (max-width:900px){#metrics{grid-template-columns:repeat(2,1fr)}}
@media (max-width:560px){.overview-hero{grid-template-columns:1fr 1fr}.hero-host{font-size:1.35rem}.metric{min-height:132px}}
/* 📈 グラフ */
#chart{height:240px}
.legend span{font-weight:650}
/* 🤖 Bot管理: サマリー・カテゴリ・ランタイム */
.bots-toolbar{position:sticky;top:76px;z-index:12;background:color-mix(in srgb,var(--surface) 92%,transparent);backdrop-filter:blur(10px)}
.bots-toolbar label{white-space:nowrap}
.bots-toolbar input[type="search"]{min-width:min(320px,100%)}
.kpi-grid{display:grid;grid-template-columns:repeat(5,1fr);gap:.75rem;margin:.95rem 0 1.1rem}
.kpi{padding:.9rem 1rem;border:1px solid var(--line);border-radius:15px;background:var(--surface-2)}
.kpi .k{color:var(--muted);font-size:.78rem;font-weight:750}
.kpi .v{margin-top:.1rem;font-size:1.55rem;font-weight:820;line-height:1.2;font-variant-numeric:tabular-nums}
.kpi .s{color:var(--faint);font-size:.79rem}
.kpi.ok .v{color:var(--ok)}.kpi.ng{border-color:var(--ng)}.kpi.ng .v{color:var(--ng)}
.bot-category{margin-top:1.15rem}
.bot-category-head{display:flex;align-items:center;gap:.6rem;margin:0 0 .55rem}
.bot-category-head h3{margin:0;font-size:.98rem}
.bot-category-head .count{padding:.08rem .55rem;border-radius:999px;background:var(--accent-soft);color:var(--accent);font-size:.78rem;font-weight:800}
.bot-category-head::after{content:"";height:1px;flex:1;background:var(--line)}
.bot-cell{display:flex;align-items:center;gap:.7rem;min-width:190px}
.bot-avatar{flex:none;width:38px;height:38px;display:grid;place-items:center;border-radius:12px;color:#fff;font-weight:850;background:linear-gradient(140deg,var(--accent),var(--accent-2));box-shadow:0 6px 14px rgba(79,70,229,.22);overflow:hidden}
.bot-avatar img{width:100%;height:100%;object-fit:cover;display:block}
.bot-name{font-weight:750;line-height:1.3}
.bot-sub{color:var(--faint);font-size:.79rem;line-height:1.35;overflow-wrap:anywhere}
.runtime-badge{display:inline-flex;align-items:center;gap:.35rem;padding:.16rem .58rem;border-radius:999px;font-size:.78rem;font-weight:750;background:var(--surface-3);color:var(--muted);white-space:nowrap}
.runtime-badge.container{background:var(--accent-soft);color:var(--accent)}
.runtime-badge.pm2{background:var(--warn-soft);color:var(--warn)}
@media (max-width:900px){.kpi-grid{grid-template-columns:repeat(2,1fr)}.bots-toolbar{top:64px}}
@media (max-width:560px){.kpi-grid{grid-template-columns:1fr 1fr}.kpi{padding:.75rem}.kpi .v{font-size:1.3rem}}
/* 🤖 Bot詳細: ヒーロー・区画・設定グリッド */
.bot-detail-hero{display:flex;flex-wrap:wrap;gap:1rem;align-items:center;justify-content:space-between;padding:1.1rem 1.15rem;margin-bottom:1rem;border-radius:18px;color:#eef2ff;background:linear-gradient(130deg,#1e2a52,#27306a 58%,#0f4c4c);box-shadow:0 14px 30px rgba(30,42,82,.2)}
.bot-detail-title{display:flex;align-items:center;gap:.85rem;min-width:0}
.bot-detail-title .bot-avatar{width:52px;height:52px;border-radius:16px;font-size:1.25rem}
.bot-detail-title h3{margin:0;font-size:1.35rem;line-height:1.25;color:#fff;overflow-wrap:anywhere}
.bot-detail-title .muted{color:#b9c6e8}
.bot-detail-actions{display:flex;flex-wrap:wrap;gap:.5rem;align-items:center}
.detail-kpis{display:grid;grid-template-columns:repeat(4,1fr);gap:.75rem;margin-bottom:1rem}
.detail-section{padding:1rem 1.05rem;border:1px solid var(--line);border-radius:16px;background:color-mix(in srgb,var(--surface-2) 62%,var(--surface));margin-top:1rem}
.detail-section>h4{margin:0 0 .8rem;font-size:1rem}
.detail-grid{gap:.65rem .9rem}
.detail-grid .row-item{padding:.72rem .8rem;border:1px solid var(--line);border-radius:12px;background:var(--surface)}
.detail-grid dt{color:var(--muted);font-size:.79rem;font-weight:700}
.detail-grid dd{margin:.18rem 0 0;font-weight:650;overflow-wrap:anywhere}
.location-list{display:grid;gap:.55rem;margin:0;padding:0;list-style:none}
.location-list li{padding:.65rem .75rem;border:1px solid var(--line);border-radius:12px;background:var(--surface);overflow-wrap:anywhere}
.guard-list{display:grid;gap:.5rem;margin:0;padding:0;list-style:none}
.guard-list li{display:flex;flex-wrap:wrap;gap:.45rem;align-items:center;padding:.6rem .7rem;border:1px solid var(--line);border-radius:12px;background:var(--surface)}
.settings-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:.8rem}
.setting-field{padding:.85rem .9rem;border:1px solid var(--line);border-radius:14px;background:var(--surface)}
.setting-field:has(.dict-rows){grid-column:1/-1}
.setting-field label{line-height:1.45}
.setting-field input[type="text"],.setting-field select,.setting-field textarea{width:100%;margin-top:.45rem}
.dict-row{margin:.45rem 0}
.dict-row input{flex:1;min-width:150px}
.setting-group-title{grid-column:1/-1;margin:.4rem 0 -.2rem;font-size:.95rem}
.log-group{border:1px solid var(--line);border-radius:12px;padding:.55rem .7rem;margin:.6rem 0;background:color-mix(in srgb,var(--surface-2) 55%,var(--surface))}
.log-group summary{cursor:pointer;font-weight:700}
.log-group .dict-row{align-items:center}
.log-row-label{min-width:210px;flex:1}
.log-row-label code{display:block;color:var(--muted);font-size:.78rem;overflow-wrap:anywhere}
.log-bulk{display:flex;flex-wrap:wrap;gap:.45rem;align-items:center;margin:.55rem 0}
.log-bulk input[type="text"]{flex:1;min-width:170px;width:auto;margin-top:0}
.log-summary{margin:.45rem 0;line-height:1.6}
.dict-row select{flex:0 1 190px;min-width:150px;width:auto;margin-top:0}
.vc-lobby-head{display:flex;flex-wrap:wrap;gap:.5rem;margin:.45rem 0 0;color:var(--muted);font-size:.82rem;font-weight:700}
.vc-lobby-head span{flex:1;min-width:150px}
.vc-lobby-head .vc-head-mode{flex:0 1 190px;min-width:150px}
.vc-lobby-head .vc-head-action{flex:0 0 4.5rem;min-width:0}
.log-toolbar{position:sticky;top:76px;z-index:8}
.log-view{border-radius:14px;background:#0b1017;color:#dbe7f3;border-color:#26313d;padding:.9rem 1rem;line-height:1.55}
@media (max-width:900px){.detail-kpis{grid-template-columns:repeat(2,1fr)}.settings-grid{grid-template-columns:1fr}.log-toolbar{top:64px}}
/* 🧰 ターミナル・ファイル・コンテナ共通 */
#panel-terminal .toolbar,#panel-files .toolbar,#panel-docker .toolbar{position:sticky;top:76px;z-index:12;background:color-mix(in srgb,var(--surface-2) 92%,transparent);backdrop-filter:blur(10px);box-shadow:0 8px 22px rgba(15,23,42,.06)}
.term{height:500px}
.drop-zone{border:1.5px dashed var(--line);background:var(--surface-2);text-align:center;padding:1rem}
.drop-zone.over{background:var(--accent-soft)}
.crumbs{padding:.45rem .55rem;border:1px solid var(--line);border-radius:12px;background:var(--surface-2)}
#docker-banner .state-box{border-radius:14px;font-weight:650}
.state-box.ok{background:var(--ok-soft);color:var(--ok)}
.docker-summary{display:grid;grid-template-columns:repeat(4,1fr);gap:.75rem;margin:.9rem 0}
@media (max-width:900px){#panel-terminal .toolbar,#panel-files .toolbar,#panel-docker .toolbar{top:64px}.docker-summary{grid-template-columns:repeat(2,1fr)}.term{height:380px}}
/* 🔔 トースト */
.toast-region{position:fixed;right:1rem;bottom:1rem;z-index:80;display:grid;gap:.55rem;max-width:min(420px,calc(100vw - 2rem))}
.toast{padding:.85rem 1rem;border-radius:14px;background:#17213d;color:#eef2ff;box-shadow:0 16px 38px rgba(10,16,40,.3);font-weight:650;overflow-wrap:anywhere}
.toast.ng{background:#5c1d18}.toast.ok{background:#123f2b}
@media (max-width:760px){.toast-region{bottom:92px;left:1rem;right:1rem;max-width:none}}
/* 📌 密度とボタン境界（2026-12-27） */
:root{--button-line:color-mix(in srgb,var(--accent) 48%,var(--line));
--button-shadow:0 1px 2px rgba(15,23,42,.12),0 3px 8px rgba(15,23,42,.08)}
button{border:1.5px solid var(--button-line);box-shadow:var(--button-shadow);
transition:background .15s,border-color .15s,color .15s,box-shadow .15s,transform .08s}
button:hover{border-color:var(--accent);box-shadow:0 2px 4px rgba(15,23,42,.14),0 6px 14px rgba(15,23,42,.12)}
button:active:not(:disabled){transform:translateY(1px);
box-shadow:inset 0 2px 5px rgba(15,23,42,.22)}
button.sub{background:color-mix(in srgb,var(--surface-2) 72%,var(--surface));
border-color:var(--button-line);color:var(--accent);font-weight:700}
button.sub:hover{background:var(--accent-soft);border-color:var(--accent)}
button.danger{border-color:color-mix(in srgb,var(--ng) 58%,var(--line))}
button.danger:hover{border-color:var(--ng)}
button:disabled{box-shadow:none;transform:none}
header button.sub{background:rgba(255,255,255,.14);color:#fff;
border-color:rgba(255,255,255,.48);
box-shadow:0 1px 3px rgba(0,0,0,.28),inset 0 1px 0 rgba(255,255,255,.16)}
header button.sub:hover{background:rgba(255,255,255,.24);
border-color:rgba(255,255,255,.78)}
nav.tabs button{border:1.5px solid transparent;box-shadow:none}
nav.tabs button:hover{border-color:rgba(255,255,255,.28)}
nav.tabs button[aria-selected="true"]{border-color:rgba(255,255,255,.42)}
.badge,.runtime-badge,.status-pill{border:1px solid transparent;box-shadow:none;
cursor:default}
.badge.ok,.status-pill.ok{border-color:color-mix(in srgb,var(--ok) 24%,transparent)}
.badge.warn,.status-pill.warn{border-color:color-mix(in srgb,var(--warn) 28%,transparent)}
.badge.ng,.status-pill.ng{border-color:color-mix(in srgb,var(--ng) 28%,transparent)}
#panel-dashboard{gap:.95rem}
#panel-dashboard .card{padding:1rem 1.05rem}
#panel-dashboard .section-head{margin-bottom:.65rem}
.metric{min-height:128px;padding:.9rem 1rem}
.metric .spark{height:24px;margin-top:.35rem}
#chart{height:205px}
.dash-overview{padding:1.1rem 1.15rem}
.overview-hero{margin-bottom:.85rem}
.overview-group{padding:.8rem .85rem}
table{font-size:.86rem}
thead th{padding:.42rem .55rem}
tbody td{padding:.4rem .55rem}
.compact-details{margin-top:.65rem}
.compact-details>summary{display:inline-flex;align-items:center;gap:.35rem;
cursor:pointer;color:var(--accent);font-weight:750;padding:.38rem .65rem;
border:1.5px solid var(--button-line);border-radius:9px;background:var(--surface-2);
box-shadow:var(--button-shadow);list-style:none}
.compact-details>summary::-webkit-details-marker{display:none}
.compact-details>summary::before{content:"＋";font-weight:850}
.compact-details[open]>summary::before{content:"－"}
.compact-details>summary:hover{background:var(--accent-soft);border-color:var(--accent)}
.compact-details>.scroll,.compact-details>.service-grid{margin-top:.65rem}
.service-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:.55rem}
.service-item{display:grid;gap:.38rem;align-content:start;padding:.62rem .68rem;
border:1px solid var(--line);border-radius:12px;background:var(--surface-2);
min-width:0}
.service-item.abnormal{border-color:var(--ng);background:var(--ng-soft);
box-shadow:inset 4px 0 0 var(--ng)}
.service-item.intentional{opacity:.78}
.service-main{display:flex;align-items:flex-start;justify-content:space-between;
gap:.5rem;min-width:0}
.service-name{min-width:0;font-weight:750;line-height:1.3;overflow-wrap:anywhere}
.service-label{display:block;color:var(--muted);font-size:.79rem;font-weight:600}
.service-desc{color:var(--muted);font-size:.8rem;line-height:1.35;white-space:nowrap;
overflow:hidden;text-overflow:ellipsis}
.service-actions{display:flex;flex-wrap:wrap;gap:.35rem;margin-top:.08rem}
.service-actions button{min-height:34px;padding:.28rem .58rem;font-size:.8rem}
.service-meta{display:flex;flex-wrap:wrap;gap:.3rem;align-items:center}
.service-summary{display:flex;flex-wrap:wrap;gap:.4rem;margin-bottom:.65rem}
.service-summary .badge{font-size:.8rem}
.list-summary{display:flex;flex-wrap:wrap;gap:.4rem;margin-bottom:.6rem}
@media (min-width:1280px){
#panel-dashboard>.dash-services,#panel-dashboard>.dash-audit{grid-column:1/-1}
}
@media (max-width:1279px){.service-grid{grid-template-columns:repeat(2,minmax(0,1fr))}}
@media (max-width:760px){
.service-grid{grid-template-columns:1fr}
.service-actions button{min-height:40px}
#chart{height:175px}
.metric{min-height:116px}
}

/* 🗂️ ページ切り分け（2026-12-27）: グループ見出しとモバイル横スクロール */
.nav-group{display:none}
@media (min-width:1024px){
.nav-group{display:block;padding:.7rem .65rem .3rem;color:#93a4cf;
font-size:.7rem;font-weight:800;letter-spacing:.14em}
.nav-group:first-of-type{padding-top:.25rem}
nav.tabs button{min-height:44px;padding:.55rem .8rem}}
@media (max-width:1023px){
nav.tabs{overflow-x:auto;scrollbar-width:none}
nav.tabs::-webkit-scrollbar{display:none}
nav.tabs button{flex:0 0 auto;min-width:64px}}
@media (max-width:760px){
nav.tabs button{min-width:60px}}
.panel{gap:.95rem}
.panel .card{padding:1rem 1.05rem}
.panel .section-head{margin-bottom:.65rem}
#panel-services .service-grid{grid-template-columns:repeat(3,minmax(0,1fr))}
@media (max-width:1279px){
#panel-services .service-grid{grid-template-columns:repeat(2,minmax(0,1fr))}}
@media (max-width:760px){
#panel-services .service-grid{grid-template-columns:1fr}}
</style>
</head>
<body>
<header>
<div class="brand">
<span class="brand-mark" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 12h4l2.5-6 4 12L16 12h5"/></svg></span>
<div>
<h1 id="title">ServerPortal</h1>
<div class="host-sub" id="hostname">接続中…</div>
</div>
</div>
<div class="header-actions">
<span class="status-pill" id="status-pill">確認中</span>
<span class="updated" id="updated" role="status" aria-live="polite"></span>
<button class="sub" id="theme-toggle" type="button" aria-label="テーマ切替">テーマ: 自動</button>
<button class="sub" id="pause" type="button" aria-pressed="false">自動更新を停止</button>
<button class="sub" id="refresh" type="button">全体を更新</button>
<button class="sub" id="logout" type="button">ログアウト</button>
</div>
</header>
<main>
<div class="banner" id="banner" role="alert">状態を確認中…</div>
<p class="fetch-errors" id="fetch-errors" role="status" aria-live="polite" hidden></p>
<p class="small-note" id="security-note" hidden></p>
<p class="small-note" id="update-check" role="status" aria-live="polite"></p>
<div class="layout">
<nav class="tabs" role="tablist" aria-label="機能切替">
<div class="nav-group">概要</div>
<button type="button" role="tab" data-tab="dashboard" aria-selected="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="3" width="7" height="9" rx="1.5"/><rect x="14" y="3" width="7" height="5" rx="1.5"/><rect x="14" y="12" width="7" height="9" rx="1.5"/><rect x="3" y="16" width="7" height="5" rx="1.5"/></svg>ダッシュボード</button>
<div class="nav-group">運用</div>
<button type="button" role="tab" data-tab="services" aria-selected="false"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M4 6h16M4 12h16M4 18h16"/><circle cx="8" cy="6" r="1.6"/><circle cx="16" cy="12" r="1.6"/><circle cx="10" cy="18" r="1.6"/></svg>サービス</button>
<button type="button" role="tab" data-tab="bots" aria-selected="false"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="4" y="8" width="16" height="12" rx="2"/><path d="M12 8V4M8 4h8"/><circle cx="9" cy="14" r="1"/><circle cx="15" cy="14" r="1"/></svg>Bot管理</button>
<button type="button" role="tab" data-tab="docker" aria-selected="false"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3 21 8v8l-9 5-9-5V8z"/><path d="M3 8l9 5 9-5M12 13v8"/></svg>コンテナ</button>
<div class="nav-group">監視</div>
<button type="button" role="tab" data-tab="guard" aria-selected="false"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3l7 3v5c0 4.5-3 8-7 10-4-2-7-5.5-7-10V6z"/><path d="m9 12 2 2 4-4"/></svg>ServerGuard</button>
<button type="button" role="tab" data-tab="processes" aria-selected="false"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M4 20V10M10 20V4M16 20v-8M22 20H2"/></svg>プロセス</button>
<button type="button" role="tab" data-tab="ports" aria-selected="false"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="3"/><path d="M12 2v4M12 18v4M2 12h4M18 12h4"/></svg>ポート</button>
<button type="button" role="tab" data-tab="audit" aria-selected="false"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M6 3h9l4 4v14H6z"/><path d="M9 9h6M9 13h6M9 17h4"/></svg>監査ログ</button>
<div class="nav-group">操作</div>
<button type="button" role="tab" data-tab="terminal" aria-selected="false"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="4" width="18" height="16" rx="2"/><path d="m7 9 3 3-3 3M12.5 15H17"/></svg>ターミナル</button>
<button type="button" role="tab" data-tab="files" aria-selected="false"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 7a2 2 0 0 1 2-2h4l2 2.5h8A2 2 0 0 1 21 9.5v8A2 2 0 0 1 19 19.5H5A2 2 0 0 1 3 17.5z"/></svg>ファイル</button>
<button type="button" role="tab" data-tab="power" aria-selected="false"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3v8"/><path d="M6.3 6.5a8 8 0 1 0 11.4 0"/></svg>電源</button>
<div class="nav-foot">ショートカット<br><kbd>1</kbd>〜<kbd>9</kbd>・<kbd>0</kbd>・<kbd>-</kbd> 画面切替<br><kbd>/</kbd> Bot検索</div>
</nav>
<div class="panel" id="panel-dashboard">
<section class="card dash-overview" aria-label="サーバー概要">
<div class="section-head"><h2>サーバー概要</h2><span class="row"><span class="section-note" id="overview-note">ホストの素性と状態集計</span><button class="sub" id="ip-mask-toggle" type="button" aria-pressed="true">公開IPを表示</button></span></div>
<div id="overview"><p class="loading">読み込み中…</p></div>
</section>
<section class="grid" id="metrics" aria-label="主要指標"></section>
<section class="card dash-history">
<div class="section-head"><h2>履歴グラフ</h2>
<span class="row"><span class="period-toggle" role="group" aria-label="履歴の期間">
<button class="sub" type="button" data-history-hours="24" aria-pressed="true">24時間</button>
<button class="sub" type="button" data-history-hours="168" aria-pressed="false">7日</button>
<button class="sub" type="button" data-history-hours="720" aria-pressed="false">30日</button>
</span>
<p class="legend"><span><i style="background:var(--chart-cpu)"></i>CPU%</span><span><i style="background:var(--chart-memory)"></i>メモリ%</span><span><i style="background:var(--chart-disk)"></i>ディスク%</span></p></span></div>
<canvas id="chart" width="1000" height="360" role="img" aria-label="CPU・メモリ・ディスク使用率の履歴グラフ"></canvas>
<p class="history-stats" id="history-stats"></p>
</section>
</div>
<div class="panel" id="panel-services" hidden>
<section class="card dash-services">
<div class="section-head"><h2>サービス</h2><span class="section-note">設定済みユニットと failed units</span></div>
<div id="services"><p class="loading">読み込み中…</p></div>
<div id="failed"></div>
<pre id="logs" class="log-view" hidden></pre>
</section>
</div>
<div class="panel" id="panel-guard" hidden>
<section class="card dash-guard">
<div class="section-head"><h2>ServerGuard</h2><span class="section-note">自己監視チェックの判定</span></div>
<div id="guard"><p class="loading">読み込み中…</p></div>
</section>
<section class="card dash-peers">
<div class="section-head"><h2>ピア Portal</h2><span class="section-note">他ホストの状態</span></div>
<div id="peers"><p class="loading">読み込み中…</p></div>
</section>
</div>
<div class="panel" id="panel-processes" hidden>
<section class="card dash-processes">
<div class="section-head"><h2>プロセス上位（メモリ順）</h2><span class="section-note">RSS の大きい順</span></div>
<div class="scroll" id="processes"></div>
</section>
</div>
<div class="panel" id="panel-ports" hidden>
<section class="card dash-ports">
<div class="section-head"><h2>待ち受けポート</h2><span class="section-note">TCP / UDP・到達範囲つき</span></div>
<div id="ports"></div>
</section>
</div>
<div class="panel" id="panel-audit" hidden>
<section class="card dash-audit">
<div class="section-head"><h2>監査ログ</h2><span class="section-note">直近の操作・認証イベント（新しい順）</span></div>
<div id="audit"><p class="loading">読み込み中…</p></div>
</section>
</div>
<div class="panel" id="panel-power" hidden>
<section class="card power dash-power" aria-label="電源コマンド">
<details>
<summary><strong>電源</strong> <span class="section-note">危険操作（設定で明示的に有効化したときだけ使える opt-in 機能）</span></summary>
<div id="power-body"><p class="loading">読み込み中…</p></div>
</details>
</section>
</div>
<div class="panel" id="panel-bots" hidden>
<section class="card">
<div class="section-head"><h2>Bot 管理コンソール</h2><span class="section-note">各Botの状態・ログ・操作（操作は確認＋再認証＋監査ログ付き）</span></div>
<div id="bots-list-wrap">
<div class="row toolbar bots-toolbar"><label>検索 <input type="search" id="bots-search" placeholder="Bot名・ユニット・コンテナ・イメージ"></label>
<label>表示 <select id="bots-filter"><option value="all">すべて</option><option value="abnormal">異常のみ</option><option value="running">稼働中のみ</option><option value="stopped">意図的停止のみ</option><option value="container">コンテナのみ</option><option value="systemd">systemdのみ</option></select></label>
<button class="sub" type="button" id="bots-reload">一覧を再読込</button></div>
<div id="bots-summary"></div>
<div id="bots-body"><p class="loading">読み込み中…</p></div>
</div>
</section>
</div>
<div class="panel" id="panel-bot-detail" hidden>
<section class="card">
<div id="bot-detail"></div>
</section>
</div>
<div class="panel" id="panel-terminal" hidden>
<section class="card">
<div class="section-head"><h2>ターミナル</h2><span class="section-note">設定で明示的に有効化したときだけ使える機能</span></div>
<div id="terminal-body"><p class="loading">読み込み中…</p></div>
</section>
</div>
<div class="panel" id="panel-files" hidden>
<section class="card">
<div class="section-head"><h2>ファイルマネージャー</h2><span class="section-note">許可ルート配下のみ</span></div>
<div id="files-body"><p class="loading">読み込み中…</p></div>
</section>
</div>
<div class="panel" id="panel-docker" hidden>
<section class="card">
<div class="section-head"><h2>コンテナ（Docker）</h2><span class="section-note">閲覧と、設定で有効化したときだけの操作</span></div>
<div id="docker-body"><p class="loading">読み込み中…</p></div>
</section>
</div>
</div>
<div class="toast-region" id="toast-region" aria-live="polite"></div>
<div class="modal-overlay" id="power-modal" hidden>
<div class="modal" role="alertdialog" aria-modal="true" aria-labelledby="power-modal-title">
<h2 id="power-modal-title">電源操作の確認</h2>
<p class="muted" id="power-modal-desc"></p>
<dl>
<div class="row-item"><dt>対象ホスト</dt><dd id="power-modal-host">—</dd></div>
<div class="row-item"><dt>操作</dt><dd id="power-modal-action">—</dd></div>
<div class="row-item"><dt>遅延</dt><dd id="power-modal-delay">—</dd></div>
<div class="row-item"><dt>理由</dt><dd id="power-modal-reason">—</dd></div>
</dl>
<label>確認のためホスト名を入力
<input type="text" id="power-modal-input" autocomplete="off" autocapitalize="none" spellcheck="false">
</label>
<div class="row">
<button type="button" class="sub" id="power-modal-cancel">やめる</button>
<button type="button" class="danger-solid" id="power-modal-execute" disabled>実行する</button>
</div>
</div>
</div>
<div class="modal-overlay" id="reauth-modal" hidden>
<div class="modal neutral" role="alertdialog" aria-modal="true" aria-labelledby="reauth-modal-title">
<h2 id="reauth-modal-title">再認証が必要です</h2>
<p class="muted">危険な操作の前に、パスワードをもう一度入力してください。成功すると元の操作を1回だけ再試行します。</p>
<label for="reauth-password">パスワード</label>
<div class="password-row">
<input type="password" id="reauth-password" autocomplete="current-password">
<button type="button" class="sub" id="reauth-password-toggle" aria-pressed="false" aria-label="パスワードを表示">表示</button>
</div>
<p class="error-text" id="reauth-error" role="alert" hidden></p>
<div class="row">
<button type="button" class="sub" id="reauth-cancel">やめる</button>
<button type="button" id="reauth-submit">再認証して続ける</button>
</div>
</div>
</div>
</main>
<script>
"use strict";
let csrfToken = "";
let allowActions = false;
let lastSamples = [];
let lastOverview = null;
let lastHistoryStats = null;
let lastPorts = [];
// 📌 履歴期間の選択を保持する
let historyHours = 24;
try {
  const savedHours = Number(
    localStorage.getItem("serverportal-history-hours"));
  if ([24, 168, 720].indexOf(savedHours) >= 0) {
    historyHours = savedHours;
  }
} catch (e) { /* 💡 保存できなくても既定の24時間で表示する */ }
// 🔐 公開IPは既定でマスクし、選択を保持する
let ipMasked = true;
try {
  ipMasked =
    localStorage.getItem("serverportal-ip-masked") !== "0";
} catch (e) { /* 💡 読めない場合はマスクしたままにする */ }
// 📌 テーマ（自動 / ライト / ダーク）
function currentTheme() {
  try {
    return localStorage.getItem("serverportal-theme") || "auto";
  } catch (e) { return "auto"; }
}
function applyTheme(theme) {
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
  } catch (e) { /* 💡 保存できなくても表示は切り替える */ }
  const labels = {auto: "テーマ: 自動", light: "テーマ: ライト",
    dark: "テーマ: ダーク"};
  document.getElementById("theme-toggle").textContent =
    labels[theme] || labels.auto;
  drawChart(lastSamples);
}
document.getElementById("theme-toggle")
  .addEventListener("click", function () {
    const order = ["auto", "dark", "light"];
    const next = order[(order.indexOf(currentTheme()) + 1) % 3];
    applyTheme(next);
  });
applyTheme(currentTheme());
// 🔐 公開IPマスク切替（既定マスク・保持）
function updateIpMaskButton() {
  const btn = document.getElementById("ip-mask-toggle");
  btn.textContent = ipMasked ? "公開IPを表示" : "公開IPを隠す";
  btn.setAttribute("aria-pressed", String(ipMasked));
  btn.setAttribute("aria-label", ipMasked
    ? "公開IPはマスク中。押すと表示します"
    : "公開IPを表示中。押すと隠します");
}
document.getElementById("ip-mask-toggle")
  .addEventListener("click", function () {
    ipMasked = !ipMasked;
    try {
      localStorage.setItem("serverportal-ip-masked",
        ipMasked ? "1" : "0");
    } catch (e) { /* 💡 保存できなくても表示は切り替える */ }
    updateIpMaskButton();
    if (lastOverview) renderOverview(lastOverview);
  });
updateIpMaskButton();
// 📌 履歴期間切替（選択保持）
function updateHistoryButtons() {
  document.querySelectorAll("[data-history-hours]")
    .forEach(function (btn) {
      btn.setAttribute("aria-pressed",
        String(Number(btn.dataset.historyHours) === historyHours));
    });
}
document.querySelectorAll("[data-history-hours]")
  .forEach(function (btn) {
    btn.addEventListener("click", function () {
      historyHours = Number(btn.dataset.historyHours);
      try {
        localStorage.setItem("serverportal-history-hours",
          String(historyHours));
      } catch (e) { /* 💡 保存できなくても表示は切り替える */ }
      updateHistoryButtons();
      refreshHistory();
    });
  });
updateHistoryButtons();
function esc(value) {
  return String(value == null ? "" : value)
    .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}
// 🎨 ログのANSIカラーを安全に色付けし、その他の制御コードは除去する
const ANSI_FG = {30: "#8b98a9", 31: "#ff7b72", 32: "#3fb950",
  33: "#d29922", 34: "#58a6ff", 35: "#bc8cff", 36: "#39c5cf",
  37: "#dbe7f3", 90: "#6e7b8b", 91: "#ffa198", 92: "#56d364",
  93: "#e3b341", 94: "#79b8ff", 95: "#d2a8ff", 96: "#56d4dd",
  97: "#f0f6fc"};
const ANSI_BG = {40: "#484f58", 41: "#8e2f28", 42: "#1f6f43",
  43: "#7a5b12", 44: "#1f4f8e", 45: "#5b3a8e", 46: "#14707a",
  47: "#8b98a9", 100: "#6e7b8b", 101: "#b5443c", 102: "#2ea043",
  103: "#bf8700", 104: "#2f81f7", 105: "#8957e5", 106: "#1b9aaa",
  107: "#dbe7f3"};
const ANSI_RE = /\\u001b(?:\\[[0-9;?]*[ -/]*[@-~]|\\][^\\u0007\\u001b]*(?:\\u0007|\\u001b\\\\)|[@-Z\\\\-_])/g;
function stripAnsi(text) {
  return String(text == null ? "" : text).replace(ANSI_RE, "");
}
function ansiHtml(text) {
  const src = String(text == null ? "" : text);
  let html = "", pos = 0, bold = false, dim = false;
  let fg = null, bg = null, match;
  const re = new RegExp(ANSI_RE.source, "g");
  function emit(chunk) {
    if (!chunk) return;
    const styles = [];
    if (fg) styles.push("color:" + fg);
    if (bg) styles.push("background:" + bg);
    if (bold) styles.push("font-weight:700");
    if (dim) styles.push("opacity:.65");
    html += styles.length
      ? '<span style="' + styles.join(";") + '">' + esc(chunk) + "</span>"
      : esc(chunk);
  }
  while ((match = re.exec(src)) !== null) {
    emit(src.slice(pos, match.index));
    pos = match.index + match[0].length;
    const sgr = /^\\u001b\\[([0-9;]*)m$/.exec(match[0]);
    if (!sgr) continue;
    const codes = sgr[1] === "" ? [0]
      : sgr[1].split(";").map(function (n) { return Number(n) || 0; });
    for (let i = 0; i < codes.length; i += 1) {
      const code = codes[i];
      if (code === 0) { bold = false; dim = false; fg = null; bg = null; }
      else if (code === 1) bold = true;
      else if (code === 2) dim = true;
      else if (code === 22) { bold = false; dim = false; }
      else if (code === 39) fg = null;
      else if (code === 49) bg = null;
      else if (ANSI_FG[code]) fg = ANSI_FG[code];
      else if (ANSI_BG[code]) bg = ANSI_BG[code];
      else if ((code === 38 || code === 48) && codes[i + 1] === 5) i += 2;
      else if ((code === 38 || code === 48) && codes[i + 1] === 2) i += 4;
    }
  }
  emit(src.slice(pos));
  return html;
}
function pct(value) {
  return value == null ? "—" : Number(value).toFixed(1) + "%";
}
function bytes(value) {
  if (value == null) return "—";
  const units = ["B", "KiB", "MiB", "GiB", "TiB"];
  let n = Number(value), i = 0;
  while (n >= 1024 && i < units.length - 1) { n /= 1024; i += 1; }
  return n.toFixed(1) + " " + units[i];
}
function uptimeText(seconds) {
  if (seconds == null) return "—";
  const d = Math.floor(seconds / 86400);
  const h = Math.floor(seconds % 86400 / 3600);
  const m = Math.floor(seconds % 3600 / 60);
  return d + "日 " + h + "時間 " + m + "分";
}
// 📌 通信速度（bps）を人間可読にする
function bpsText(value) {
  if (value == null || !isFinite(Number(value))) return "—";
  const units = ["bps", "Kbps", "Mbps", "Gbps", "Tbps"];
  let n = Number(value), i = 0;
  while (n >= 1000 && i < units.length - 1) { n /= 1000; i += 1; }
  return (i === 0 ? String(Math.round(n)) : n.toFixed(1)) +
    " " + units[i];
}
// 🔐 公開IPだけをマスクする（私設・tailnet・localhostはそのまま）
function maskAddress(address) {
  const raw = String(address == null ? "" : address);
  if (!ipMasked || !raw) return raw;
  const slash = raw.indexOf("/");
  const ip = slash >= 0 ? raw.slice(0, slash) : raw;
  const suffix = slash >= 0 ? raw.slice(slash) : "";
  const v4 = ip.match(/^(\\d+)\\.(\\d+)\\.(\\d+)\\.(\\d+)$/);
  if (v4) {
    const a = Number(v4[1]), b = Number(v4[2]);
    const nonPublic = a === 10 || a === 127 || a === 0 ||
      (a === 172 && b >= 16 && b <= 31) ||
      (a === 192 && b === 168) ||
      (a === 169 && b === 254) ||
      (a === 100 && b >= 64 && b <= 127);
    return nonPublic ? raw : a + ".•••.•••.•••" + suffix;
  }
  if (ip.indexOf(":") >= 0) {
    const lower = ip.toLowerCase();
    const first = lower.split(":")[0];
    const nonPublic = lower === "::1" || lower === "::" ||
      lower.indexOf("fe80:") === 0 ||
      first.indexOf("fc") === 0 || first.indexOf("fd") === 0;
    return nonPublic ? raw : first + ":•••" + suffix;
  }
  return raw;
}
// 📌 種別ごとの件数を並べる
function countsByTypeText(byType) {
  if (!byType || typeof byType !== "object") return "";
  const order = ["service", "timer", "socket", "scope", "mount",
    "path", "target", "slice", "device", "automount", "swap"];
  const keys = Object.keys(byType).filter(function (key) {
    return Number(byType[key]) > 0;
  }).sort(function (a, b) {
    const ai = order.indexOf(a), bi = order.indexOf(b);
    if (ai < 0 && bi < 0) return a < b ? -1 : 1;
    if (ai < 0) return 1;
    if (bi < 0) return -1;
    return ai - bi;
  });
  return keys.map(function (key) {
    return key + " " + Number(byType[key]) + "件";
  }).join(" / ");
}
// 📌 監査・イベント時刻の表示
function eventTimeText(value) {
  if (value == null || value === "") return "—";
  let date = null;
  if (typeof value === "number") {
    date = new Date(value < 100000000000 ? value * 1000 : value);
  } else {
    const parsed = Date.parse(String(value));
    if (!isNaN(parsed)) date = new Date(parsed);
  }
  if (!date || isNaN(date.getTime())) return String(value);
  return date.toLocaleString([], {month: "numeric", day: "numeric",
    hour: "2-digit", minute: "2-digit", second: "2-digit"});
}
async function api(path, options) {
  const res = await fetch(path, options || {});
  if (res.status === 401) { location.href = "/login"; throw new Error("unauthorized"); }
  if (!res.ok) throw new Error("HTTP " + res.status);
  return res.json();
}
function metricLevel(percent, warnAt, ngAt) {
  if (percent == null) return "level-none";
  if (percent >= (ngAt || 90)) return "level-ng";
  if (percent >= (warnAt || 75)) return "level-warn";
  return "";
}
function metricCard(label, value, sub, percent, small, warnAt, ngAt,
    extraClass) {
  const width = percent == null ? 0 : Math.max(0, Math.min(100, percent));
  const level = metricLevel(percent, warnAt, ngAt);
  const sparkKey = {"CPU": "cpu", "メモリ": "memory",
    "ディスク /": "disk"}[label] || "";
  return '<div class="card metric ' + level +
    (extraClass ? " " + extraClass : "") + '"><div class="label">' +
    esc(label) + '</div><div class="value' + (small ? " small" : "") +
    '">' + esc(value) + '</div><div class="sub">' +
    esc(sub || "") + "</div>" +
    (sparkKey ? '<canvas class="spark" data-spark="' + sparkKey +
      '" width="320" height="60" aria-hidden="true"></canvas>' : "") +
    '<div class="bar" role="progressbar" ' +
    'aria-label="' + esc(label) + '" aria-valuemin="0" ' +
    'aria-valuemax="100" aria-valuenow="' + Math.round(width) +
    '"><i style="width:' + width + '%"></i></div></div>';
}
// 🌊 ネットワーク（速度表示・無通信の仮想IFは非表示・loは集約側）
function networkCard(network) {
  const all = network || [];
  const isLoopback = function (n) {
    return n.loopback || n.name === "lo";
  };
  const hasTraffic = function (n) {
    return Number(n.rx_bytes || 0) > 0 ||
      Number(n.tx_bytes || 0) > 0 ||
      Number(n.rx_bps || 0) > 0 || Number(n.tx_bps || 0) > 0;
  };
  const ifaces = all.filter(function (n) {
    return !isLoopback(n) && !(n.virtual && !hasTraffic(n));
  });
  const loopbacks = all.filter(isLoopback);
  const primary = ifaces.filter(function (n) { return !n.virtual; });
  const virtual = ifaces.filter(function (n) { return n.virtual; });
  const shown = (primary.length ? primary : virtual).slice(0, 3);
  const rest = ifaces.filter(function (n) {
    return shown.indexOf(n) < 0;
  }).concat(loopbacks);
  const line = function (n) {
    return "受信 " + bpsText(n.rx_bps) + " / 送信 " +
      bpsText(n.tx_bps) + "（累計 受信 " + bytes(n.rx_bytes) +
      " / 送信 " + bytes(n.tx_bytes) + "）";
  };
  let sub = shown.length ? "<div>" + line(shown[0]) + "</div>" : "";
  sub += shown.slice(1).map(function (n) {
    return '<div class="net-row"><span class="ifname">' + esc(n.name) +
      "</span><span>" + line(n) + "</span></div>";
  }).join("");
  if (rest.length) {
    const rx = rest.reduce(function (a, n) {
      return a + Number(n.rx_bytes || 0);
    }, 0);
    const tx = rest.reduce(function (a, n) {
      return a + Number(n.tx_bytes || 0);
    }, 0);
    const rxBps = rest.reduce(function (a, n) {
      return a + Number(n.rx_bps || 0);
    }, 0);
    const txBps = rest.reduce(function (a, n) {
      return a + Number(n.tx_bps || 0);
    }, 0);
    sub += '<details class="net"><summary>その他 ' + rest.length +
      " IF（仮想・lo含む）受信 " + bpsText(rxBps) + " / 送信 " +
      bpsText(txBps) + "（累計 受信 " + bytes(rx) + " / 送信 " +
      bytes(tx) + "）</summary>" + rest.map(function (n) {
        return '<div class="net-row"><span class="ifname">' +
          esc(n.name) + "</span><span>" + line(n) + "</span></div>";
      }).join("") + "</details>";
  }
  return '<div class="card metric wide level-none"><div class="label">' +
    'ネットワーク（通信速度）</div><div class="value small">' +
    esc(shown.length ? shown[0].name : "—") +
    '</div><div class="sub">' + (sub || "通信速度") + "</div></div>";
}
function overviewItem(label, valueHtml) {
  return '<div class="row-item"><dt>' + esc(label) + "</dt><dd>" +
    valueHtml + "</dd></div>";
}
function featureChip(label, enabled) {
  return '<span class="badge ' + (enabled ? "ok" : "plain") + '">' +
    esc(label) + (enabled ? " 有効" : " 無効") + "</span>";
}
function renderOverview(o) {
  lastOverview = o || null;
  const box = document.getElementById("overview");
  if (!o) {
    box.innerHTML = '<p class="empty">概要を取得できませんでした。</p>';
    return;
  }
  const os = o.os || {};
  const osName = os.pretty_name || os.name || "不明";
  const cpu = o.cpu || {};
  const disk = o.disk || {};
  const boot = o.boot_time
    ? new Date(o.boot_time * 1000).toLocaleString([], {
        month: "numeric", day: "numeric",
        hour: "2-digit", minute: "2-digit"}) : "—";
  const nowText = o.now
    ? new Date(o.now).toLocaleString([], {
        month: "numeric", day: "numeric",
        hour: "2-digit", minute: "2-digit", second: "2-digit"})
    : "—";
  const virt = o.virtualization == null ? "不明" :
    (o.virtualization === "none" ? "物理（仮想化なし）"
      : o.virtualization);
  let system = "";
  system += overviewItem("ホスト名", esc(o.hostname || "—"));
  system += overviewItem("OS", esc(osName));
  system += overviewItem("カーネル",
    '<span class="mono">' + esc(o.kernel || "—") + "</span>");
  system += overviewItem("アーキテクチャ", esc(o.arch || "—"));
  system += overviewItem("仮想化", esc(virt));
  system += overviewItem("稼働時間", esc(uptimeText(o.uptime_seconds)) +
    '<span class="sub">起動 ' + esc(boot) + "</span>");
  system += overviewItem("現在時刻", esc(nowText) +
    '<span class="sub">' + esc(o.timezone || "") + "</span>");
  let hardware = "";
  hardware += overviewItem("CPU",
    esc(cpu.model || "不明") +
    '<span class="sub">' + esc(cpu.cores || "—") + " コア</span>");
  hardware += overviewItem("メモリ総量", bytes(o.memory_total));
  hardware += overviewItem("ディスク /",
    disk.total ? bytes(disk.free) + " 空き" +
      '<span class="sub">総量 ' + bytes(disk.total) + " / 使用率 " +
      pct(disk.percent) + "</span>" : "—");
  const updates = o.updates || {};
  hardware += overviewItem("パッケージ更新",
    updates.available_count == null ? "—" :
      (updates.available_count === 0
        ? '<span class="badge ok">最新</span>'
        : '<span class="badge warn">' + esc(updates.available_count) +
          " 件</span>"));
  hardware += overviewItem("再起動要否",
    updates.reboot_required
      ? '<span class="badge warn">再起動が必要</span>'
      : '<span class="badge ok">不要</span>');
  let network = "";
  const ifaces = o.interfaces || [];
  if (ifaces.length) {
    ifaces.slice(0, 4).forEach(function (n) {
      network += overviewItem(n.name,
        '<span class="mono">' +
        esc((n.addresses || []).map(maskAddress).join(", ") ||
          "アドレスなし") +
        "</span>");
    });
    if (ifaces.length > 4) {
      network += overviewItem("その他",
        esc(ifaces.length - 4) + " IF");
    }
  } else {
    network += overviewItem("IP アドレス", "取得できませんでした");
  }
  if (o.virtual_interface_count) {
    network += overviewItem("仮想 IF",
      esc(o.virtual_interface_count) + " 件（集約）");
  }
  const systemd = o.systemd || {};
  const failedByType = countsByTypeText(systemd.failed_units_by_type);
  const unitsByType = countsByTypeText(systemd.by_type);
  network += overviewItem("systemd",
    systemd.available
      ? esc(systemd.running_units) + " 稼働 / " +
        esc(systemd.total_units) + " ユニット" +
        (unitsByType
          ? '<span class="sub">' + esc(unitsByType) + "</span>" : "") +
        (systemd.failed_units
          ? '<span class="sub ng">failed ' +
            esc(systemd.failed_units) + " 件" +
            (failedByType ? "（" + esc(failedByType) + "）" : "") +
            "</span>" : "")
      : "取得不可");
  const docker = o.docker || {};
  let dockerText;
  if (!docker.enabled) {
    dockerText = "無効" + (docker.present === false
      ? '<span class="sub">Docker 未導入</span>'
      : docker.present ? '<span class="sub">Docker 導入済み</span>' : "");
  } else if (!docker.available) {
    dockerText = '<span class="badge ng">接続不可</span>';
  } else {
    dockerText = esc(docker.containers_running) + " 稼働 / " +
      esc(docker.containers_total) + " コンテナ" +
      (docker.version
        ? '<span class="sub">Docker ' + esc(docker.version) +
          "</span>" : "");
  }
  network += overviewItem("Docker", dockerText);
  const guard = o.guard || {};
  let guardText;
  if (!guard.configured) {
    guardText = "未連携";
  } else if (!guard.available) {
    guardText = '<span class="badge warn">状態なし</span>';
  } else {
    guardText = esc(guard.ok) + " / " + esc(guard.total) + " ok" +
      (guard.down ? '<span class="sub ng">障害 ' + esc(guard.down) +
        " 件</span>" : guard.failing
        ? '<span class="sub warn">失敗中 ' + esc(guard.failing) +
          " 件</span>" : "") +
      (guard.stale ? '<span class="sub warn">状態が古い可能性</span>'
        : "");
  }
  const peers = o.peers || {};
  const versions = o.versions || {};
  const features = o.features || {};
  let status = "";
  status += overviewItem("ServerGuard", guardText);
  status += overviewItem("ピア",
    peers.configured
      ? (peers.ok == null ? esc(peers.configured) + " 台設定"
        : esc(peers.ok) + " / " + esc(peers.configured) + " 台正常")
      : "未設定");
  status += overviewItem("バージョン",
    "Portal " + esc(versions.portal || "—") +
    '<span class="sub">Guard ' +
    esc(versions.guard || "不明（旧版の可能性）") + "</span>");
  status += '<div class="row-item"><dt>有効機能</dt><dd>' +
    '<span class="feature-chips">' +
    featureChip("ターミナル", features.terminal) +
    featureChip("ファイル", features.files) +
    featureChip("書込", features.files_write) +
    featureChip("Docker", features.docker) +
    featureChip("Docker操作", features.docker_actions) +
    featureChip("電源", features.power) +
    featureChip("シャットダウン", features.power_shutdown) +
    "</span></dd></div>";
  // 📦 apt更新・再起動対象パッケージ（折りたたみ）
  const packages = updates.packages || [];
  const rebootPackages = updates.reboot_packages || [];
  let packagesHtml = "";
  if (packages.length || rebootPackages.length) {
    packagesHtml = '<details class="packages"><summary>' +
      "更新パッケージ一覧（" + packages.length + " 件）" +
      (rebootPackages.length
        ? "・再起動対象 " + rebootPackages.length + " 件" : "") +
      "</summary>";
    if (packages.length) {
      packagesHtml += "<ul>" + packages.map(function (pkg) {
        const name = typeof pkg === "string" ? pkg : pkg.name;
        const version = typeof pkg === "string" ? "" : pkg.version;
        return "<li><code>" + esc(name || "—") + "</code>" +
          (version ? " " + esc(version) : "") + "</li>";
      }).join("") + "</ul>";
    }
    if (rebootPackages.length) {
      packagesHtml += '<p class="warn">再起動対象: ' +
        rebootPackages.map(function (pkg) {
          return esc(typeof pkg === "string" ? pkg : pkg.name);
        }).join(", ") + "</p>";
    }
    packagesHtml += "</details>";
  }
  const heroStat = function (label, value, sub, cls) {
    return '<div class="hero-stat ' + (cls || "") +
      '"><span class="k">' + esc(label) + '</span><span class="v">' +
      value + '</span><span class="s">' + esc(sub || "") +
      "</span></div>";
  };
  const guardCls = !guard.configured || !guard.available ? "warn"
    : (guard.down || guard.failing ? "ng" : "ok");
  const dockerCls = !docker.enabled ? "" :
    (!docker.available ? "ng" : "ok");
  const updateCls = updates.reboot_required ? "warn" :
    (updates.available_count ? "warn" : "ok");
  const hero = '<div class="overview-hero">' +
    '<div class="hero-main"><div class="hero-kicker">' +
    "Operations overview</div>" +
    '<div class="hero-host">' + esc(o.hostname || "—") + "</div>" +
    '<div class="hero-meta">' + esc(osName) + " / 稼働 " +
    esc(uptimeText(o.uptime_seconds)) + "</div></div>" +
    heroStat("ServerGuard",
      guard.configured && guard.available
        ? esc(guard.ok) + " / " + esc(guard.total) : "—",
      guard.configured ? "自己監視チェック" : "未連携", guardCls) +
    heroStat("Docker",
      docker.enabled && docker.available
        ? esc(docker.containers_running) + " / " +
          esc(docker.containers_total) : "—",
      docker.enabled ? "稼働中 / 全コンテナ" : "機能は無効",
      dockerCls) +
    heroStat("systemd",
      systemd.available ? esc(systemd.running_units) + " 稼働" : "—",
      systemd.failed_units ? "failed " + systemd.failed_units + " 件"
        : "failed なし",
      systemd.failed_units ? "ng" : "ok") +
    heroStat("更新",
      updates.available_count == null ? "—"
        : esc(updates.available_count) + " 件",
      updates.reboot_required ? "再起動が必要" : "再起動は不要",
      updateCls) + "</div>";
  box.innerHTML = hero + '<div class="overview-grid">' +
    '<div class="overview-group"><h3>システム</h3><dl>' + system +
    "</dl></div>" +
    '<div class="overview-group"><h3>ハードウェア・更新</h3><dl>' +
    hardware + "</dl></div>" +
    '<div class="overview-group"><h3>ネットワーク・基盤</h3><dl>' +
    network + "</dl></div>" +
    '<div class="overview-group"><h3>状態集計</h3><dl>' + status +
    "</dl></div></div>" + packagesHtml;
}
function renderMetrics(m) {
  document.title = "ServerPortal — " + (m.hostname || "");
  document.getElementById("hostname").textContent =
    m.hostname || "ホスト名不明";
  const load = (m.load || []).map(function (v) {
    return v == null ? "—" : Number(v).toFixed(2);
  }).join(" / ");
  const stats = lastHistoryStats || {};
  const memoryWarn = Boolean(stats.memory_warn) ||
    (m.memory.percent != null && m.memory.percent >= 80);
  const swapRising = Boolean(stats.swap_rising);
  document.getElementById("metrics").innerHTML =
    metricCard("CPU", pct(m.cpu_percent), (m.cpu_count || "—") + " コア", m.cpu_percent) +
    metricCard("メモリ", pct(m.memory.percent),
      bytes(m.memory.used) + " / " + bytes(m.memory.total) +
      (memoryWarn ? "（80%警告）" : ""), m.memory.percent,
      false, 80, 90, memoryWarn ? "alert-card level-warn" : "") +
    metricCard("swap", pct(m.swap.percent),
      bytes(m.swap.used) + " / " + bytes(m.swap.total) +
      (swapRising ? "（増加傾向）" : ""), m.swap.percent,
      false, 70, 90, swapRising ? "alert-card level-warn" : "") +
    metricCard("ディスク /", m.disk ? pct(m.disk.percent) : "—",
      m.disk ? bytes(m.disk.used) + " / " + bytes(m.disk.total) : "",
      m.disk ? m.disk.percent : null) +
    metricCard("inode /", m.inode ? pct(m.inode.percent) : "—", "",
      m.inode ? m.inode.percent : null) +
    metricCard("load average", load, "1分 / 5分 / 15分", null, true) +
    metricCard("稼働時間", uptimeText(m.uptime_seconds), "", null, true) +
    networkCard(m.network);
  drawSparklines();
}
function drawChart(samples) {
  lastSamples = samples || [];
  const canvas = document.getElementById("chart");
  if (!canvas) return;
  const ctx = canvas.getContext("2d");
  const styles = getComputedStyle(document.documentElement);
  const grid = styles.getPropertyValue("--line").trim() || "#d8e1ea";
  const faint = styles.getPropertyValue("--faint").trim() || "#7d92a8";
  const w = canvas.width, h = canvas.height;
  const padL = 64, padR = 16, padT = 14, padB = 34;
  const plotW = w - padL - padR, plotH = h - padT - padB;
  ctx.clearRect(0, 0, w, h);
  ctx.font = "19px sans-serif";
  [0, 50, 100].forEach(function (v) {
    const y = padT + (1 - v / 100) * plotH;
    ctx.strokeStyle = grid; ctx.lineWidth = 1;
    ctx.beginPath(); ctx.moveTo(padL, y); ctx.lineTo(w - padR, y);
    ctx.stroke();
    ctx.fillStyle = faint;
    ctx.fillText(v + "%", 6, y + 6);
  });
  if (!lastSamples.length) {
    ctx.fillStyle = faint;
    ctx.fillText("履歴データがまだありません", padL + 16, h / 2);
    return;
  }
  const series = [["cpu", "--chart-cpu"], ["memory", "--chart-memory"],
    ["disk", "--chart-disk"]];
  const t0 = lastSamples[0].ts;
  const t1 = lastSamples[lastSamples.length - 1].ts;
  const xOf = function (ts) {
    return padL + (t1 === t0 ? plotW : (ts - t0) / (t1 - t0) * plotW);
  };
  const yOf = function (v) {
    return padT + (1 - Math.max(0, Math.min(100, v)) / 100) * plotH;
  };
  // ⚠️ 80% 警告ライン
  ctx.save();
  ctx.strokeStyle = styles.getPropertyValue("--warn").trim() ||
    "#96600a";
  ctx.setLineDash([7, 7]); ctx.lineWidth = 1.6;
  ctx.beginPath();
  ctx.moveTo(padL, yOf(80)); ctx.lineTo(w - padR, yOf(80));
  ctx.stroke();
  ctx.fillStyle = styles.getPropertyValue("--warn").trim() ||
    "#96600a";
  ctx.fillText("80%", w - padR - 42, yOf(80) - 8);
  ctx.restore();
  series.forEach(function (pair) {
    const color = styles.getPropertyValue(pair[1]).trim() || "#1668b4";
    const points = [];
    lastSamples.forEach(function (sample) {
      if (sample[pair[0]] != null) {
        points.push([xOf(sample.ts), yOf(sample[pair[0]])]);
      }
    });
    if (!points.length) return;
    ctx.beginPath();
    points.forEach(function (pt, idx) {
      if (idx === 0) ctx.moveTo(pt[0], pt[1]);
      else ctx.lineTo(pt[0], pt[1]);
    });
    ctx.strokeStyle = color; ctx.lineWidth = 2.6;
    ctx.lineJoin = "round"; ctx.stroke();
    ctx.lineTo(points[points.length - 1][0], padT + plotH);
    ctx.lineTo(points[0][0], padT + plotH);
    ctx.closePath();
    ctx.globalAlpha = 0.10; ctx.fillStyle = color; ctx.fill();
    ctx.globalAlpha = 1;
    const last = points[points.length - 1];
    ctx.beginPath(); ctx.arc(last[0], last[1], 4.5, 0, Math.PI * 2);
    ctx.fillStyle = color; ctx.fill();
  });
  ctx.fillStyle = faint;
  const fmt = function (ts) {
    return new Date(ts * 1000).toLocaleString([], {
      month: "numeric", day: "numeric",
      hour: "2-digit", minute: "2-digit"});
  };
  drawSparklines();
  ctx.fillText(fmt(t0), padL, h - 8);
  const endText = fmt(t1);
  ctx.fillText(endText, w - padR - ctx.measureText(endText).width, h - 8);
}
// 📈 メトリクスカードのスパークライン
function drawSparklines() {
  const styles = getComputedStyle(document.documentElement);
  const colors = {cpu: "--chart-cpu", memory: "--chart-memory",
    disk: "--chart-disk"};
  document.querySelectorAll("canvas[data-spark]").forEach(
    function (canvas) {
      const key = canvas.dataset.spark;
      const values = (lastSamples || []).map(function (sample) {
        return sample[key];
      }).filter(function (v) { return v != null; });
      const ctx = canvas.getContext("2d");
      const w = canvas.width, h = canvas.height;
      ctx.clearRect(0, 0, w, h);
      if (values.length < 2) return;
      const color = styles.getPropertyValue(colors[key]).trim() ||
        "#4f46e5";
      ctx.beginPath();
      values.forEach(function (value, index) {
        const x = index / (values.length - 1) * (w - 8) + 4;
        const y = h - 5 - Math.max(0, Math.min(100, value)) /
          100 * (h - 10);
        if (index === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
      });
      ctx.strokeStyle = color; ctx.lineWidth = 3;
      ctx.lineJoin = "round"; ctx.lineCap = "round"; ctx.stroke();
      ctx.lineTo(w - 4, h - 2); ctx.lineTo(4, h - 2);
      ctx.closePath(); ctx.globalAlpha = 0.12;
      ctx.fillStyle = color; ctx.fill(); ctx.globalAlpha = 1;
    });
}
// 📌 履歴統計（メモリ警告・swap増加傾向）
function renderHistory(history) {
  const stats = (history && history.stats) || {};
  lastHistoryStats = stats;
  drawChart((history && history.samples) || []);
  const box = document.getElementById("history-stats");
  const label = historyHours === 24 ? "24時間" :
    (historyHours === 168 ? "7日" : "30日");
  let html = esc(label) + "の集計: メモリ平均 " +
    pct(stats.memory_avg) + " / 最大 " + pct(stats.memory_max);
  if (stats.swap_delta != null) {
    html += " / swap増減 " +
      (stats.swap_delta > 0 ? "+" : "") + pct(stats.swap_delta);
  }
  if (stats.memory_warn) {
    html += ' <span class="warn">' + esc(label) +
      '最大が80%超</span>';
  }
  if (stats.swap_rising) {
    html += ' <span class="warn">swap増加傾向</span>';
  }
  box.innerHTML = html;
}
async function refreshHistory() {
  try {
    const history = await api(
      "/api/v1/history?hours=" + historyHours);
    renderHistory(history);
  } catch (e) {
    document.getElementById("history-stats").textContent =
      "履歴を取得できませんでした。";
  }
}
// 📌 サービス一覧（意図的停止は分けて表示）
function renderServices(data) {
  allowActions = Boolean(data.allow_actions);
  const box = document.getElementById("services");
  const services = data.services || [];
  const serviceGridHtml = function (list) {
    let html = '<div class="service-grid">';
    list.forEach(function (s) {
      const intentional = s.expected === "stopped";
      const notOk = s.ok === false;
      const cls = notOk ? "ng" :
        (s.active_state === "active" ? "ok" :
          (intentional ? "plain" :
            (s.active_state === "failed" ? "ng" : "warn")));
      const stateLabel = intentional && !notOk
        ? "意図的停止"
        : s.active_state + " " + (s.sub_state || "");
      html += '<article class="service-item' +
        (notOk ? " abnormal" : "") +
        (intentional ? " intentional" : "") + '">' +
        '<div class="service-main"><div class="service-name">' +
        esc(s.unit) +
        (s.label ? '<span class="service-label">' + esc(s.label) +
          "</span>" : "") +
        '</div><span class="badge ' + cls + '">' +
        esc(stateLabel) + "</span></div>";
      if (s.description || s.runtime === "container" || notOk) {
        html += '<div class="service-meta">';
        if (notOk) html += '<span class="badge ng">要確認</span>';
        if (s.runtime === "container") {
          html += '<span class="runtime-badge container">Docker' +
            (s.container && s.container.name
              ? " " + esc(s.container.name) : "") + "</span>";
        }
        html += "</div>";
      }
      if (s.description) {
        html += '<div class="service-desc" title="' +
          esc(s.description) + '">' + esc(s.description) + "</div>";
      }
      html += '<div class="service-actions">' +
        '<button class="sub" data-log="' + esc(s.unit) +
        '" type="button">ログ</button>';
      if (allowActions) {
        const active = s.active_state === "active";
        ["start", "stop", "restart"].forEach(function (action) {
          const disabled = intentional ||
            (action === "start" && active) ||
            (action !== "start" && !active);
          html += '<button data-unit="' + esc(s.unit) + '" data-action="' +
            action + '" type="button"' +
            (action === "stop" ? ' class="danger sub"' : ' class="sub"') +
            (disabled ? " disabled" : "") + ">" +
            action + "</button>";
        });
      }
      html += "</div></article>";
    });
    return html + "</div>";
  };
  if (!services.length) {
    box.innerHTML = '<p class="empty">設定済みサービスはありません。' +
      '設定ファイルの services にユニット名を追加すると表示されます。</p>';
  } else {
    const normal = services.filter(function (s) {
      return s.expected !== "stopped";
    });
    const stopped = services.filter(function (s) {
      return s.expected === "stopped";
    });
    const abnormalCount = normal.filter(function (s) {
      return s.ok === false;
    }).length;
    let html = '<div class="service-summary">' +
      '<span class="badge plain">対象 ' + services.length + " 件</span>" +
      '<span class="badge ' + (abnormalCount ? "ng" : "ok") +
      '">異常 ' + abnormalCount + " 件</span>" +
      '<span class="badge plain">意図的停止 ' + stopped.length +
      " 件</span></div>";
    html += normal.length ? serviceGridHtml(normal) :
      '<p class="empty">稼働予定のサービスはありません。</p>';
    if (stopped.length) {
      html += '<details class="compact-details"><summary>意図的停止 ' +
        stopped.length + " 件を表示</summary>" +
        serviceGridHtml(stopped) + "</details>";
    }
    box.innerHTML = html;
  }
  const failed = data.failed_units || [];
  const failedByType = countsByTypeText(data.failed_units_by_type);
  document.getElementById("failed").innerHTML = failed.length ?
    '<p class="state-box ng" style="margin-top:.8rem">failed units: ' +
      esc(failed.join(", ")) +
      (failedByType ? "（" + esc(failedByType) + "）" : "") + "</p>" :
    '<p class="muted" style="margin-top:.8rem">' +
      "failed units はありません" +
      (failedByType ? "（" + esc(failedByType) + "）" : "") + "。</p>";
  box.querySelectorAll("[data-log]").forEach(function (btn) {
    btn.addEventListener("click", function () { showLogs(btn.dataset.log); });
  });
  box.querySelectorAll("[data-action]").forEach(function (btn) {
    btn.addEventListener("click", function () {
      doAction(btn.dataset.unit, btn.dataset.action);
    });
  });
}
async function showLogs(unit) {
  const pre = document.getElementById("logs");
  pre.hidden = false; pre.textContent = "読み込み中…";
  try {
    const data = await api("/api/v1/services/" +
      encodeURIComponent(unit) + "/logs?lines=100");
    pre.innerHTML = ansiHtml(data.lines.join("\\n")) || "（ログなし）";
  } catch (e) { pre.textContent = "ログを取得できませんでした。"; }
}
async function doAction(unit, action) {
  if (!confirm(unit + " を " + action + " します。よろしいですか？")) return;
  try {
    const data = await apiJsonWithReauth("/api/v1/services/" +
      encodeURIComponent(unit) + "/action",
      {action: action, confirm: true});
    showToast(data.message || "実行しました", "ok");
    refresh();
  } catch (e) {
    showToast("操作に失敗しました: " + (e.message || e), "ng");
  }
}
function renderGuard(guard) {
  const box = document.getElementById("guard");
  if (!guard || !guard.configured) {
    box.innerHTML = '<p class="empty">ServerGuard 連携は未設定です。' +
      '設定ファイルに guard_state_dir を追加すると表示されます。</p>';
    return;
  }
  if (!guard.available) {
    box.innerHTML = '<p class="state-box warn">Guard 状態ファイルがまだありません' +
      (guard.error ? "（" + esc(guard.error) + "）" : "") +
      '。Guard が実行されているか確認してください。</p>';
    return;
  }
  let html = '<p class="' + (guard.stale ? "warn" : "muted") +
    '">最終更新: ' + esc(guard.updated_at || "—") +
    (guard.stale ? "（古い可能性があります。Guard の timer を確認）" : "") +
    "</p>";
  const names = Object.keys(guard.checks || {}).sort();
  const okNames = names.filter(function (name) {
    return guard.checks[name].status === "ok";
  });
  const ngNames = names.filter(function (name) {
    return guard.checks[name].status !== "ok";
  });
  const guardTable = function (list) {
    let table = '<div class="scroll"><table><thead><tr><th scope=col>チェック</th>' +
      '<th scope=col>状態</th><th scope=col>詳細</th></tr></thead><tbody>';
    list.forEach(function (name) {
      const c = guard.checks[name];
      const cls = c.status === "ok" ? "ok" :
        (c.status === "down" ? "ng" : "warn");
      table += '<tr><td class="mono">' + esc(name) +
        '</td><td><span class="badge ' + cls + '">' + esc(c.status) +
        '</span></td><td>' + esc(c.detail || "") + "</td></tr>";
    });
    return table + "</tbody></table></div>";
  };
  if (ngNames.length) html += guardTable(ngNames);
  if (okNames.length) {
    html += '<details class="compact-details"><summary>ok のチェック ' + okNames.length +
      " 件を表示</summary>" + guardTable(okNames) + "</details>";
  }
  if (!names.length) {
    html += '<p class="empty">チェックはありません。</p>';
  }
  const events = (guard.events || []).slice(-20).reverse();
  const eventTable = function (list) {
    let table = '<div class="scroll"><table><thead><tr><th scope=col>時刻</th>' +
      '<th scope=col>種別</th><th scope=col>内容</th></tr></thead><tbody>';
    list.forEach(function (e) {
      table += "<tr><td class=nowrap>" +
        esc(eventTimeText(e.time || e.ts || e.at)) +
        '</td><td class="audit-kind">' +
        esc(e.event || e.type || e.kind || "—") +
        "</td><td>" +
        esc([e.check, e.detail || e.message]
          .filter(Boolean).join(" — ")) + "</td></tr>";
    });
    return table + "</tbody></table></div>";
  };
  html += "<h3>Guardイベント履歴（新しい順）</h3>";
  if (events.length) {
    html += eventTable(events.slice(0, 5));
    if (events.length > 5) {
      html += '<details class="compact-details"><summary>残り ' +
        (events.length - 5) + " 件を表示</summary>" +
        eventTable(events.slice(5)) + "</details>";
    }
  } else {
    html += '<p class="empty">Guardイベントはまだありません。</p>';
  }
  box.innerHTML = html;
}
// 🔐 監査ログ（新しい順・全てエスケープ）
function renderAudit(data) {
  const box = document.getElementById("audit");
  const entries = (data && data.entries) || [];
  if (!entries.length) {
    box.innerHTML = '<p class="empty">監査ログはまだありません。</p>';
    return;
  }
  const auditTable = function (list) {
    let html = '<div class="scroll"><table><thead><tr><th scope=col>時刻</th>' +
      '<th scope=col>種別</th><th scope=col>内容</th></tr></thead><tbody>';
    list.forEach(function (entry) {
    const e = entry && typeof entry === "object" ? entry : {};
    const kind = e.event || e.type || e.action || e.kind || "—";
    const detail = e.detail || e.message || e.description || "";
    const extras = ["user", "actor", "ip", "result", "target",
      "unit", "path"].filter(function (key) {
        return e[key] != null && e[key] !== "";
      }).map(function (key) {
        return key + ": " + e[key];
      }).join(" / ");
    const fallback = detail || extras ? "" :
      Object.keys(e).filter(function (key) {
        return ["time", "ts", "at", "created_at", "event", "type",
          "action", "kind"].indexOf(key) < 0;
      }).map(function (key) {
        const value = e[key];
        return key + ": " + (value && typeof value === "object"
          ? JSON.stringify(value) : value);
      }).join(" / ");
    html += "<tr><td class=nowrap>" +
      esc(eventTimeText(e.time || e.ts || e.at || e.created_at)) +
      '</td><td class="audit-kind">' + esc(kind) + "</td><td>" +
      esc([detail, extras, fallback].filter(Boolean).join(" — ") ||
        "—") + "</td></tr>";
    });
    return html + "</tbody></table></div>";
  };
  let html = auditTable(entries.slice(0, 10));
  if (entries.length > 10) {
    html += '<details class="compact-details"><summary>残り ' +
      (entries.length - 10) + " 件を表示</summary>" +
      auditTable(entries.slice(10)) + "</details>";
  }
  box.innerHTML = html;
}
// 📌 更新確認（新しい版はバッジ＋リンク、未設定・失敗は控えめ）
function renderUpdateCheck(data) {
  const box = document.getElementById("update-check");
  if (!data || !data.configured) {
    box.textContent = "更新確認は未設定です。";
    return;
  }
  if (data.error) {
    box.textContent = "更新確認に失敗しました（" + data.error + "）。";
    return;
  }
  if (data.available) {
    let link = "";
    try {
      const url = new URL(String(data.url || ""));
      if (url.protocol === "https:" || url.protocol === "http:") {
        link = ' <a href="' + esc(url.href) +
          '" target="_blank" rel="noopener noreferrer">リリースを見る</a>';
      }
    } catch (e) { /* 💡 不正なURLはリンクにしない */ }
    box.innerHTML = '<span class="badge warn">新しい版があります</span> ' +
      esc(data.current || "—") + " → " + esc(data.latest || "—") + link;
    return;
  }
  box.textContent = "最新版です（" + (data.current || "—") + "）。";
}
// 🔐 HTTPSでない場合の控えめな注意
function renderSecurityNote(summary) {
  const box = document.getElementById("security-note");
  const security = (summary && summary.security) || {};
  if (security.https === false) {
    box.hidden = false;
    box.textContent = "注意: HTTPS 接続ではありません。" +
      "信頼できるネットワーク（tailnet等）からのみ利用してください" +
      (security.cookie_secure === false
        ? "（Cookie の Secure 属性も無効です）" : "") + "。";
  } else {
    box.hidden = true;
    box.textContent = "";
  }
}
function renderPeers(peers) {
  const box = document.getElementById("peers");
  if (!peers || !peers.length) {
    box.innerHTML = '<p class="empty">ピアは未設定です。' +
      '設定ファイルに [[peers]] を追加すると他ホストを集約表示します。</p>';
    return;
  }
  let html = '<div class="scroll"><table><thead><tr><th scope=col>ピア</th>' +
    '<th scope=col>状態</th><th scope=col>OS</th><th scope=col>稼働時間</th>' +
    '<th scope=col class=num>CPU</th><th scope=col class=num>メモリ</th><th scope=col class=num>ディスク</th></tr></thead><tbody>';
  peers.forEach(function (p) {
    if (!p.ok) {
      html += "<tr><td>" + esc(p.name) +
        '</td><td><span class="badge ng">取得失敗</span> ' +
        '<span class="muted">' + esc(p.error || "") +
        '</span></td><td>—</td><td>—</td><td class="num">—</td>' +
        '<td class="num">—</td><td class="num">—</td></tr>';
      return;
    }
    const m = p.summary.metrics || {};
    const ov = p.summary.overview || {};
    const osName = ov.os
      ? (ov.os.pretty_name || ov.os.name || "—") : "—";
    html += "<tr><td>" + esc(p.name) + "（" + esc(m.hostname || "") +
      '）</td><td><span class="badge ok">正常</span>' +
      (p.elapsed_ms != null
        ? ' <span class="muted">' + esc(p.elapsed_ms) + "ms</span>" : "") +
      '</td><td class="desc" title="' + esc(osName) + '">' +
      esc(osName) + '</td><td class="nowrap">' +
      esc(uptimeText(m.uptime_seconds)) +
      '</td><td class="num">' + pct(m.cpu_percent) +
      '</td><td class="num">' + pct(m.memory ? m.memory.percent : null) +
      '</td><td class="num">' +
      pct(m.disk ? m.disk.percent : null) + "</td></tr>";
  });
  box.innerHTML = html + "</tbody></table></div>";
}
function renderProcesses(processes) {
  const list = processes || [];
  const processTable = function (items) {
    let html = "<table><thead><tr><th scope=col class=num>PID</th><th scope=col>名前</th><th scope=col class=num>メモリ</th>" +
      "<th scope=col>ユニット</th><th scope=col>コマンド</th></tr></thead><tbody>";
    items.forEach(function (p) {
      html += '<tr><td class="num">' + esc(p.pid) +
        '</td><td class="nowrap">' + esc(p.name) +
        '</td><td class="num">' + bytes(p.rss_bytes) +
        '</td><td class="mono">' + esc(p.unit || "—") +
        '</td><td class="cmd" title="' + esc(p.command) + '">' +
        esc(p.command) + "</td></tr>";
    });
    return html + "</tbody></table>";
  };
  let html = processTable(list.slice(0, 8));
  if (list.length > 8) {
    html += '<details class="compact-details"><summary>残り ' +
      (list.length - 8) + " 件を表示</summary>" +
      processTable(list.slice(8)) + "</details>";
  }
  document.getElementById("processes").innerHTML = html;
}
// 📌 待ち受けポート（範囲つきテーブル・公開は警告色）
function portScopeBadge(scope) {
  const labels = {public: ["公開", "ng"], tailnet: ["tailnet", "ok"],
    localhost: ["localhost", "plain"], private: ["私設", "warn"]};
  const pair = labels[scope] || [scope || "不明", "plain"];
  return '<span class="badge ' + pair[1] + '">' + esc(pair[0]) +
    "</span>";
}
function renderPorts(ports) {
  lastPorts = ports || [];
  const box = document.getElementById("ports");
  if (!lastPorts.length) {
    box.innerHTML =
      '<p class="empty">待ち受けポートを取得できませんでした。</p>';
    return;
  }
  const order = {public: 0, private: 1, tailnet: 2, localhost: 3};
  const sorted = lastPorts.slice().sort(function (a, b) {
    const scopeDiff = (order[a.scope] == null ? 9 : order[a.scope]) -
      (order[b.scope] == null ? 9 : order[b.scope]);
    return scopeDiff || Number(a.port || 0) - Number(b.port || 0);
  });
  const counts = {};
  sorted.forEach(function (p) {
    counts[p.scope] = (counts[p.scope] || 0) + 1;
  });
  let html = '<div class="list-summary">' +
    ["public", "private", "tailnet", "localhost"].filter(function (scope) {
      return counts[scope];
    }).map(function (scope) {
      return portScopeBadge(scope) + '<span class="badge plain">' +
        counts[scope] + " 件</span>";
    }).join("") + "</div>";
  const portTable = function (list) {
    let table = '<div class="scroll"><table><thead><tr>' +
      '<th scope=col>ポート</th><th scope=col>範囲</th>' +
      '<th scope=col>アドレス</th><th scope=col>プロセス</th>' +
      '<th scope=col>ユニット</th></tr></thead><tbody>';
    list.forEach(function (p) {
      table += '<tr><td class="mono nowrap">' + esc(p.protocol) + "/" +
        esc(p.port) + "</td><td>" + portScopeBadge(p.scope) +
        '</td><td class="mono">' + esc(maskAddress(p.address || "—")) +
        '</td><td class="nowrap">' + esc(p.process || "—") +
        (p.pid ? ' <span class="muted">(PID ' + esc(p.pid) +
          ")</span>" : "") +
        '</td><td class="mono">' + esc(p.unit || "—") + "</td></tr>";
    });
    return table + "</tbody></table></div>";
  };
  html += portTable(sorted.slice(0, 12));
  if (sorted.length > 12) {
    html += '<details class="compact-details"><summary>残り ' +
      (sorted.length - 12) + " 件を表示</summary>" +
      portTable(sorted.slice(12)) + "</details>";
  }
  box.innerHTML = html;
}
function renderBanner(summary, services, power, failures) {
  const banner = document.getElementById("banner");
  const problems = [];
  if (failures && failures.length) {
    problems.push("一部を取得できませんでした（" +
      failures.join("、") + "）");
  }
  const guard = summary.guard || {};
  Object.keys(guard.checks || {}).forEach(function (name) {
    const c = guard.checks[name];
    if (c.status === "down") problems.push("Guard 障害: " + name);
    else if (c.status === "failing") {
      problems.push("Guard 失敗中: " + name);
    }
  });
  if (guard.configured && guard.available && guard.stale) {
    problems.push("Guard 状態が古い可能性があります（timer 確認）");
  }
  if (guard.configured && !guard.available) {
    problems.push("Guard 状態ファイルがありません");
  }
  (summary.peers || []).forEach(function (p) {
    if (!p.ok) problems.push("ピア取得失敗: " + p.name);
  });
  if (services && (services.failed_units || []).length) {
    const byType = countsByTypeText(services.failed_units_by_type);
    problems.push("failed units: " + services.failed_units.join(", ") +
      (byType ? "（" + byType + "）" : ""));
  }
  if (services) {
    (services.services || []).forEach(function (s) {
      if (s.ok === false) {
        problems.push("サービス要確認: " + (s.label || s.unit));
      }
    });
  }
  const publicPorts = lastPorts.filter(function (p) {
    return p.scope === "public";
  });
  const notes = [];
  if (publicPorts.length) {
    const guardChecks = guard.checks || {};
    // 💡 チェック名は public-ports / public_ports のどちらでも拾う
    const portCheck = Object.keys(guardChecks).filter(function (name) {
      return /public[-_]ports/.test(name);
    }).map(function (name) { return guardChecks[name]; })[0];
    // 💡 IPv4/IPv6 の同一ポートは1件にまとめる（tcp6→tcp、udp6→udp）
    const uniquePorts = [];
    publicPorts.forEach(function (p) {
      const item = p.protocol.replace(/6$/, "") + "/" + p.port;
      if (uniquePorts.indexOf(item) < 0) uniquePorts.push(item);
    });
    const label = "公開ポート " + uniquePorts.length + " 件（" +
      uniquePorts.join(", ") + "）";
    if (portCheck && portCheck.status === "ok") {
      notes.push(label + "はGuardの許可リスト内です");
    } else {
      problems.push(label + "あります（許可リスト未確認）");
    }
  }
  const historyStats = lastHistoryStats || {};
  const periodLabel = historyHours === 24 ? "24時間" :
    (historyHours === 168 ? "7日" : "30日");
  const currentMemory = summary.metrics && summary.metrics.memory
    ? summary.metrics.memory.percent : null;
  if (historyStats.memory_warn) {
    problems.push("メモリは" + periodLabel + "最大 " +
      pct(historyStats.memory_max) + "（現在 " +
      pct(currentMemory) + "）で80%を超えた時点があります");
  }
  if (historyStats.swap_rising) {
    problems.push("swapは現在 " + pct(historyStats.swap_last) +
      "（" + periodLabel + "で " +
      (historyStats.swap_delta > 0 ? "+" : "") +
      pct(historyStats.swap_delta) + "）増加傾向です");
  }
  if (power && power.scheduled) {
    problems.push("電源予約中: " +
      (power.action === "shutdown" ? "シャットダウン" : "再起動") +
      " " + new Date(power.at).toLocaleString([], {
        month: "numeric", day: "numeric",
        hour: "2-digit", minute: "2-digit"}));
  }
  const overview = summary.overview || {};
  if (overview.updates && overview.updates.reboot_required) {
    problems.push("再起動が必要です（パッケージ更新後）");
  }
  const pill = document.getElementById("status-pill");
  const compact = document.querySelector(
    'nav.tabs button[aria-selected="true"]');
  const compactCls = compact && compact.dataset.tab !== "dashboard"
    ? " compact" : "";
  if (!problems.length) {
    banner.className = "banner ok" + compactCls;
    banner.textContent = "異常は検知されていません。" +
      (notes.length ? "（" + notes.join(" / ") + "）" : "");
    pill.className = "status-pill ok";
    pill.textContent = "正常";
    return;
  }
  const severe = problems.some(function (p) {
    return p.indexOf("障害") >= 0 || p.indexOf("failed") >= 0;
  });
  banner.className = "banner " + (severe ? "ng" : "warn") + compactCls;
  banner.title = problems.join(" / ");
  banner.innerHTML = "<span>注意: " + esc(problems.join(" / ")) +
    (notes.length ? "（" + esc(notes.join(" / ")) + "）" : "") +
    '</span><button type="button" class="sub banner-close" ' +
    'id="banner-close" aria-label="警告を閉じる">閉じる</button>';
  document.getElementById("banner-close").addEventListener("click",
    function () { banner.hidden = true; });
  banner.hidden = false;
  pill.className = "status-pill " + (severe ? "ng" : "warn");
  pill.textContent = severe ? "障害あり" : "注意あり";
}
let features = {terminal: {enabled: false},
  files: {enabled: false, allow_write: false, roots: []},
  docker: {enabled: false, allow_actions: false},
  power: {enabled: false, allow_shutdown: false,
    default_delay_minutes: 1, max_delay_minutes: 1440}};
let featuresRendered = false;
async function apiJson(path, payload) {
  const res = await fetch(path, {method: "POST",
    headers: {"Content-Type": "application/json",
      "X-CSRF-Token": csrfToken},
    body: JSON.stringify(payload || {})});
  if (res.status === 401) { location.href = "/login"; throw new Error("unauthorized"); }
  const data = await res.json().catch(function () { return {}; });
  if (!res.ok) {
    const error = new Error(data.message || ("HTTP " + res.status));
    error.status = res.status;
    error.code = data.error || "";
    throw error;
  }
  return data;
}
// 🔐 再認証モーダル（成功後に元の操作を1回だけ再試行）
let reauthResolve = null;
let reauthReject = null;
function requestReauth() {
  return new Promise(function (resolve, reject) {
    reauthResolve = resolve;
    reauthReject = reject;
    const input = document.getElementById("reauth-password");
    input.value = "";
    input.type = "password";
    const toggle = document.getElementById("reauth-password-toggle");
    toggle.textContent = "表示";
    toggle.setAttribute("aria-pressed", "false");
    toggle.setAttribute("aria-label", "パスワードを表示");
    document.getElementById("reauth-error").hidden = true;
    document.getElementById("reauth-modal").hidden = false;
    input.focus();
  });
}
function closeReauth(error) {
  document.getElementById("reauth-modal").hidden = true;
  document.getElementById("reauth-password").value = "";
  const resolve = reauthResolve, reject = reauthReject;
  reauthResolve = null;
  reauthReject = null;
  if (error) { if (reject) reject(error); }
  else if (resolve) resolve();
}
async function submitReauth() {
  const input = document.getElementById("reauth-password");
  const errorBox = document.getElementById("reauth-error");
  const submit = document.getElementById("reauth-submit");
  submit.disabled = true;
  try {
    await apiJson("/api/v1/reauth", {password: input.value});
    closeReauth(null);
  } catch (e) {
    errorBox.textContent = "再認証に失敗しました: " + e.message;
    errorBox.hidden = false;
    input.select();
  } finally {
    submit.disabled = false;
  }
}
async function apiJsonWithReauth(path, payload) {
  try {
    return await apiJson(path, payload);
  } catch (e) {
    if (e.status !== 403 || e.code !== "reauth_required") throw e;
    await requestReauth();
    return apiJson(path, payload);
  }
}
document.getElementById("reauth-submit")
  .addEventListener("click", submitReauth);
document.getElementById("reauth-cancel")
  .addEventListener("click", function () {
    closeReauth(new Error("再認証をキャンセルしました"));
  });
document.getElementById("reauth-password")
  .addEventListener("keydown", function (e) {
    if (e.key === "Enter") { e.preventDefault(); submitReauth(); }
  });
document.getElementById("reauth-password-toggle")
  .addEventListener("click", function () {
    const input = document.getElementById("reauth-password");
    const show = input.type === "password";
    input.type = show ? "text" : "password";
    this.textContent = show ? "隠す" : "表示";
    this.setAttribute("aria-pressed", String(show));
    this.setAttribute("aria-label",
      show ? "パスワードを隠す" : "パスワードを表示");
    input.focus();
  });
document.getElementById("reauth-modal")
  .addEventListener("click", function (e) {
    if (e.target === this) {
      closeReauth(new Error("再認証をキャンセルしました"));
    }
  });
function disabledHtml(name, section) {
  return '<div class="empty"><p><strong>' + esc(name) +
    "機能は無効です。</strong></p>" +
    "<p>設定ファイルに <code>[" +
    esc(section) + "] enabled = true</code> " +
    "を追加して Portal を再起動すると使えます" +
    "（パスワード設定必須。危険性は README / SECURITY.md 参照）。</p></div>";
}
// 🔔 トースト通知（alert の置き換え）
function showToast(message, kind) {
  const region = document.getElementById("toast-region");
  if (!region) { window.showToast(message); return; }
  const toast = document.createElement("div");
  toast.className = "toast" + (kind ? " " + kind : "");
  toast.textContent = message;
  region.appendChild(toast);
  setTimeout(function () { toast.remove(); }, 5200);
}
// ⌨️ キーボードショートカット（入力中は無効）
document.addEventListener("keydown", function (e) {
  const tag = (e.target && e.target.tagName) || "";
  if (e.metaKey || e.ctrlKey || e.altKey ||
      ["INPUT", "TEXTAREA", "SELECT"].indexOf(tag) >= 0 ||
      e.target.isContentEditable) return;
  const tabs = ["dashboard", "services", "bots", "docker", "guard",
    "processes", "ports", "audit", "terminal", "files", "power"];
  const keyIndex = "1234567890-".indexOf(e.key);
  if (keyIndex >= 0 && keyIndex < tabs.length) {
    const btn = document.querySelector(
      'nav.tabs button[data-tab="' + tabs[keyIndex] + '"]');
    if (btn) btn.click();
  } else if (e.key === "/") {
    e.preventDefault();
    const botsBtn = document.querySelector(
      'nav.tabs button[data-tab="bots"]');
    if (botsBtn) botsBtn.click();
    const search = document.getElementById("bots-search");
    if (search) search.focus();
  }
});
// 🤖 Bot 管理コンソール
let botsData = [];
let botsAllowActions = false;
let botDetailState = null;
let botLogTimer = null;
const BOT_CATEGORY_ORDER = ["nightcalm", "inner", "public", "sabanpu",
  "standalone", "atlas", "voice", "pm2", "infra", "other", "stopped"];
function botRuntime(bot) {
  if (bot.kind === "pm2") return "pm2";
  return bot.runtime || "systemd";
}
function runtimeBadge(bot) {
  const runtime = botRuntime(bot);
  const label = runtime === "container"
    ? "Docker" + (bot.container && bot.container.name
      ? " " + bot.container.name : "")
    : runtime;
  return '<span class="runtime-badge ' + esc(runtime) + '">' +
    esc(label) + "</span>";
}
function botInitial(label) {
  const text = String(label || "?").trim();
  return esc(text ? text.slice(0, 1).toUpperCase() : "?");
}
// 🤖 Bot アイコン（Portal 配信のみ。なければ頭文字の代替表示）
function botAvatar(bot) {
  const icon = bot && bot.icon;
  const url = icon && String(icon.url || "");
  if (url && url.indexOf("/api/v1/bots/") === 0 &&
      url.slice(-5) === "/icon") {
    return '<span class="bot-avatar" aria-hidden="true">' +
      '<img src="' + esc(url) + '" alt="" loading="lazy" ' +
      'referrerpolicy="no-referrer"></span>';
  }
  return '<span class="bot-avatar" aria-hidden="true">' +
    botInitial(bot && bot.label) + "</span>";
}
function botStatusBadge(bot) {
  if (!bot.ok) return '<span class="badge ng">異常</span>';
  if (bot.expected === "stopped") {
    return '<span class="badge muted-badge">停止中（意図的）</span>';
  }
  return '<span class="badge ok">稼働中</span>';
}
async function loadBots() {
  const box = document.getElementById("bots-body");
  try {
    const data = await api("/api/v1/bots");
    botsData = data.bots || [];
    botsAllowActions = !!data.allow_actions;
    renderBotList();
  } catch (e) {
    box.innerHTML = '<p class="state-box ng">Bot 一覧を取得できません' +
      "でした。</p>";
  }
}
function renderBotList() {
  const box = document.getElementById("bots-body");
  const query = (document.getElementById("bots-search").value || "")
    .toLowerCase();
  const filter = document.getElementById("bots-filter").value;
  const abnormal = botsData.filter(function (b) { return !b.ok; });
  const running = botsData.filter(function (b) {
    return b.ok && b.expected !== "stopped";
  });
  const stopped = botsData.filter(function (b) {
    return b.expected === "stopped";
  });
  const containers = botsData.filter(function (b) {
    return botRuntime(b) === "container";
  });
  const kpi = function (label, value, sub, cls) {
    return '<div class="kpi ' + (cls || "") + '"><div class="k">' +
      esc(label) + '</div><div class="v">' + esc(value) +
      '</div><div class="s">' + esc(sub || "") + "</div></div>";
  };
  document.getElementById("bots-summary").innerHTML =
    '<div class="kpi-grid">' +
    kpi("管理対象", botsData.length + " 件",
      botsAllowActions ? "操作は有効" : "操作は無効") +
    kpi("稼働中", running.length + " 件", "期待どおり稼働", "ok") +
    kpi("異常", abnormal.length + " 件",
      abnormal.length ? abnormal.map(function (b) {
        return b.label;
      }).join("、") : "異常はありません",
      abnormal.length ? "ng" : "ok") +
    kpi("コンテナ", containers.length + " 件",
      "Docker 経由で状態・ログ・操作") +
    kpi("意図的停止", stopped.length + " 件",
      "Portal から起動しません") + "</div>";
  let html = "";
  BOT_CATEGORY_ORDER.forEach(function (category) {
    const group = botsData.filter(function (b) {
      if (b.category !== category) return false;
      if (filter === "abnormal" && b.ok) return false;
      if (filter === "running" &&
          !(b.ok && b.expected !== "stopped")) return false;
      if (filter === "stopped" && b.expected !== "stopped") return false;
      if ((filter === "container" || filter === "systemd") &&
          botRuntime(b) !== filter) return false;
      const searchable = [b.label, b.id, b.category_label,
        botRuntime(b), b.container && b.container.name,
        b.container && b.container.image].filter(Boolean).join(" ");
      if (query && searchable.toLowerCase().indexOf(query) < 0) {
        return false;
      }
      return true;
    });
    if (!group.length) return;
    html += '<section class="bot-category"><div ' +
      'class="bot-category-head"><h3>' +
      esc(group[0].category_label) + '</h3><span class="count">' +
      group.length + " 件</span></div>";
    html += '<div class="scroll"><table><thead><tr><th>Bot</th>' +
      "<th>状態</th><th>実行基盤</th><th>稼働時間</th><th>再起動</th>" +
      "<th>メモリ</th><th>ユニット / コンテナ</th><th></th>" +
      "</tr></thead><tbody>";
    group.forEach(function (b) {
      html += '<tr class="' + (b.ok ? "" : "row-ng") + '"><td>' +
        '<div class="bot-cell">' + botAvatar(b) + "<span>" +
        '<span class="bot-name">' + esc(b.label) + "</span>" +
        '<div class="bot-sub">' + esc(b.category_label) +
        (b.icon && b.icon.username
          ? " / " + esc(b.icon.username) : "") +
        "</div></span></div></td><td>" + botStatusBadge(b) +
        ' <span class="muted">' + esc(b.active_state) +
        (b.sub_state ? " / " + esc(b.sub_state) : "") + "</span></td>" +
        "<td>" + runtimeBadge(b) + "</td>" +
        "<td>" + esc(uptimeText(b.uptime_seconds)) + "</td><td>" +
        esc(b.restarts == null ? "—" : b.restarts) + "</td><td>" +
        esc(bytes(b.memory_bytes)) +
        (b.cpu_percent ? '<div class="bot-sub">CPU ' +
          esc(b.cpu_percent) + "</div>" : "") +
        '</td><td><code>' + esc(b.id) + "</code>" +
        (b.container && b.container.image
          ? '<div class="bot-sub">' + esc(b.container.image) +
            "</div>" : "") +
        '</td><td><button class="sub" type="button" ' +
        'data-bot-kind="' + esc(b.kind) + '" data-bot-id="' +
        esc(b.id) + '">詳細</button></td></tr>';
    });
    html += "</tbody></table></div></section>";
  });
  box.innerHTML = html || '<p class="empty">該当する Bot がありません。</p>';
  box.querySelectorAll("[data-bot-id]").forEach(function (btn) {
    btn.addEventListener("click", function () {
      openBotDetail(btn.dataset.botKind, btn.dataset.botId);
    });
  });
}
function botDetailUrl(kind, id) {
  return kind === "pm2"
    ? "/api/v1/bots/pm2/" + encodeURIComponent(id)
    : "/api/v1/bots/" + encodeURIComponent(id);
}
async function openBotDetail(kind, id) {
  stopBotLogTimer();
  document.getElementById("panel-bots").hidden = true;
  document.getElementById("panel-bot-detail").hidden = false;
  const box = document.getElementById("bot-detail");
  box.innerHTML = '<p class="loading">読み込み中…</p>';
  try {
    const data = await api(botDetailUrl(kind, id));
    botDetailState = data;
    renderBotDetail(data);
    loadBotLogs();
  } catch (e) {
    box.innerHTML = '<p class="state-box ng">詳細を取得できません' +
      'でした。</p><button class="sub" type="button" ' +
      'id="bot-back">一覧へ戻る</button>';
    document.getElementById("bot-back")
      .addEventListener("click", closeBotDetail);
  }
}
function closeBotDetail() {
  stopBotLogTimer();
  botDetailState = null;
  document.getElementById("panel-bot-detail").hidden = true;
  document.getElementById("panel-bots").hidden = false;
  loadBots();
}
function stopBotLogTimer() {
  if (botLogTimer) { clearInterval(botLogTimer); botLogTimer = null; }
}
function detailRows(rows) {
  return '<dl class="detail-grid">' + rows.filter(Boolean).map(
    function (row) {
      return '<div class="row-item"><dt>' + esc(row[0]) +
        "</dt><dd>" + row[1] + "</dd></div>";
    }).join("") + "</dl>";
}
function renderBotDetail(data) {
  const box = document.getElementById("bot-detail");
  const d = data.detail || {};
  const isPm2 = data.kind === "pm2";
  const running = isPm2 ? d.status === "online"
    : d.active_state === "active";
  const runtimeBot = {kind: data.kind, runtime: data.runtime,
    container: data.container};
  let html = '<div class="bot-detail-hero"><div ' +
    'class="bot-detail-title">' + botAvatar(data) + "<span>" +
    "<h3>" + esc(data.label) + "</h3>" +
    '<span class="muted">' + esc(data.category_label) + " / " +
    esc(data.id) + "</span></span></div>" +
    '<div class="bot-detail-actions">' +
    botStatusBadge({ok: data.ok !== false &&
      (isPm2 ? true : data.ok),
      expected: isPm2 ? (running ? "running" : "stopped")
        : data.expected}) + runtimeBadge(runtimeBot) +
    '<button class="sub" type="button" id="bot-back">' +
    "← 一覧へ戻る</button></div></div>";
  const detailKpi = function (label, value, sub) {
    return '<div class="kpi"><div class="k">' + esc(label) +
      '</div><div class="v">' + esc(value) + '</div><div class="s">' +
      esc(sub || "") + "</div></div>";
  };
  html += '<div class="detail-kpis">' +
    detailKpi("状態", running ? "稼働中" : "停止中",
      isPm2 ? d.status : d.active_state + " / " + d.sub_state) +
    detailKpi("稼働時間", uptimeText(d.uptime_seconds),
      data.runtime === "container" ? "コンテナ起動から" : "") +
    detailKpi("メモリ", bytes(d.memory_bytes),
      data.cpu_percent ? "CPU " + data.cpu_percent : "") +
    detailKpi("再起動", d.restarts == null ? "—" : d.restarts + " 回",
      data.container && data.container.health
        ? "health: " + data.container.health : "") + "</div>";
  html += '<section class="detail-section"><h4>実行基盤</h4>';
  if (isPm2) {
    html += detailRows([
      ["プロセス名", "<code>" + esc(d.name) + "</code>"],
      ["状態", esc(d.status) + (d.pid ? "（PID " + esc(d.pid) + "）" : "")],
      ["稼働時間", esc(uptimeText(d.uptime_seconds))],
      ["再起動回数", esc(d.restarts == null ? "—" : d.restarts) +
        (d.unstable_restarts ? "（不安定再起動 " +
          esc(d.unstable_restarts) + "）" : "")],
      ["メモリ / CPU", esc(bytes(d.memory_bytes)) + " / " +
        esc(d.cpu_percent == null ? "—" : d.cpu_percent + "%")],
      ["配置パス（cwd）", "<code>" + esc(d.cwd || "—") + "</code>"],
      ["スクリプト", "<code>" + esc(d.script || "—") + "</code>"],
      ["ログ（標準出力）", "<code>" + esc(d.out_log || "—") + "</code>"],
      ["ログ（標準エラー）", "<code>" + esc(d.error_log || "—") +
        "</code>"],
      d.node_version ? ["Node", esc(d.node_version)] : null,
    ]);
  } else {
    html += detailRows([
      ["ユニット", "<code>" + esc(d.unit) + "</code>"],
      ["状態", esc(d.active_state) + " / " + esc(d.sub_state) +
        (d.main_pid ? "（PID " + esc(d.main_pid) + "）" : "")],
      ["説明", esc(d.description || "—")],
      ["稼働時間", esc(uptimeText(d.uptime_seconds))],
      ["再起動回数", esc(d.restarts == null ? "—" : d.restarts)],
      ["メモリ", esc(bytes(d.memory_bytes))],
      ["累計CPU時間", esc(d.cpu_seconds == null ? "—"
        : Number(d.cpu_seconds).toFixed(1) + " 秒")],
      ["実行ユーザー", esc(d.user || "root")],
      ["配置パス（作業dir）", "<code>" +
        esc(d.working_directory || "—") + "</code>"],
      ["実行ファイル", "<code>" + esc(d.exec_path || "—") + "</code>"],
      ["再起動ポリシー", esc(d.restart_policy || "—")],
      ["有効化状態", esc(d.unit_file_state || "—") +
        (d.result ? " / 結果 " + esc(d.result) : "")],
    ]);
    if (data.container) {
      html += detailRows([
        ["コンテナ", "<code>" + esc(data.container.name) + "</code>"],
        ["イメージ", "<code>" + esc(data.container.image || "—") +
          "</code>"],
        ["health", esc(data.container.health || "—")],
        ["再起動ポリシー", esc(data.container.restart_policy || "—")],
        ["ネットワーク", esc(Array.isArray(data.container.networks)
          ? data.container.networks.join(", ")
          : data.container.networks || "—")],
      ]);
    }
    const locations = data.config_locations || [];
    if (locations.length) {
      html += "<h4>設定ファイルの所在</h4>" +
        '<p class="muted">env はキー名のみ表示します（値は表示' +
        "しません）。</p>" + '<ul class="location-list">';
      locations.forEach(function (loc) {
        html += "<li>" + esc(loc.kind) + ": <code>" + esc(loc.path) +
          "</code>" +
          (loc.keys && loc.keys.length
            ? '<br><span class="muted">キー: ' +
              esc(loc.keys.join(", ")) + "</span>" : "") + "</li>";
      });
      html += "</ul>";
    }
  }
  html += "</section>";
  const checks = data.guard_checks || [];
  html += '<section class="detail-section"><h4>ServerGuard ' +
    "チェック</h4>";
  html += checks.length
    ? '<ul class="guard-list">' + checks.map(function (c) {
        return "<li>" + (c.status === "ok"
          ? '<span class="badge ok">ok</span>'
          : '<span class="badge ng">' + esc(c.status) + "</span>") +
          " <code>" + esc(c.name) + "</code> " +
          esc(c.detail || "") + "</li>";
      }).join("") + "</ul>"
    : '<p class="muted">関連する Guard チェックはありません。</p>';
  html += "</section>";
  const canAct = data.allow_actions && !data.protected &&
    data.expected !== "stopped";
  html += '<section class="detail-section"><h4>設定</h4>' +
    '<div id="bot-settings"><p class="loading">読み込み中…</p></div>' +
    "</section>";
  html += '<section class="detail-section"><h4>操作</h4>';
  if (data.protected) {
    html += '<p class="muted">管理経路を失うため Portal からは' +
      "操作できません。</p>";
  } else if (data.expected === "stopped") {
    html += '<p class="muted">意図的停止として設定されているため' +
      "起動できません。</p>";
  } else if (!data.allow_actions) {
    html += '<p class="muted">操作は無効です' +
      "（allow_actions = true が必要）。</p>";
  }
  html += '<div class="row">' +
    ["start", "restart", "stop"].map(function (action) {
      const label = {start: "起動", restart: "再起動",
        stop: "停止"}[action];
      const disabled = !canAct ||
        (action === "start" && running) ||
        (action !== "start" && !running);
      return '<button type="button" class="' +
        (action === "stop" ? "danger" : "sub") +
        '" data-bot-action="' + action + '"' +
        (disabled ? " disabled" : "") + ">" + label + "</button>";
    }).join("") +
    '<span class="muted">確認＋パスワード再認証＋監査ログ付き' +
    (data.runtime === "container"
      ? "（Docker コンテナへ実行）" : "") + "</span></div></section>";
  html += '<section class="detail-section"><h4>ログ</h4>' +
    '<div class="row toolbar log-toolbar"><label>行数 ' +
    '<select id="bot-log-lines">' +
    [100, 200, 500, 1000].map(function (n) {
      return '<option value="' + n + '"' +
        (n === 200 ? " selected" : "") + ">" + n + "</option>";
    }).join("") + "</select></label>" +
    (isPm2
      ? '<label>種別 <select id="bot-log-source">' +
        '<option value="out">標準出力</option>' +
        '<option value="error">標準エラー</option></select></label>'
      : "") +
    '<label>絞り込み <input type="search" id="bot-log-q" ' +
    'placeholder="キーワード"></label>' +
    '<label><input type="checkbox" id="bot-log-auto"> ' +
    "自動更新（5秒）</label>" +
    '<button class="sub" type="button" id="bot-log-reload">' +
    "再読込</button>" +
    '<button class="sub" type="button" id="bot-log-copy">' +
    "コピー</button>" +
    '<button class="sub" type="button" id="bot-log-latest">' +
    "最新へ</button></div>" +
    '<pre id="bot-logs" class="log-view">読み込み中…</pre></section>';
  box.innerHTML = html;
  document.getElementById("bot-back")
    .addEventListener("click", closeBotDetail);
  loadBotSettings(data);
  box.querySelectorAll("[data-bot-action]").forEach(function (btn) {
    btn.addEventListener("click", function () {
      doBotAction(data, btn.dataset.botAction);
    });
  });
  document.getElementById("bot-log-reload")
    .addEventListener("click", loadBotLogs);
  document.getElementById("bot-log-lines")
    .addEventListener("change", loadBotLogs);
  const source = document.getElementById("bot-log-source");
  if (source) source.addEventListener("change", loadBotLogs);
  let qTimer = null;
  document.getElementById("bot-log-q")
    .addEventListener("input", function () {
      clearTimeout(qTimer);
      qTimer = setTimeout(loadBotLogs, 400);
    });
  document.getElementById("bot-log-auto")
    .addEventListener("change", function () {
      stopBotLogTimer();
      if (this.checked) {
        botLogTimer = setInterval(loadBotLogs, 5000);
      }
    });
  document.getElementById("bot-log-latest")
    .addEventListener("click", function () {
      const logPre = document.getElementById("bot-logs");
      logPre.scrollTop = logPre.scrollHeight;
    });
  document.getElementById("bot-log-copy")
    .addEventListener("click", function () {
      const text = document.getElementById("bot-logs").textContent;
      if (navigator.clipboard) navigator.clipboard.writeText(text);
    });
}
async function loadBotLogs() {
  if (!botDetailState) return;
  const pre = document.getElementById("bot-logs");
  if (!pre) return;
  const lines = document.getElementById("bot-log-lines").value;
  const q = document.getElementById("bot-log-q").value || "";
  const sourceEl = document.getElementById("bot-log-source");
  let url = botDetailUrl(botDetailState.kind, botDetailState.id) +
    "/logs?lines=" + encodeURIComponent(lines);
  if (q) url += "&q=" + encodeURIComponent(q);
  if (sourceEl) url += "&source=" + encodeURIComponent(sourceEl.value);
  try {
    const data = await api(url);
    pre.innerHTML = ansiHtml((data.lines || []).join("\\n")) ||
      "（該当するログがありません）";
    requestAnimationFrame(function () {
      pre.scrollTop = pre.scrollHeight;
    });
  } catch (e) {
    pre.textContent = "ログを取得できませんでした。";
  }
}
async function doBotAction(data, action) {
  const label = {start: "起動", restart: "再起動", stop: "停止"}[action];
  if (!confirm(data.label + " を" + label +
      "します。よろしいですか？")) return;
  const path = data.kind === "pm2"
    ? "/api/v1/bots/pm2/" + encodeURIComponent(data.id) + "/action"
    : "/api/v1/services/" + encodeURIComponent(data.id) + "/action";
  try {
    const result = await apiJsonWithReauth(path,
      {action: action, confirm: true});
    showToast(result.message || "実行しました", "ok");
  } catch (e) {
    showToast("操作に失敗しました: " + (e.message || e), "ng");
  }
  openBotDetail(data.kind, data.id);
}
document.getElementById("bots-search")
  .addEventListener("input", renderBotList);
document.getElementById("bots-filter")
  .addEventListener("change", renderBotList);
document.getElementById("bots-reload")
  .addEventListener("click", loadBots);
// 🤖 Bot 設定編集（ホワイトリスト項目のみ）
async function loadBotSettings(data) {
  const box = document.getElementById("bot-settings");
  if (!box) return;
  try {
    const settings = await api(botDetailUrl(data.kind, data.id) +
      "/settings");
    renderBotSettings(data, settings);
  } catch (e) {
    box.innerHTML = '<p class="muted">このBotの設定編集には対応して' +
      "いません（状態・ログ・操作のみ）。</p>";
  }
}
function dictRowsHtml(field) {
  const value = field.value || {};
  let rows = "";
  Object.keys(value).forEach(function (key) {
    const item = value[key];
    if (field.type === "dict_route") {
      rows += '<div class="row dict-row"><input type="text" ' +
        'class="dict-key" value="' + esc(key) + '" size="28">' +
        '<input type="text" class="dict-channel" value="' +
        esc(item.channel_id || "") + '" size="22" ' +
        'placeholder="チャンネルID">' +
        '<input type="text" class="dict-name" value="' +
        esc(item.channel_name || "") + '" size="28" ' +
        'placeholder="チャンネル名">' +
        '<button class="sub dict-remove" type="button">削除</button>' +
        "</div>";
    } else {
      rows += '<div class="row dict-row"><input type="text" ' +
        'class="dict-key" value="' + esc(key) + '" size="40">' +
        '<input type="text" class="dict-value" value="' +
        esc(item) + '" size="30">' +
        '<button class="sub dict-remove" type="button">削除</button>' +
        "</div>";
    }
  });
  return rows;
}

// 🤖 ログ送信先のグループ表示（一括適用・未設定一覧つき）
function logChannelsHtml(field) {
  const value = field.value || {};
  const summary = field.summary || {};
  const labels = summary.labels || {};
  let html = '<p class="log-summary">設定済み <strong>' +
    (summary.total || 0) + '件</strong> / 宛先 ' +
    ((summary.destinations || []).length) + '種類';
  if ((summary.destinations || []).length) {
    html += '（' + summary.destinations.map(function (d) {
      return esc(d.id) + ': ' + d.count + '件';
    }).join('、') + '）';
  }
  html += '<br>未設定の基本種別: ' +
    ((summary.unset_labels || []).length
      ? esc(summary.unset_labels.join('、')) : 'なし') + '</p>';
  html += '<div class="log-bulk"><input type="text" ' +
    'class="log-filter" placeholder="種別・対象IDで絞り込み">' +
    '<input type="text" class="log-bulk-dest" ' +
    'placeholder="一括適用する宛先チャンネルID">' +
    '<button class="sub log-bulk-apply" type="button">' +
    '選択中へ適用</button>' +
    '<button class="sub log-bulk-clear" type="button">' +
    '選択中を解除</button></div>';
  html += '<div class="dict-rows">';
  (summary.groups || []).forEach(function (group) {
    html += '<details class="log-group" data-group="' +
      esc(group.key) + '"' +
      (group.key === 'basic' ? ' open' : '') + '>' +
      '<summary>' + esc(group.label) + '（' + group.count +
      '件）</summary>' +
      '<div class="log-bulk">' +
      '<label><input type="checkbox" class="log-group-all"> ' +
      'グループ全選択</label>' +
      '<input type="text" class="log-group-dest" ' +
      'placeholder="グループ全件の宛先チャンネルID">' +
      '<button class="sub log-group-apply" type="button">' +
      'グループ全件へ適用</button>' +
      '<button class="sub log-group-clear" type="button">' +
      'グループ全件を解除</button></div>';
    group.keys.forEach(function (key) {
      const prefix = key.split(':')[0];
      const label = labels[prefix] || prefix;
      html += '<div class="row dict-row log-row" data-search="' +
        esc((key + ' ' + label).toLowerCase()) + '">' +
        '<input type="checkbox" class="log-check">' +
        '<span class="log-row-label">' + esc(label) +
        '<code>' + esc(key) + '</code></span>' +
        '<input type="text" class="dict-key" value="' + esc(key) +
        '" hidden>' +
        '<input type="text" class="dict-value" value="' +
        esc(value[key] || '') + '" size="24" ' +
        'placeholder="宛先チャンネルID">' +
        '<button class="sub dict-remove" type="button">解除</button>' +
        '</div>';
    });
    html += '</details>';
  });
  html += '</div>';
  return html;
}
// 🤖 一時VCロビーの行編集（ロビーID・生成先・命名方式・基礎名）
function vcLobbyRowHtml(key, item) {
  item = item || {};
  const mode = item.mode === "numbered" ? "numbered" : "username";
  return '<div class="row dict-row vc-lobby-row">' +
    '<input type="text" class="dict-key" value="' + esc(key || "") +
    '" size="22" placeholder="ロビーVC ID" aria-label="ロビーVC ID">' +
    '<input type="text" class="vc-category" value="' +
    esc(item.category_id || "") + '" size="22" ' +
    'placeholder="生成先カテゴリーID（空欄可）" ' +
    'aria-label="生成先カテゴリーID">' +
    '<select class="vc-mode" aria-label="命名方式">' +
    '<option value="username"' +
    (mode === "username" ? " selected" : "") +
    '>ユーザー名方式</option>' +
    '<option value="numbered"' +
    (mode === "numbered" ? " selected" : "") +
    '>採番方式</option></select>' +
    '<input type="text" class="vc-base" value="' +
    esc(item.base || "") + '" size="24" maxlength="80" ' +
    'placeholder="基礎名（採番方式で使用）" aria-label="基礎名">' +
    '<button class="sub dict-remove" type="button">削除</button>' +
    "</div>";
}
function vcLobbiesHtml(field) {
  const value = field.value || {};
  const keys = Object.keys(value);
  let html = '<p class="log-summary">設定済みロビー <strong>' +
    keys.length + "件</strong></p>";
  html += '<div class="vc-lobby-head" aria-hidden="true">' +
    "<span>ロビーVC ID</span><span>生成先カテゴリーID</span>" +
    '<span class="vc-head-mode">命名方式</span><span>基礎名</span>' +
    '<span class="vc-head-action"></span></div>';
  if (!keys.length) {
    html += '<p class="muted vc-empty">ロビーは未設定です。' +
      "「行を追加」から登録できます。</p>";
  }
  keys.forEach(function (key) {
    html += vcLobbyRowHtml(key, value[key]);
  });
  return html;
}
function bindLogChannels(wrap) {
  const filter = wrap.querySelector('.log-filter');
  if (filter) {
    filter.addEventListener('input', function () {
      const q = filter.value.trim().toLowerCase();
      wrap.querySelectorAll('.log-row').forEach(function (row) {
        row.style.display = !q ||
          row.dataset.search.indexOf(q) >= 0 ? '' : 'none';
      });
      if (q) {
        wrap.querySelectorAll('.log-group').forEach(function (g) {
          g.open = true;
        });
      }
    });
  }
  function selectedRows(scope) {
    return Array.from(scope.querySelectorAll('.log-row')).filter(
      function (row) {
        const check = row.querySelector('.log-check');
        return check && check.checked && row.style.display !== 'none';
      });
  }
  const bulkApply = wrap.querySelector('.log-bulk-apply');
  if (bulkApply) {
    bulkApply.addEventListener('click', function () {
      const dest = wrap.querySelector('.log-bulk-dest').value.trim();
      if (!/^\\d{15,20}$/.test(dest)) {
        showToast('宛先は15〜20桁のチャンネルIDで入力してください',
          'ng');
        return;
      }
      const rows = selectedRows(wrap);
      if (!rows.length) {
        showToast('適用先が選択されていません', 'ng');
        return;
      }
      rows.forEach(function (row) {
        row.querySelector('.dict-value').value = dest;
      });
      showToast(rows.length + '件へ宛先を入力しました。' +
        '保存ボタンで反映します', 'ok');
    });
  }
  const bulkClear = wrap.querySelector('.log-bulk-clear');
  if (bulkClear) {
    bulkClear.addEventListener('click', function () {
      const rows = selectedRows(wrap);
      if (!rows.length) {
        showToast('解除先が選択されていません', 'ng');
        return;
      }
      if (!confirm(rows.length + '件を解除（未設定）にします。' +
          '保存するまで反映されません。よろしいですか？')) return;
      rows.forEach(function (row) { row.remove(); });
    });
  }
  wrap.querySelectorAll('.log-group').forEach(function (group) {
    const all = group.querySelector('.log-group-all');
    if (all) {
      all.addEventListener('change', function () {
        group.querySelectorAll('.log-check').forEach(function (c) {
          c.checked = all.checked;
        });
      });
    }
    const apply = group.querySelector('.log-group-apply');
    if (apply) {
      apply.addEventListener('click', function () {
        const dest = group.querySelector('.log-group-dest')
          .value.trim();
        if (!/^\\d{15,20}$/.test(dest)) {
          showToast('宛先は15〜20桁のチャンネルIDで入力して' +
            'ください', 'ng');
          return;
        }
        const rows = group.querySelectorAll('.log-row');
        rows.forEach(function (row) {
          row.querySelector('.dict-value').value = dest;
        });
        showToast(rows.length + '件へ宛先を入力しました。' +
          '保存ボタンで反映します', 'ok');
      });
    }
    const clear = group.querySelector('.log-group-clear');
    if (clear) {
      clear.addEventListener('click', function () {
        const rows = group.querySelectorAll('.log-row');
        if (!confirm(rows.length + '件を解除（未設定）にします。' +
            '保存するまで反映されません。よろしいですか？')) return;
        rows.forEach(function (row) { row.remove(); });
      });
    }
  });
}
function renderBotSettings(data, settings) {
  const box = document.getElementById("bot-settings");
  let html = "";
  if (settings.note) {
    html += '<p class="muted">' + esc(settings.note) + "</p>";
  }
  if (settings.store_path) {
    html += '<p class="muted">ストア: <code>' +
      esc(settings.store_path) + "</code>" +
      (settings.env_path ? "　env: <code>" +
        esc(settings.env_path) + "</code>" : "") + "</p>";
  }
  html += '<div class="settings-grid">';
  let lastGroup = "";
  (settings.fields || []).forEach(function (field, index) {
    if (field.group && field.group !== lastGroup) {
      html += '<h5 class="setting-group-title">' +
        esc(field.group) + '</h5>';
      lastGroup = field.group;
    }
    html += '<div class="setting-field" data-index="' + index + '">' +
      "<label><strong>" + esc(field.label) + "</strong>" +
      (field.note ? ' <span class="muted">（' + esc(field.note) +
        "）</span>" : "") + "</label><br>";
    if (!field.editable) {
      let shown = field.value;
      if (Array.isArray(shown)) shown = shown.join(", ") || "（なし）";
      else if (shown && typeof shown === "object") {
        shown = Object.keys(shown).map(function (k) {
          return k + "=" + shown[k];
        }).join(", ") || "（なし）";
      }
      html += '<span class="muted">' +
        esc(shown == null || shown === "" ? "（未設定）" : shown) +
        "</span>";
    } else if (field.type === "bool") {
      html += '<label><input type="checkbox" class="setting-input" ' +
        (field.value ? "checked" : "") + "> 有効</label>";
    } else if (field.type === "flag") {
      html += '<select class="setting-input">' +
        [["", "（未設定=既定）"], ["on", "on"], ["off", "off"]]
          .map(function (pair) {
            return '<option value="' + pair[0] + '"' +
              (String(field.value || "") === pair[0]
                ? " selected" : "") + ">" + pair[1] + "</option>";
          }).join("") + "</select>";
    } else if (field.type === "log_channels") {
      html += logChannelsHtml(field) +
        '<button class="sub dict-add" type="button">' +
        "行を追加</button>";
    } else if (field.type === "vc_lobbies") {
      html += '<div class="dict-rows vc-lobby-rows">' +
        vcLobbiesHtml(field) +
        '</div><button class="sub dict-add" type="button">' +
        "行を追加</button>";
    } else if (field.type.indexOf("dict_") === 0) {
      html += '<div class="dict-rows">' + dictRowsHtml(field) +
        '</div><button class="sub dict-add" type="button">' +
        "行を追加</button>";
    } else if (field.type === "text" &&
        String(field.value || "").length > 80) {
      html += '<textarea class="setting-input" rows="3" cols="70">' +
        esc(field.value || "") + "</textarea>";
    } else {
      html += '<input type="text" class="setting-input" size="44" ' +
        'value="' + esc(field.value == null ? "" : field.value) +
        '">';
    }
    html += "</div>";
  });
  html += "</div>";
  if (settings.bump_state && settings.bump_state.length) {
    html += "<h5>検知状態</h5><ul>" + settings.bump_state.map(
      function (row) {
        return "<li>" + esc(row.service_key) + "（ギルド " +
          esc(row.guild_id) + "）最終検知 " +
          esc(row.last_bumped_at || "—") + " / 次回目安 " +
          esc(row.next_at || "—") + "</li>";
      }).join("") + "</ul>";
  }
  const editable = (settings.fields || []).some(function (f) {
    return f.editable;
  });
  if (editable) {
    html += '<div class="row" style="margin-top:.8rem">' +
      '<button type="button" id="bot-settings-save">' +
      "設定を保存して再起動・反映確認</button>" +
      '<span class="muted">変更した項目だけを、確認＋再認証のうえ' +
      "保存します。書き換え前にバックアップを取り、反映確認に" +
      "失敗したら自動で戻します。</span></div>" +
      '<p id="bot-settings-result" role="status"></p>';
  }
  box.innerHTML = html;
  box.querySelectorAll(".dict-add").forEach(function (btn) {
    btn.addEventListener("click", function () {
      const wrap = btn.parentElement.querySelector(
        '.log-group[data-group="basic"]') ||
        btn.parentElement.querySelector(".dict-rows");
      const field = settings.fields[
        Number(btn.closest(".setting-field").dataset.index)];
      let row = document.createElement("div");
      if (field.type === "vc_lobbies") {
        const holder = document.createElement("div");
        holder.innerHTML = vcLobbyRowHtml("", {});
        row = holder.firstElementChild;
        const empty = wrap.querySelector(".vc-empty");
        if (empty) empty.remove();
      } else {
        row.className = "row dict-row";
        row.innerHTML = field.type === "dict_route"
          ? '<input type="text" class="dict-key" size="28" ' +
            'placeholder="ジャンル名"><input type="text" ' +
            'class="dict-channel" size="22" placeholder="チャンネルID">' +
            '<input type="text" class="dict-name" size="28" ' +
            'placeholder="チャンネル名">' +
            '<button class="sub dict-remove" type="button">削除</button>'
          : '<input type="text" class="dict-key" size="40" ' +
            'placeholder="種別 または 種別:対象ID">' +
            '<input type="text" class="dict-value" size="30" ' +
            'placeholder="宛先チャンネルID">' +
            '<button class="sub dict-remove" type="button">削除</button>';
      }
      wrap.appendChild(row);
      bindDictRemove(row);
    });
  });
  box.querySelectorAll(".dict-row").forEach(bindDictRemove);
  box.querySelectorAll(".setting-field").forEach(function (wrap) {
    if (wrap.querySelector(".log-filter")) bindLogChannels(wrap);
  });
  const save = document.getElementById("bot-settings-save");
  if (save) {
    save.addEventListener("click", function () {
      saveBotSettings(data, settings);
    });
  }
}
function bindDictRemove(row) {
  const btn = row.querySelector(".dict-remove");
  if (btn) btn.addEventListener("click", function () { row.remove(); });
}
function collectSettingValue(field, wrap) {
  if (field.type === "bool") {
    return wrap.querySelector(".setting-input").checked;
  }
  if (field.type.indexOf("dict_") === 0 ||
      field.type === "log_channels" ||
      field.type === "vc_lobbies") {
    const result = {};
    wrap.querySelectorAll(".dict-row").forEach(function (row) {
      const key = row.querySelector(".dict-key").value.trim();
      if (!key) return;
      if (field.type === "vc_lobbies") {
        result[key] = {
          category_id: row.querySelector(".vc-category")
            .value.trim(),
          mode: row.querySelector(".vc-mode").value,
          base: row.querySelector(".vc-base").value.trim()};
      } else if (field.type === "dict_route") {
        result[key] = {
          channel_id: row.querySelector(".dict-channel").value.trim(),
          channel_name: row.querySelector(".dict-name").value.trim()};
      } else {
        result[key] = row.querySelector(".dict-value").value.trim();
      }
    });
    return result;
  }
  const raw = wrap.querySelector(".setting-input").value;
  if (field.type === "number") return Number(raw);
  return raw.trim();
}
async function saveBotSettings(data, settings) {
  const box = document.getElementById("bot-settings");
  const changes = {};
  (settings.fields || []).forEach(function (field, index) {
    if (!field.editable) return;
    const wrap = box.querySelector(
      '.setting-field[data-index="' + index + '"]');
    const value = collectSettingValue(field, wrap);
    const before = field.value == null ? "" : field.value;
    if (JSON.stringify(value) !== JSON.stringify(before) &&
        !(value === "" && before === "")) {
      changes[field.key] = value;
    }
  });
  const result = document.getElementById("bot-settings-result");
  if (!Object.keys(changes).length) {
    result.textContent = "変更がありません。";
    return;
  }
  if (!confirm(data.label + " の設定 " +
      Object.keys(changes).length +
      " 件を保存し、対象Botだけ再起動して反映確認します。" +
      "よろしいですか？")) return;
  result.textContent = "保存・再起動・反映確認中…（最大1分ほど）";
  try {
    const res = await apiJsonWithReauth(
      botDetailUrl(data.kind, data.id) + "/settings",
      {confirm: true, changes: changes});
    const verify = res.verify || {};
    result.textContent = res.ok
      ? "保存しました。稼働: " + (verify.active ? "active" : "?") +
        " / ERROR: " + ((verify.errors || []).length) + "件" +
        (verify.heartbeat_after != null
          ? " / heartbeat " + verify.heartbeat_before + "→" +
            verify.heartbeat_after : "") +
        " / バックアップ: " + (res.backups || []).join(", ")
      : "反映確認に失敗したため、バックアップへ戻して再起動" +
        "しました。バックアップ: " + (res.backups || []).join(", ");
  } catch (e) {
    result.textContent = "保存に失敗しました: " + (e.message || e);
  }
  loadBotSettings(data);
}
// 📌 タブ切替
document.querySelectorAll("nav.tabs button").forEach(function (btn) {
  btn.addEventListener("click", function () {
    document.querySelectorAll("nav.tabs button").forEach(function (b) {
      b.setAttribute("aria-selected", String(b === btn));
    });
    ["dashboard", "services", "bots", "docker", "guard",
    "processes", "ports", "audit", "terminal", "files", "power"].forEach(function (name) {
      document.getElementById("panel-" + name).hidden =
        name !== btn.dataset.tab;
    });
    document.getElementById("panel-bot-detail").hidden = true;
    if (btn.dataset.tab !== "bots") stopBotLogTimer();
    document.getElementById("banner").classList.toggle(
      "compact", btn.dataset.tab !== "dashboard");
    if (btn.dataset.tab === "bots" && !botDetailState) loadBots();
    if (btn.dataset.tab === "files") loadFiles();
    if (btn.dataset.tab === "docker" && features.docker.enabled) {
      loadDocker();
    }
    if (btn.dataset.tab === "terminal") focusTerminal();
    history.replaceState(null, "", "#" + btn.dataset.tab);
  });
});
if (["services", "bots", "docker", "guard", "processes", "ports",
    "audit", "terminal", "files", "power"].indexOf(
    location.hash.slice(1)) >= 0) {
  const initial = document.querySelector(
    'nav.tabs button[data-tab="' + location.hash.slice(1) + '"]');
  if (initial) initial.click();
}
function renderFeatures() {
  if (featuresRendered) return;
  featuresRendered = true;
  if (!features.terminal.enabled) {
    document.getElementById("terminal-body").innerHTML =
      disabledHtml("ターミナル", "terminal");
  } else { initTerminal(); }
  if (!features.files.enabled) {
    document.getElementById("files-body").innerHTML =
      disabledHtml("ファイルマネージャー", "files");
  } else { initFiles(); }
  initDocker();
  if (!features.docker.enabled) renderDockerDisabled();
  if (location.hash === "#files") loadFiles();
  if (location.hash === "#docker" && features.docker.enabled) {
    loadDocker();
  }
}
// 🤖 電源コマンド
let powerRendered = false;
let powerStatus = null;
let powerPending = null;
function powerActionLabel(action) {
  return action === "shutdown" ? "シャットダウン" : "再起動";
}
function powerDelayLabel(minutes) {
  return minutes === 0 ? "即時" : minutes + " 分後";
}
function renderPower(status) {
  const box = document.getElementById("power-body");
  if (!features.power || !features.power.enabled) {
    powerRendered = false;
    box.innerHTML = '<div class="empty"><p><strong>' +
      "電源コマンドは無効です。</strong></p>" +
      "<p>設定ファイルに <code>[power] enabled = true</code> " +
      "を追加して Portal を再起動すると使えます" +
      "（パスワード設定必須。シャットダウンは " +
      "<code>allow_shutdown = true</code> が別途必要です）。</p></div>";
    return;
  }
  if (status) powerStatus = status;
  if (!powerRendered) {
    powerRendered = true;
    const cfg = features.power;
    const delays = [0, 1, 5, 10, 30, 60];
    if (delays.indexOf(cfg.default_delay_minutes) < 0) {
      delays.push(cfg.default_delay_minutes);
      delays.sort(function (a, b) { return a - b; });
    }
    let options = delays.map(function (d) {
      return '<option value="' + d + '"' +
        (d === cfg.default_delay_minutes ? " selected" : "") + ">" +
        powerDelayLabel(d) + "</option>";
    }).join("");
    options += '<option value="custom">指定（分）</option>';
    box.innerHTML =
      '<div class="power-status" id="power-status" role="status">' +
      "予約状態を確認中…</div>" +
      '<div class="power-controls">' +
      '<label>遅延<select id="power-delay">' + options +
      "</select></label>" +
      '<label id="power-custom-wrap" hidden>指定（分）' +
      '<input type="number" id="power-custom" min="0" max="' +
      esc(cfg.max_delay_minutes) + '" value="' +
      esc(cfg.default_delay_minutes) + '"></label>' +
      '<label class="grow">理由（任意、壁通知に表示）' +
      '<input type="text" id="power-reason" maxlength="200" ' +
      'placeholder="例: カーネル更新のため"></label>' +
      '<button type="button" class="danger" id="power-reboot">' +
      "再起動を予約</button>" +
      '<button type="button" class="danger-solid" id="power-shutdown"' +
      (cfg.allow_shutdown ? "" : " disabled") + ">シャットダウンを予約</button>" +
      '<button type="button" class="sub" id="power-cancel" disabled>' +
      "予約をキャンセル</button></div>" +
      '<p class="muted" style="margin:.7rem 0 0">' +
      "実行前に確認モーダルでホスト名の入力が必要です。" +
      (cfg.allow_shutdown ? "" :
        "シャットダウンは無効です（allow_shutdown が必要）。") +
      "サスペンド／ハイバネートはありません。</p>";
    document.getElementById("power-delay")
      .addEventListener("change", function () {
        document.getElementById("power-custom-wrap").hidden =
          this.value !== "custom";
      });
    document.getElementById("power-reboot")
      .addEventListener("click", function () {
        openPowerModal("reboot");
      });
    document.getElementById("power-shutdown")
      .addEventListener("click", function () {
        openPowerModal("shutdown");
      });
    document.getElementById("power-cancel")
      .addEventListener("click", cancelPower);
  }
  const statusBox = document.getElementById("power-status");
  const cancelBtn = document.getElementById("power-cancel");
  const rebootBtn = document.getElementById("power-reboot");
  const shutdownBtn = document.getElementById("power-shutdown");
  const st = powerStatus;
  if (!st) {
    statusBox.className = "power-status unknown";
    statusBox.textContent = "予約状態を取得できませんでした。";
    cancelBtn.disabled = true;
    return;
  }
  if (st.scheduled) {
    const at = new Date(st.at);
    const remain = Math.max(0,
      Math.round((at.getTime() - Date.now()) / 60000));
    statusBox.className = "power-status scheduled";
    statusBox.textContent = powerActionLabel(st.action) + "が " +
      at.toLocaleString() + "（約 " + remain + " 分後）に予約されています" +
      (st.message ? "。理由: " + st.message : "") +
      "。変更する場合は先にキャンセルしてください。";
    cancelBtn.disabled = false;
    rebootBtn.disabled = true;
    shutdownBtn.disabled = true;
  } else if (!st.known) {
    statusBox.className = "power-status unknown";
    statusBox.textContent =
      "予約状態は不明です（予約ファイルを読み取れませんでした）。";
    cancelBtn.disabled = false;
    rebootBtn.disabled = false;
    shutdownBtn.disabled = !features.power.allow_shutdown;
  } else {
    statusBox.className = "power-status";
    statusBox.textContent = "電源操作の予約はありません。";
    cancelBtn.disabled = true;
    rebootBtn.disabled = false;
    shutdownBtn.disabled = !features.power.allow_shutdown;
  }
  if (st.command_present === false) {
    statusBox.className = "power-status unknown";
    statusBox.textContent += " shutdown コマンドが見つかりません。";
    rebootBtn.disabled = true;
    shutdownBtn.disabled = true;
  }
}
function powerDelayMinutes() {
  const select = document.getElementById("power-delay");
  if (select.value === "custom") {
    return Number(document.getElementById("power-custom").value);
  }
  return Number(select.value);
}
function openPowerModal(action) {
  const delay = powerDelayMinutes();
  const max = features.power.max_delay_minutes;
  if (!Number.isInteger(delay) || delay < 0 || delay > max) {
    showToast("遅延は 0〜" + max + " 分の整数にしてください。");
    return;
  }
  const reason = document.getElementById("power-reason").value.trim();
  const hostname = (powerStatus && powerStatus.hostname) || "";
  powerPending = {action: action, delay: delay, reason: reason,
    hostname: hostname};
  document.getElementById("power-modal-title").textContent =
    powerActionLabel(action) + "の確認";
  document.getElementById("power-modal-desc").textContent =
    hostname + " を" + powerDelayLabel(delay) + "に" +
    powerActionLabel(action) + "します。" +
    (action === "shutdown"
      ? "シャットダウン後は手元から起動できない場合があります。" : "") +
    "実行中の作業や接続は切断されます。";
  document.getElementById("power-modal-host").textContent = hostname;
  document.getElementById("power-modal-action").textContent =
    powerActionLabel(action);
  document.getElementById("power-modal-delay").textContent =
    powerDelayLabel(delay);
  document.getElementById("power-modal-reason").textContent =
    reason || "（なし）";
  const input = document.getElementById("power-modal-input");
  input.value = "";
  input.placeholder = hostname;
  document.getElementById("power-modal-execute").disabled = true;
  document.getElementById("power-modal").hidden = false;
  input.focus();
}
function closePowerModal() {
  document.getElementById("power-modal").hidden = true;
  powerPending = null;
}
async function executePower(replace) {
  if (!powerPending) return;
  const pending = powerPending;
  try {
    await apiJsonWithReauth("/api/v1/power/" + pending.action, {
      delay_minutes: pending.delay,
      message: pending.reason,
      confirm_hostname: document
        .getElementById("power-modal-input").value.trim(),
      replace: Boolean(replace)
    });
    closePowerModal();
    showToast(pending.hostname + " の" + powerActionLabel(pending.action) +
      "を" + powerDelayLabel(pending.delay) + "に予約しました。");
    refresh();
  } catch (e) {
    if (!replace && /すでに電源操作が予約/.test(e.message) &&
        confirm(e.message + "\\n既存の予約を置き換えますか？")) {
      executePower(true);
      return;
    }
    showToast("実行できません: " + e.message);
  }
}
async function cancelPower() {
  const hostname = (powerStatus && powerStatus.hostname) || "";
  if (!confirm(hostname + " の電源予約をキャンセルしますか？")) return;
  try {
    await apiJsonWithReauth("/api/v1/power/cancel", {
      confirm: true,
      message: document.getElementById("power-reason").value.trim()
    });
    showToast("電源予約をキャンセルしました。");
    refresh();
  } catch (e) { showToast("キャンセルできません: " + e.message); }
}
document.getElementById("power-modal-input")
  .addEventListener("input", function () {
    document.getElementById("power-modal-execute").disabled =
      !powerPending || this.value.trim() !== powerPending.hostname;
  });
document.getElementById("power-modal-cancel")
  .addEventListener("click", closePowerModal);
document.getElementById("power-modal-execute")
  .addEventListener("click", function () { executePower(false); });
document.getElementById("power-modal")
  .addEventListener("click", function (e) {
    if (e.target === this) closePowerModal();
  });
document.addEventListener("keydown", function (e) {
  if (e.key !== "Escape") return;
  if (!document.getElementById("reauth-modal").hidden) {
    closeReauth(new Error("再認証をキャンセルしました"));
  } else if (!document.getElementById("power-modal").hidden) {
    closePowerModal();
  }
});
// 📌 ターミナル
let termId = null, termSince = 0, termTimer = null, termPolling = false;
let termLines = [[]], termRow = 0, termCol = 0, termStyle = "";
let termRows = 24, termCols = 80, termPending = "";
let termSaved = {row: 0, col: 0, style: ""};
let termScrollLock = false, termFontPx = 12, termPollErrors = 0;
const ANSI_COLORS = ["#484f58", "#ff7b72", "#3fb950", "#d29922",
  "#58a6ff", "#bc8cff", "#39c5cf", "#e6edf3"];
function focusTerminal() {
  const el = document.getElementById("term-screen");
  if (el) el.focus();
}
function updateTermControls() {
  const connected = !!termId;
  document.querySelectorAll(
    "[data-ctrl], [data-key], #term-send, #term-line, #term-copy")
    .forEach(function (el) { el.disabled = !connected; });
  const start = document.getElementById("term-start");
  const close = document.getElementById("term-close");
  if (start) start.disabled = connected;
  if (close) close.disabled = !connected;
}
function initTerminal() {
  const info = features.terminal || {};
  document.getElementById("terminal-body").innerHTML =
    '<p class="muted">実行: ' + esc(info.user || "?") +
    (info.is_root ? "（root）" : "") + " @ " + esc(info.host || "?") +
    " / シェル " + esc(info.shell || "?") + " / 初期ディレクトリ " +
    esc(info.cwd || "?") + " / 同時 " + esc(info.max_sessions) +
    " セッションまで。入力が約" +
    Math.round((info.idle_timeout_seconds || 900) / 60) +
    "分ないと自動終了し、最大寿命は約" +
    Math.round((info.max_lifetime_seconds || 14400) / 3600) +
    "時間です。ページを閉じてもセッションは残り、再接続できます。" +
    "開始・再接続にはパスワード再認証が必要です。</p>" +
    '<div class="row toolbar"><button type="button" id="term-start">セッション開始</button>' +
    '<button type="button" class="sub" id="term-close" disabled>終了</button>' +
    '<button type="button" class="sub" data-ctrl="\\u0003">Ctrl-C</button>' +
    '<button type="button" class="sub" data-ctrl="\\u0004">Ctrl-D</button>' +
    '<button type="button" class="sub" data-ctrl="\\u001a">Ctrl-Z</button>' +
    '<button type="button" class="sub" id="term-copy">画面コピー</button>' +
    '<button type="button" class="sub" id="term-clear">画面クリア</button>' +
    '<label class="muted"><input type="checkbox" id="term-scroll-lock"> 自動スクロール停止</label>' +
    '<button type="button" class="sub" id="term-font-down" aria-label="文字を小さく">A-</button>' +
    '<button type="button" class="sub" id="term-font-up" aria-label="文字を大きく">A+</button>' +
    '<button type="button" class="sub" id="term-fullscreen">全画面</button>' +
    '<span class="muted" id="term-status">未接続。開始後に画面をクリックして入力できます。</span></div>' +
    '<div class="row" id="term-sessions"></div>' +
    '<div class="term idle" id="term-screen" tabindex="0" role="textbox" aria-label="ターミナル画面">' +
    "未接続です。「セッション開始」を押すと、ここにシェルが開きます。" +
    "既存セッションがある場合は上の一覧から再接続できます。</div>" +
    '<div class="term-keys" aria-label="特殊キー">' +
    ["Tab:\\t", "Esc:\\u001b", "↑:\\u001b[A", "↓:\\u001b[B",
     "←:\\u001b[D", "→:\\u001b[C", "Home:\\u001b[H",
     "End:\\u001b[F", "PgUp:\\u001b[5~", "PgDn:\\u001b[6~"]
      .map(function (pair) {
        const parts = pair.split(":");
        return '<button type="button" class="sub" data-key="' +
          parts[1] + '">' + parts[0] + "</button>";
      }).join("") + "</div>" +
    '<div class="row term-input"><input type="text" id="term-line" placeholder="モバイル用: コマンドを入力して送信" aria-label="コマンド入力" style="flex:1">' +
    '<button type="button" id="term-send">送信</button></div>';
  document.getElementById("term-start").addEventListener("click", startTerminal);
  document.getElementById("term-close").addEventListener("click", closeTerminal);
  document.querySelectorAll("[data-ctrl]").forEach(function (btn) {
    btn.addEventListener("click", function () {
      sendTerminal(btn.dataset.ctrl);
    });
  });
  const screen = document.getElementById("term-screen");
  screen.addEventListener("keydown", termKeydown);
  screen.addEventListener("paste", function (e) {
    e.preventDefault();
    sendTerminal((e.clipboardData || window.clipboardData)
      .getData("text"));
  });
  document.getElementById("term-send").addEventListener("click", function () {
    const input = document.getElementById("term-line");
    sendTerminal(input.value + "\\r");
    input.value = "";
    focusTerminal();
  });
  window.addEventListener("resize", function () {
    if (termId) resizeTerminal();
  });
  document.getElementById("term-scroll-lock")
    .addEventListener("change", function () {
      termScrollLock = this.checked;
    });
  document.getElementById("term-clear").addEventListener("click",
    function () {
      termLines = [[]]; termRow = 0; termCol = 0; renderTerminal();
    });
  document.getElementById("term-copy").addEventListener("click",
    async function () {
      const text = termLines.map(function (line) {
        return line.map(function (c) { return c.ch; }).join("")
          .replace(/\\s+$/, "");
      }).join("\\n");
      try {
        await navigator.clipboard.writeText(text);
        termStatus("画面をコピーしました");
      } catch (e) { termStatus("コピーできませんでした"); }
    });
  [["term-font-down", -1], ["term-font-up", 1]].forEach(
    function (pair) {
      document.getElementById(pair[0]).addEventListener("click",
        function () {
          termFontPx = Math.max(9, Math.min(20,
            termFontPx + pair[1]));
          document.getElementById("term-screen").style.fontSize =
            termFontPx + "px";
          if (termId) resizeTerminal();
        });
    });
  document.getElementById("term-fullscreen").addEventListener("click",
    function () {
      const el = document.getElementById("term-screen");
      if (el.requestFullscreen) el.requestFullscreen();
    });
  document.querySelectorAll("[data-key]").forEach(function (btn) {
    btn.addEventListener("click", function () {
      sendTerminal(btn.dataset.key); focusTerminal();
    });
  });
  updateTermControls();
  loadTermSessions();
}
function termSize() {
  const el = document.getElementById("term-screen");
  const cols = Math.max(40, Math.min(240,
    Math.floor((el.clientWidth - 20) / 7.2)));
  const rows = Math.max(10, Math.min(80,
    Math.floor((el.clientHeight - 20) / 16)));
  return {cols: cols, rows: rows};
}
async function loadTermSessions() {
  const box = document.getElementById("term-sessions");
  if (!box) return;
  try {
    const data = await api("/api/v1/terminal/sessions");
    const sessions = data.sessions || [];
    if (!sessions.length) {
      box.innerHTML = '<span class="muted">既存セッションはありません' +
        '（ページを閉じてもセッションは残り、ここから再接続できます）</span>';
      return;
    }
    box.innerHTML = sessions.map(function (s, idx) {
      return '<span class="badge plain">' +
        (s.alive ? "稼働中" : "終了") + " " +
        esc(new Date(s.created_at * 1000).toLocaleTimeString()) +
        "</span>" +
        (s.alive && s.id !== termId
          ? '<button type="button" class="sub" data-attach="' + idx +
            '">再接続</button>' : "") +
        '<button type="button" class="sub" data-term-close="' + idx +
        '">このセッションを終了</button>';
    }).join(" ");
    box.querySelectorAll("[data-attach]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        attachTerminal(sessions[Number(btn.dataset.attach)].id);
      });
    });
    box.querySelectorAll("[data-term-close]").forEach(function (btn) {
      btn.addEventListener("click", async function () {
        const target = sessions[Number(btn.dataset.termClose)];
        if (!confirm("このセッションを終了しますか？")) return;
        await apiJson("/api/v1/terminal/sessions/" + target.id +
          "/close", {}).catch(function () {});
        if (target.id === termId) stopTerminalPolling();
        loadTermSessions();
      });
    });
  } catch (e) { box.innerHTML = ""; }
}
async function attachTerminal(id) {
  try {
    await apiJsonWithReauth(
      "/api/v1/terminal/sessions/" + id + "/attach", {});
    termId = id; termSince = 0; termPollErrors = 0;
    termLines = [[]]; termRow = 0; termCol = 0; termStyle = "";
    termPending = ""; termSaved = {row: 0, col: 0, style: ""};
    updateTermControls();
    termStatus("再接続しました（スクロールバックを再生中）");
    if (termTimer) clearInterval(termTimer);
    pollTerminal();
    termTimer = setInterval(pollTerminal, 300);
    resizeTerminal();
    focusTerminal();
  } catch (e) { showToast("再接続できません: " + e.message); }
}
function termRemainingText(data) {
  const parts = [];
  if (data.idle_remaining_seconds != null) {
    parts.push("アイドル終了まで約" +
      Math.ceil(data.idle_remaining_seconds / 60) + "分");
  }
  if (data.lifetime_remaining_seconds != null) {
    parts.push("最大寿命まで約" +
      Math.ceil(data.lifetime_remaining_seconds / 60) + "分");
  }
  return parts.length ? "接続中（" + parts.join(" / ") + "）" : "接続中";
}
async function startTerminal() {
  try {
    const size = termSize();
    const data = await apiJsonWithReauth("/api/v1/terminal/sessions", size);
    termId = data.id; termSince = 0;
    termLines = [[]]; termRow = 0; termCol = 0; termStyle = "";
    termRows = size.rows; termCols = size.cols; termPending = "";
    termSaved = {row: 0, col: 0, style: ""};
    updateTermControls();
    termStatus("接続中"); loadTermSessions();
    pollTerminal();
    termTimer = setInterval(pollTerminal, 300);
    focusTerminal();
  } catch (e) { showToast("開始できません: " + e.message); }
}
async function closeTerminal() {
  if (!termId) return;
  const id = termId;
  stopTerminalPolling();
  try { await apiJson("/api/v1/terminal/sessions/" + id + "/close", {}); }
  catch (e) { /* 💡 終了済みでも画面は閉じる */ }
  termStatus("終了しました");
}
function stopTerminalPolling() {
  if (termTimer) clearInterval(termTimer);
  termTimer = null; termId = null;
  updateTermControls();
}
function termStatus(text) {
  const el = document.getElementById("term-status");
  if (el) el.textContent = text;
}
async function pollTerminal() {
  if (!termId || termPolling) return;
  termPolling = true;
  try {
    const data = await api("/api/v1/terminal/sessions/" + termId +
      "/output?since=" + termSince);
    termSince = data.next;
    if (data.data_b64) {
      const raw = atob(data.data_b64);
      const bytesArr = new Uint8Array(raw.length);
      for (let i = 0; i < raw.length; i += 1) {
        bytesArr[i] = raw.charCodeAt(i);
      }
      termFeed(new TextDecoder("utf-8").decode(bytesArr));
    }
    termPollErrors = 0;
    if (data.alive) termStatus(termRemainingText(data));
    if (!data.alive) {
      stopTerminalPolling();
      loadTermSessions();
      termStatus("セッション終了（終了コード " +
        (data.exit_code == null ? "?" : data.exit_code) + "）");
    }
  } catch (e) {
    termPollErrors += 1;
    if (termPollErrors >= 5) {
      stopTerminalPolling();
      termStatus("切断されました（セッション一覧から再接続できます）");
      loadTermSessions();
    } else {
      termStatus("通信エラー。再試行中…（" + termPollErrors + "/5）");
    }
  } finally {
    termPolling = false;
  }
}
async function sendTerminal(text) {
  if (!termId || !text) return;
  try {
    await apiJson("/api/v1/terminal/sessions/" + termId + "/input",
      {data: text});
    pollTerminal();
  } catch (e) { termStatus("送信失敗: " + e.message); }
}
async function resizeTerminal() {
  if (!termId) return;
  const size = termSize();
  termRows = size.rows; termCols = size.cols;
  try {
    await apiJson("/api/v1/terminal/sessions/" + termId + "/resize",
      size);
  } catch (e) { /* 💡 次回ポーリングで切断検知 */ }
}
function termKeydown(e) {
  if (!termId) return;
  const keys = {Enter: "\\r", Backspace: "\\u007f", Tab: "\\t",
    Escape: "\\u001b", ArrowUp: "\\u001b[A", ArrowDown: "\\u001b[B",
    ArrowRight: "\\u001b[C", ArrowLeft: "\\u001b[D",
    Home: "\\u001b[H", End: "\\u001b[F", Delete: "\\u001b[3~",
    PageUp: "\\u001b[5~", PageDown: "\\u001b[6~"};
  if (keys[e.key]) {
    e.preventDefault(); sendTerminal(keys[e.key]); return;
  }
  if (e.ctrlKey && e.key.length === 1) {
    e.preventDefault();
    sendTerminal(String.fromCharCode(
      e.key.toUpperCase().charCodeAt(0) - 64));
    return;
  }
  if (e.altKey && e.key.length === 1) {
    e.preventDefault(); sendTerminal("\\u001b" + e.key); return;
  }
  if (e.key.length === 1 && !e.metaKey) {
    e.preventDefault(); sendTerminal(e.key);
  }
}
// 📌 文字幅（全角・結合文字の近似）
function termCharWidth(ch) {
  const cp = ch.codePointAt(0);
  if (cp === 0x200d || (cp >= 0x300 && cp <= 0x36f) ||
      (cp >= 0xfe00 && cp <= 0xfe0f)) return 0;
  if ((cp >= 0x1100 && cp <= 0x115f) ||
      (cp >= 0x2e80 && cp <= 0xa4cf) ||
      (cp >= 0xac00 && cp <= 0xd7a3) ||
      (cp >= 0xf900 && cp <= 0xfaff) ||
      (cp >= 0xfe30 && cp <= 0xfe4f) ||
      (cp >= 0xff00 && cp <= 0xff60) ||
      (cp >= 0xffe0 && cp <= 0xffe6) ||
      (cp >= 0x1f300 && cp <= 0x1f64f) ||
      (cp >= 0x20000 && cp <= 0x3fffd)) return 2;
  return 1;
}
function termPutChar(ch) {
  const width = termCharWidth(ch);
  if (width === 0) {
    // 📌 結合文字は直前のセルへ付ける
    const line = termLines[termRow];
    if (line && termCol > 0 && line[termCol - 1]) {
      line[termCol - 1].ch += ch;
    }
    return;
  }
  if (termCol + width > termCols) { termRow += 1; termCol = 0; }
  while (termLines.length <= termRow) termLines.push([]);
  const line = termLines[termRow];
  while (line.length < termCol) line.push({ch: " ", style: ""});
  line[termCol] = {ch: ch, style: termStyle};
  if (width === 2) line[termCol + 1] = {ch: "", style: termStyle};
  termCol += width;
}
function termSgr(params) {
  const codes = params === "" ? [0] : params.split(";").map(Number);
  let style = termStyle;
  codes.forEach(function (code) {
    if (code === 0) style = "";
    else if (code === 1) style += "font-weight:700;";
    else if (code === 2) style += "opacity:.65;";
    else if (code === 4) style += "text-decoration:underline;";
    else if (code >= 30 && code <= 37) {
      style += "color:" + ANSI_COLORS[code - 30] + ";";
    } else if (code >= 90 && code <= 97) {
      style += "color:" + ANSI_COLORS[code - 90] + ";";
    } else if (code >= 40 && code <= 47) {
      style += "background:" + ANSI_COLORS[code - 40] + ";";
    } else if (code >= 100 && code <= 107) {
      style += "background:" + ANSI_COLORS[code - 100] + ";";
    }
  });
  termStyle = style;
}
// 🚃 カーソル位置報告（DSR応答）
function termCursorReport(privateMode) {
  const top = Math.max(0, termLines.length - termRows);
  const row = Math.max(1, Math.min(termRows, termRow - top + 1));
  const col = Math.max(1, Math.min(termCols, termCol + 1));
  return "\\u001b[" + (privateMode ? "?" : "") + row + ";" + col +
    (privateMode ? ";1" : "") + "R";
}
// 📌 CSI問い合わせへの応答
function termCsiReply(prefix, params, intermediate, cmd) {
  const nums = params.split(";")
    .map(function (v) { return parseInt(v, 10) || 0; });
  const n = nums[0] || 0;
  if (cmd === "n" && intermediate === "") {
    if (prefix === "" && n === 5) return "\\u001b[0n";
    if (prefix === "" && n === 6) return termCursorReport(false);
    if (prefix === "?" && n === 6) return termCursorReport(true);
    if (prefix === "?" && n === 15) return "\\u001b[?13n";
    if (prefix === "?" && n === 25) return "\\u001b[?20n";
    if (prefix === "?" && n === 26) return "\\u001b[?27;1;0;0n";
    return "";
  }
  if (cmd === "c" && intermediate === "") {
    if (prefix === "") return "\\u001b[?62;22c";
    if (prefix === ">") return "\\u001b[>0;0;0c";
    if (prefix === "=") return "\\u001bP!|00000000\\u001b\\\\";
    return "";
  }
  if (cmd === "q" && prefix === ">" && intermediate === "") {
    return "\\u001bP>|ServerPortal\\u001b\\\\";
  }
  if (cmd === "u" && prefix === "?" && intermediate === "") {
    return "\\u001b[?0u";
  }
  if (cmd === "p" && intermediate === "$") {
    // 📌 DECRQM: 未対応モードとして応答
    return "\\u001b[" + prefix + n + ";0$y";
  }
  if (cmd === "t" && prefix === "" && intermediate === "") {
    if (n === 11) return "\\u001b[1t";
    if (n === 13) return "\\u001b[3;0;0t";
    if (n === 14) {
      return "\\u001b[4;" + (termRows * 16) + ";" +
        (termCols * 7) + "t";
    }
    if (n === 15) {
      return "\\u001b[5;" + (termRows * 16) + ";" +
        (termCols * 7) + "t";
    }
    if (n === 18 || n === 19) {
      return "\\u001b[8;" + termRows + ";" + termCols + "t";
    }
    if (n === 20) return "\\u001b]LServerPortal\\u0007";
    if (n === 21) return "\\u001b]lServerPortal\\u0007";
  }
  return "";
}
// 📌 OSC問い合わせへの応答
function termOscReply(body, terminator) {
  const parts = body.split(";");
  const code = parts[0];
  const query = parts[parts.length - 1] === "?";
  if (!query) return "";
  const colors = {"10": "rgb:e6e6/eded/f3f3",
    "11": "rgb:0d0d/1111/1717", "12": "rgb:e6e6/eded/f3f3"};
  if (colors[code]) {
    return "\\u001b]" + code + ";" + colors[code] + terminator;
  }
  if (code === "4" && parts.length >= 3) {
    return "\\u001b]4;" + parts[1] + ";rgb:e6e6/eded/f3f3" +
      terminator;
  }
  if (code === "52") {
    // 📌 クリップボード内容は返さない（空で応答）
    return "\\u001b]52;" + (parts[1] || "c") + ";" + terminator;
  }
  return "";
}
// 📌 DCS問い合わせへの応答
function termDcsReply(body) {
  if (body.indexOf("+q") === 0) return "\\u001bP0+r\\u001b\\\\";
  if (body.indexOf("$q") === 0) return "\\u001bP0$r\\u001b\\\\";
  return "";
}
// 🎨 CSIの画面操作
function termCsiApply(prefix, params, intermediate, cmd) {
  const nums = params.split(";")
    .map(function (v) { return parseInt(v, 10) || 0; });
  const n = nums[0] || 0;
  const count = n || 1;
  if (cmd === "m" && prefix === "") termSgr(params);
  else if (cmd === "H" || cmd === "f") {
    termRow = Math.max(0, (nums[0] || 1) - 1);
    termCol = Math.max(0, (nums[1] || 1) - 1);
  } else if (cmd === "A") termRow = Math.max(0, termRow - count);
  else if (cmd === "B" || cmd === "e") termRow += count;
  else if (cmd === "C" || cmd === "a") {
    termCol = Math.min(termCols - 1, termCol + count);
  } else if (cmd === "D") termCol = Math.max(0, termCol - count);
  else if (cmd === "E") { termRow += count; termCol = 0; }
  else if (cmd === "F") {
    termRow = Math.max(0, termRow - count); termCol = 0;
  } else if (cmd === "G" || cmd === "`") {
    termCol = Math.max(0, (n || 1) - 1);
  } else if (cmd === "d") termRow = Math.max(0, (n || 1) - 1);
  else if (cmd === "J") {
    if (n >= 2) { termLines = [[]]; termRow = 0; termCol = 0; }
    else if (n === 1) {
      for (let r = 0; r < termRow; r += 1) termLines[r] = [];
      if (termLines[termRow]) {
        for (let c = 0; c <= termCol; c += 1) {
          termLines[termRow][c] = {ch: " ", style: ""};
        }
      }
    } else if (termLines[termRow]) {
      termLines.length = termRow + 1;
      termLines[termRow].length = termCol;
    }
  } else if (cmd === "K" && termLines[termRow]) {
    if (n === 0) termLines[termRow].length = termCol;
    else if (n === 1) {
      for (let c = 0; c <= termCol; c += 1) {
        termLines[termRow][c] = {ch: " ", style: ""};
      }
    } else if (n === 2) termLines[termRow] = [];
  } else if (cmd === "X" && termLines[termRow]) {
    for (let c = termCol; c < termCol + count; c += 1) {
      if (termLines[termRow][c]) {
        termLines[termRow][c] = {ch: " ", style: ""};
      }
    }
  } else if (cmd === "P" && termLines[termRow]) {
    termLines[termRow].splice(termCol, count);
  } else if (cmd === "@" && termLines[termRow]) {
    for (let c = 0; c < count; c += 1) {
      termLines[termRow].splice(termCol, 0, {ch: " ", style: ""});
    }
  } else if (cmd === "L") {
    for (let r = 0; r < count; r += 1) {
      termLines.splice(termRow, 0, []);
    }
  } else if (cmd === "M") termLines.splice(termRow, count);
  else if (cmd === "S") {
    termLines.splice(0, Math.min(count, termLines.length - 1));
    termRow = Math.max(0, termRow - count);
  } else if (cmd === "s" && prefix === "") {
    termSaved = {row: termRow, col: termCol, style: termStyle};
  } else if (cmd === "u" && prefix === "") {
    termRow = termSaved.row; termCol = termSaved.col;
    termStyle = termSaved.style;
  }
}
// 📌 出力の解釈と問い合わせ応答
function termFeed(text) {
  text = termPending + text;
  termPending = "";
  let replies = "";
  let i = 0;
  while (i < text.length) {
    const ch = text[i];
    if (ch === "\\u001b") {
      const rest = text.slice(i);
      if (rest.length === 1) { termPending = rest; break; }
      const kind = rest[1];
      if (kind === "[") {
        const m = rest.match(
          /^\\u001b\\[([0-9:;<=>?]*)([ -/]*)([@-~])/);
        if (!m) {
          if (/^\\u001b\\[[0-9:;<=>?]*[ -/]*$/.test(rest)) {
            termPending = rest; break;
          }
          i += 2; continue;
        }
        const raw = m[1];
        const prefixMatch = raw.match(/^[<=>?]/);
        const prefix = prefixMatch ? prefixMatch[0] : "";
        const params = prefix ? raw.slice(1) : raw;
        replies += termCsiReply(prefix, params, m[2], m[3]);
        termCsiApply(prefix, params, m[2], m[3]);
        i += m[0].length; continue;
      }
      if (kind === "]" || kind === "P" || kind === "X" ||
          kind === "^" || kind === "_") {
        const isOsc = kind === "]";
        let end = -1, termLen = 0, terminator = "\\u0007";
        for (let j = 2; j < rest.length; j += 1) {
          if (isOsc && rest[j] === "\\u0007") {
            end = j; termLen = 1; terminator = "\\u0007"; break;
          }
          if (rest[j] === "\\u001b" && rest[j + 1] === "\\\\") {
            end = j; termLen = 2; terminator = "\\u001b\\\\"; break;
          }
        }
        if (end < 0) {
          if (rest.length <= 65536) { termPending = rest; break; }
          i = text.length; break;
        }
        const body = rest.slice(2, end);
        if (isOsc) replies += termOscReply(body, terminator);
        else if (kind === "P") replies += termDcsReply(body);
        i += end + termLen; continue;
      }
      if ("()*+#%".indexOf(kind) >= 0) {
        if (rest.length < 3) { termPending = rest; break; }
        i += 3; continue;
      }
      if (kind === "7") {
        termSaved = {row: termRow, col: termCol, style: termStyle};
      } else if (kind === "8") {
        termRow = termSaved.row; termCol = termSaved.col;
        termStyle = termSaved.style;
      } else if (kind === "D") termRow += 1;
      else if (kind === "E") { termRow += 1; termCol = 0; }
      else if (kind === "M") termRow = Math.max(0, termRow - 1);
      else if (kind === "c") {
        termLines = [[]]; termRow = 0; termCol = 0; termStyle = "";
      } else if (kind === "Z") replies += "\\u001b[?62;22c";
      i += 2; continue;
    }
    if (ch === "\\n") { termRow += 1; termCol = 0; }
    else if (ch === "\\r") termCol = 0;
    else if (ch === "\\u0008") termCol = Math.max(0, termCol - 1);
    else if (ch === "\\t") {
      termCol = Math.min(termCols - 1, termCol + 8 - (termCol % 8));
    } else if (ch >= " ") {
      // 📌 サロゲートペアは1文字として扱う
      const cp = text.codePointAt(i);
      const full = String.fromCodePoint(cp);
      termPutChar(full);
      i += full.length - 1;
    }
    i += 1;
  }
  if (termLines.length > 2000) {
    const drop = termLines.length - 2000;
    termLines.splice(0, drop);
    termRow = Math.max(0, termRow - drop);
    termSaved.row = Math.max(0, termSaved.row - drop);
  }
  renderTerminal();
  if (replies) sendTerminal(replies);
  return replies;
}
function renderTerminal() {
  const el = document.getElementById("term-screen");
  if (!el) return;
  el.classList.remove("idle");
  el.innerHTML = termLines.map(function (line) {
    let html = "", current = null;
    line.forEach(function (cell) {
      if (cell.style !== current) {
        if (current) html += "</span>";
        if (cell.style) {
          html += '<span style="' + esc(cell.style) + '">';
        }
        current = cell.style;
      }
      html += esc(cell.ch);
    });
    if (current) html += "</span>";
    return html;
  }).join("\\n");
  if (!termScrollLock) el.scrollTop = el.scrollHeight;
}
// 📁 ファイルマネージャー
let fileRoot = 0, filePath = "", fileEntries = [];
function initFiles() {
  const roots = features.files.roots || [];
  document.getElementById("files-body").innerHTML =
    '<div class="row toolbar"><label>ルート <select id="file-root">' +
    roots.map(function (r) {
      return '<option value="' + esc(r.id) + '">' + esc(r.name) +
        "（" + esc(r.path || "") + "）</option>";
    }).join("") + "</select></label>" +
    '<label><input type="checkbox" id="file-hidden"> 隠しファイル</label>' +
    '<label>並び <select id="file-sort"><option value="name">名前 ↑</option>' +
    '<option value="size">サイズ ↓</option><option value="mtime">更新日時 ↓</option>' +
    '</select></label>' +
    '<input type="search" id="file-filter" placeholder="絞り込み" aria-label="絞り込み">' +
    '<button type="button" class="sub" id="file-reload">一覧を再読込</button>' +
    '<button type="button" class="sub" id="file-copy-path">現在パスをコピー</button>' +
    '<span class="muted" id="file-count"></span>' +
    '<input type="search" id="file-search" placeholder="配下を再帰検索" aria-label="再帰検索">' +
    '<button type="button" class="sub" id="file-search-btn">検索</button></div>' +
    '<div class="drop-zone" id="file-drop">ここへファイルをドラッグ＆ドロップでアップロード（複数可、1件あたり上限 ' +
    bytes(features.files.max_upload_bytes || 0) +
    '、同名は確認してから上書き）</div>' +
    '<div class="row crumbs" id="file-crumbs" aria-label="現在の場所"></div>' +
    '<div class="row" id="file-actions"></div>' +
    '<div class="scroll" id="file-list"></div>' +
    '<div id="file-editor"></div>';
  document.getElementById("file-root").addEventListener("change", function () {
    fileRoot = Number(this.value); filePath = ""; loadFiles();
  });
  ["file-hidden", "file-sort"].forEach(function (id) {
    document.getElementById(id).addEventListener("change", loadFiles);
  });
  document.getElementById("file-filter").addEventListener("input",
    renderFileList);
  document.getElementById("file-reload").addEventListener("click", loadFiles);
  document.getElementById("file-copy-path").addEventListener("click",
    async function () {
      const root = (features.files.roots || [])[fileRoot] || {};
      const full = (root.path || "") +
        (filePath ? "/" + filePath : "");
      try { await navigator.clipboard.writeText(full); } catch (e) {}
    });
  document.getElementById("file-search-btn").addEventListener("click",
    searchFiles);
  document.getElementById("file-search").addEventListener("keydown",
    function (e) { if (e.key === "Enter") searchFiles(); });
  const drop = document.getElementById("file-drop");
  ["dragenter", "dragover"].forEach(function (name) {
    drop.addEventListener(name, function (e) {
      e.preventDefault(); drop.classList.add("over");
    });
  });
  ["dragleave", "drop"].forEach(function (name) {
    drop.addEventListener(name, function (e) {
      e.preventDefault(); drop.classList.remove("over");
    });
  });
  drop.addEventListener("drop", function (e) {
    uploadFiles(Array.from(e.dataTransfer.files || []));
  });
  renderFileActions();
}
function renderFileActions() {
  const box = document.getElementById("file-actions");
  if (!box) return;
  if (!features.files.allow_write) {
    box.innerHTML = '<span class="muted">閲覧のみ（allow_write = false）</span>';
    return;
  }
  box.innerHTML =
    '<button type="button" class="sub" id="file-mkdir">フォルダ作成</button>' +
    '<button type="button" class="sub" id="file-new">新規テキスト</button>' +
    '<label class="muted">アップロード <input type="file" id="file-upload" multiple></label>' +
    '<button type="button" class="sub danger" id="file-bulk-delete">選択を削除</button>' +
    '<span class="muted" id="file-upload-status"></span>';
  document.getElementById("file-mkdir").addEventListener("click",
    async function () {
      const name = prompt("フォルダ名");
      if (!name) return;
      await fileOp("/api/v1/files/mkdir",
        {root: fileRoot, path: joinPath(filePath, name)});
    });
  document.getElementById("file-new").addEventListener("click", function () {
    const name = prompt("ファイル名");
    if (name) openEditor(joinPath(filePath, name), "", true);
  });
  document.getElementById("file-upload").addEventListener("change",
    function () {
      uploadFiles(Array.from(this.files || []));
      this.value = "";
    });
  document.getElementById("file-bulk-delete").addEventListener("click",
    async function () {
      const checked = Array.from(document.querySelectorAll(
        "[data-select]:checked"));
      if (!checked.length) { showToast("選択がありません"); return; }
      if (!confirm(checked.length +
          " 件を削除しますか？（ゴミ箱へ移動します）")) return;
      for (const box of checked) {
        const entry = fileEntries[Number(box.dataset.select)];
        await apiJson("/api/v1/files/delete", {root: fileRoot,
          path: joinPath(filePath, entry.name), confirm: true,
          recursive: entry.type === "dir"})
          .catch(function (e) { showToast(entry.name + ": " + e.message); });
      }
      loadFiles();
    });
}
async function uploadFiles(files) {
  if (!files.length) return;
  if (!features.files.allow_write) {
    showToast("書き込みは許可されていません"); return;
  }
  const status = document.getElementById("file-upload-status");
  let done = 0;
  for (const file of files) {
    if (status) {
      status.textContent = "アップロード中 " + (done + 1) + "/" +
        files.length + ": " + file.name;
    }
    const url = "/api/v1/files/upload?root=" + fileRoot +
      "&path=" + encodeURIComponent(filePath) +
      "&name=" + encodeURIComponent(file.name);
    let res = await fetch(url, {method: "POST",
      headers: {"X-CSRF-Token": csrfToken}, body: file});
    if (res.status === 409 &&
        confirm(file.name + " は既にあります。上書きしますか？")) {
      res = await fetch(url + "&overwrite=1", {method: "POST",
        headers: {"X-CSRF-Token": csrfToken}, body: file});
    }
    const data = await res.json().catch(function () { return {}; });
    if (!res.ok) {
      showToast("アップロード失敗: " + file.name + " " +
        (data.message || res.status));
    }
    done += 1;
  }
  if (status) status.textContent = done + " 件処理しました";
  loadFiles();
}
async function searchFiles() {
  const query = document.getElementById("file-search").value.trim();
  if (!query) { loadFiles(); return; }
  const hidden = document.getElementById("file-hidden").checked;
  try {
    const data = await api("/api/v1/files/search?root=" + fileRoot +
      "&path=" + encodeURIComponent(filePath) +
      "&q=" + encodeURIComponent(query) +
      "&show_hidden=" + (hidden ? "1" : "0"));
    const results = data.results || [];
    let html = "<p class=muted>検索結果 " + results.length + " 件" +
      (data.truncated ? "（上限で打ち切り）" : "") +
      ' <button type="button" class="sub" id="file-search-clear">' +
      "一覧へ戻る</button></p><table><thead><tr><th scope=col>パス</th>" +
      "<th scope=col>種別</th><th scope=col class=num>サイズ</th>" +
      "<th scope=col>操作</th></tr></thead><tbody>";
    results.forEach(function (e, idx) {
      html += "<tr><td>" + esc(e.path) + "</td><td>" + esc(e.type) +
        '</td><td class="num">' +
        (e.type === "file" ? bytes(e.size) : "—") + "</td><td>" +
        '<button type="button" class="sub" data-search-open="' + idx +
        '">開く</button></td></tr>';
    });
    const list = document.getElementById("file-list");
    list.innerHTML = html + "</tbody></table>" +
      (results.length ? "" : '<p class="empty">見つかりませんでした。</p>');
    document.getElementById("file-search-clear")
      .addEventListener("click", loadFiles);
    list.querySelectorAll("[data-search-open]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        const entry = results[Number(btn.dataset.searchOpen)];
        if (entry.type === "dir") {
          filePath = entry.path; loadFiles();
        } else {
          openFile(entry.path);
        }
      });
    });
  } catch (e) { showToast("検索失敗: " + e.message); }
}
function joinPath(base, name) {
  return base ? base + "/" + name : name;
}
async function fileOp(path, payload) {
  try {
    await apiJson(path, payload);
    loadFiles();
  } catch (e) { showToast("失敗: " + e.message); }
}
async function loadFiles() {
  if (!features.files.enabled ||
      !document.getElementById("file-list")) return;
  const hidden = document.getElementById("file-hidden").checked;
  const sort = document.getElementById("file-sort").value;
  try {
    const data = await api("/api/v1/files/list?root=" + fileRoot +
      "&path=" + encodeURIComponent(filePath) +
      "&show_hidden=" + (hidden ? "1" : "0") + "&sort=" + sort);
    fileEntries = data.entries || [];
    renderCrumbs();
    renderFileList();
  } catch (e) {
    document.getElementById("file-list").innerHTML =
      '<p class="state-box ng">一覧を取得できません: ' +
      esc(e.message) + "</p>";
  }
}
function renderCrumbs() {
  const parts = filePath ? filePath.split("/") : [];
  const root = (features.files.roots || [])[fileRoot] || {};
  const fullPath = (root.path || "") + (filePath ? "/" + filePath : "");
  let html = '<button type="button" class="sub" data-crumb="">ルート</button>';
  let acc = "";
  parts.forEach(function (part) {
    acc = joinPath(acc, part);
    html += " / " + '<button type="button" class="sub" data-crumb="' +
      esc(acc) + '">' + esc(part) + "</button>";
  });
  html += ' <span class="muted">現在地: <code>' + esc(fullPath) +
    "</code></span>";
  const box = document.getElementById("file-crumbs");
  box.innerHTML = html;
  box.querySelectorAll("[data-crumb]").forEach(function (btn) {
    btn.addEventListener("click", function () {
      filePath = btn.dataset.crumb; loadFiles();
    });
  });
}
function relativeTime(mtime) {
  const diff = Date.now() / 1000 - mtime;
  if (diff < 60) return "たった今";
  if (diff < 3600) return Math.floor(diff / 60) + "分前";
  if (diff < 86400) return Math.floor(diff / 3600) + "時間前";
  if (diff < 86400 * 30) return Math.floor(diff / 86400) + "日前";
  return new Date(mtime * 1000).toLocaleDateString();
}
function fileIcon(e) {
  if (e.type === "dir") return "📁 ";
  if (e.type === "symlink") return "🔗 ";
  if (/\\.(png|jpe?g|gif|webp|bmp)$/i.test(e.name)) return "🖼️ ";
  if (/\\.(log|txt|md|json|toml|ya?ml)$/i.test(e.name)) return "📄 ";
  if (/backup/i.test(e.name)) return "🗄️ ";
  return "📄 ";
}
function renderFileList() {
  const filter = (document.getElementById("file-filter").value || "")
    .toLowerCase();
  const entries = fileEntries.filter(function (e) {
    return !filter || e.name.toLowerCase().indexOf(filter) >= 0;
  });
  const countBox = document.getElementById("file-count");
  if (countBox) {
    countBox.textContent = entries.length + " 件表示 / 全 " +
      fileEntries.length + " 件";
  }
  let html = "<table><thead><tr><th scope=col>選択</th><th scope=col>名前</th><th scope=col>種別</th>" +
    "<th scope=col class=num>サイズ</th><th scope=col>更新日時</th><th scope=col>所有者</th><th scope=col>権限</th>" +
    "<th scope=col>操作</th></tr></thead><tbody>";
  if (filePath) {
    html += '<tr><td></td><td><button type="button" class="sub" id="file-up">..（上へ）</button></td>' +
      "<td>dir</td><td>—</td><td>—</td><td>—</td><td>—</td><td></td></tr>";
  }
  entries.forEach(function (e, idx) {
    const isDir = e.type === "dir" ||
      (e.type === "symlink" && e.link_target_type === "dir");
    html += '<tr><td><input type="checkbox" data-select="' + idx +
      '" aria-label="選択"></td><td>' + fileIcon(e) + (isDir
      ? '<button type="button" class="file-name" data-open="' + idx +
        '">' + esc(e.name) + "/</button>"
      : esc(e.name)) + '</td><td><span class="badge plain">' +
      esc(e.type) + '</span></td><td class="num">' +
      (e.type === "file" ? bytes(e.size)
        : (e.children != null ? e.children + " 件" : "—")) +
      '</td><td title="' +
      esc(new Date(e.mtime * 1000).toLocaleString()) + '">' +
      esc(relativeTime(e.mtime)) + "</td><td>" +
      esc(e.owner || "—") + "</td><td>" +
      esc(e.mode) + "</td><td>";
    if (e.type === "file" || e.type === "symlink") {
      html += '<button type="button" class="sub" data-edit="' + idx +
        '">開く</button>' +
        '<button type="button" class="sub" data-dl="' + idx +
        '">DL</button>';
    }
    if (features.files.allow_write) {
      html += '<button type="button" class="sub" data-rename="' + idx +
        '">名前変更</button>' +
        '<button type="button" class="sub" data-copy="' + idx +
        '">コピー</button>' +
        '<button type="button" class="sub danger" data-delete="' + idx +
        '">削除</button>' +
        (filePath.indexOf(".serverportal-trash") === 0
          ? '<button type="button" class="sub danger" data-permanent="' + idx +
            '">完全削除</button>' : "");
    }
    html += "</td></tr>";
  });
  document.getElementById("file-list").innerHTML =
    html + "</tbody></table>" +
    (entries.length ? "" : '<p class="empty">項目がありません。</p>');
  const up = document.getElementById("file-up");
  if (up) up.addEventListener("click", function () {
    filePath = filePath.split("/").slice(0, -1).join("/");
    loadFiles();
  });
  const list = document.getElementById("file-list");
  list.querySelectorAll("[data-open]").forEach(function (btn) {
    btn.addEventListener("click", function () {
      filePath = joinPath(filePath,
        entries[Number(btn.dataset.open)].name);
      loadFiles();
    });
  });
  list.querySelectorAll("[data-edit]").forEach(function (btn) {
    btn.addEventListener("click", function () {
      openFile(joinPath(filePath,
        entries[Number(btn.dataset.edit)].name));
    });
  });
  list.querySelectorAll("[data-dl]").forEach(function (btn) {
    btn.addEventListener("click", function () {
      const path = joinPath(filePath,
        entries[Number(btn.dataset.dl)].name);
      location.href = "/api/v1/files/download?root=" + fileRoot +
        "&path=" + encodeURIComponent(path);
    });
  });
  list.querySelectorAll("[data-rename]").forEach(function (btn) {
    btn.addEventListener("click", async function () {
      const entry = entries[Number(btn.dataset.rename)];
      const name = prompt("新しい名前", entry.name);
      if (!name || name === entry.name) return;
      await fileOp("/api/v1/files/rename", {root: fileRoot,
        path: joinPath(filePath, entry.name),
        new_path: joinPath(filePath, name)});
    });
  });
  list.querySelectorAll("[data-copy]").forEach(function (btn) {
    btn.addEventListener("click", async function () {
      const entry = entries[Number(btn.dataset.copy)];
      const dest = prompt("コピー先パス（ルートからの相対パス）",
        joinPath(filePath, entry.name + ".copy"));
      if (!dest) return;
      await fileOp("/api/v1/files/copy", {root: fileRoot,
        path: joinPath(filePath, entry.name), new_path: dest});
    });
  });
  list.querySelectorAll("[data-permanent]").forEach(function (btn) {
    btn.addEventListener("click", async function () {
      const entry = entries[Number(btn.dataset.permanent)];
      if (!confirm(entry.name +
          " を完全削除しますか？（戻せません）")) return;
      try {
        await apiJsonWithReauth("/api/v1/files/delete",
          {root: fileRoot, path: joinPath(filePath, entry.name),
           confirm: true, recursive: entry.type === "dir",
           permanent: true});
        loadFiles();
      } catch (e) { showToast("失敗: " + e.message); }
    });
  });
  list.querySelectorAll("[data-delete]").forEach(function (btn) {
    btn.addEventListener("click", async function () {
      const entry = entries[Number(btn.dataset.delete)];
      const recursive = entry.type === "dir";
      if (!confirm(entry.name + " を削除しますか？" +
          (recursive ? "（中身ごとゴミ箱へ移動します）" : ""))) return;
      await fileOp("/api/v1/files/delete", {root: fileRoot,
        path: joinPath(filePath, entry.name),
        confirm: true, recursive: recursive});
    });
  });
}
async function openFile(path) {
  if (/\\.(png|jpe?g|gif|webp|bmp)$/i.test(path)) {
    const box = document.getElementById("file-editor");
    box.innerHTML = "<h3>" + esc(path) + "</h3>" +
    '<p class="editor-meta" id="editor-meta"></p>' +
      '<div class="file-preview"><img alt="' + esc(path) +
      '" src="/api/v1/files/preview?root=' + fileRoot + "&path=" +
      encodeURIComponent(path) + '"></div>' +
      '<div class="row"><button type="button" class="sub" ' +
      'id="preview-close">閉じる</button></div>';
    document.getElementById("preview-close").addEventListener("click",
      function () { box.innerHTML = ""; });
    box.scrollIntoView({behavior: "smooth"});
    return;
  }
  try {
    const data = await api("/api/v1/files/read?root=" + fileRoot +
      "&path=" + encodeURIComponent(path));
    openEditor(path, data.content, false);
  } catch (e) {
    if (e.status === 413 && confirm(
        "編集上限を超えています。末尾だけ表示しますか？")) {
      try {
        const tail = await api("/api/v1/files/tail?root=" + fileRoot +
          "&path=" + encodeURIComponent(path) + "&bytes=262144");
        openEditor(path + "（末尾表示・編集不可）", tail.content,
          false, true);
        return;
      } catch (e2) { showToast("開けません: " + e2.message); return; }
    }
    showToast("開けません: " + e.message);
  }
}
function openEditor(path, content, isNew, readonly) {
  const box = document.getElementById("file-editor");
  box.innerHTML = "<h3>" + esc(path) + "</h3>" +
    '<p class="editor-meta" id="editor-meta"></p>' +
    '<textarea class="editor" id="editor-text" aria-label="ファイル編集"></textarea>' +
    '<div class="row">' +
    (features.files.allow_write && !readonly
      ? '<button type="button" id="editor-save">保存 (Ctrl+S)</button>' : "") +
    '<button type="button" class="sub" id="editor-close">閉じる</button></div>';
  const editor = document.getElementById("editor-text");
  editor.value = content;
  editor.readOnly = !!readonly;
  const meta = document.getElementById("editor-meta");
  function updateMeta(dirty) {
    meta.textContent = content.split("\\n").length + " 行 / " +
      bytes(new Blob([editor.value]).size) +
      (dirty ? " / 未保存の変更あり" : "");
  }
  updateMeta(false);
  editor.addEventListener("input", function () { updateMeta(true); });
  editor.addEventListener("keydown", function (e) {
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "s") {
      e.preventDefault();
      const saveBtn = document.getElementById("editor-save");
      if (saveBtn) saveBtn.click();
    }
    if (e.key === "Tab") {
      e.preventDefault();
      const start = editor.selectionStart;
      editor.setRangeText("  ", start, editor.selectionEnd, "end");
      updateMeta(true);
    }
  });
  document.getElementById("editor-close").addEventListener("click",
    function () { box.innerHTML = ""; });
  const save = document.getElementById("editor-save");
  if (save) save.addEventListener("click", async function () {
    try {
      await apiJson("/api/v1/files/write", {root: fileRoot, path: path,
        content: document.getElementById("editor-text").value,
        overwrite: !isNew});
      showToast("保存しました", "ok");
      updateMeta(false);
      loadFiles();
    } catch (e) { showToast("保存失敗: " + e.message, "ng"); }
  });
  box.scrollIntoView({behavior: "smooth"});
}
// 📌 Docker
async function renderDockerDisabled() {
  const box = document.getElementById("docker-banner");
  let statusText = "状態を確認中…";
  try {
    const info = await api("/api/v1/docker/status");
    statusText = info.available
      ? "Dockerデーモンは稼働中です（" + info.version +
        "、コンテナ " + info.containers + " 件）。Portal側の機能だけ無効です。"
      : "Dockerデーモンへ接続できません（" +
        (info.error || "理由不明") + "）。";
  } catch (e) { statusText = "状態を取得できませんでした。"; }
  if (box) {
    box.innerHTML = '<div class="empty docker-disabled"><p><strong>' +
      "コンテナ機能は無効です。</strong></p><p>" + esc(statusText) +
      "</p><p>管理者パスワード: " +
      (features.password_set ? "設定済み" : "未設定（有効化には必須）") +
      "</p><p>有効化手順:</p><ol>" +
      "<li>設定ファイル（通常 /etc/serverportal-serverguard/" +
      "serverportal.toml）に下の設定例を追加</li>" +
      "<li>Portalを再起動（systemctl restart serverportal）</li>" +
      "<li>この画面を再読み込みして状態を確認</li></ol>" +
      '<pre id="docker-config-example">[docker]\\nenabled = true\\n' +
      "allow_actions = false  # 操作も許可する場合だけ true</pre>" +
      '<button type="button" class="sub" id="docker-config-copy">' +
      "設定例をコピー</button></div>";
    const copy = document.getElementById("docker-config-copy");
    if (copy) copy.addEventListener("click", async function () {
      try {
        await navigator.clipboard.writeText(
          document.getElementById("docker-config-example").textContent);
      } catch (e) {}
    });
  }
}
function initDocker() {
  document.getElementById("docker-body").innerHTML =
    '<div class="row toolbar"><button type="button" class="sub" id="docker-reload">再読み込み</button>' +
    '<input type="search" id="docker-filter" placeholder="絞り込み" aria-label="コンテナ絞り込み">' +
    '<label class="muted"><input type="checkbox" id="docker-running-only"> 稼働中のみ</label>' +
    '<label class="muted">ログ行数 <select id="docker-log-tail">' +
    '<option>100</option><option selected>200</option><option>500</option>' +
    '<option>1000</option></select></label>' +
    '<label class="muted"><input type="checkbox" id="docker-log-ts"> 時刻付き</label>' +
    '<span class="muted" id="docker-status"></span></div>' +
    '<div id="docker-banner"></div><div id="docker-summary"></div>' +
    '<div id="docker-containers"></div><div id="docker-detail"></div>' +
    "<h3>イメージ</h3>" + '<div class="scroll" id="docker-images">' +
    '<p class="empty">なし</p></div>' +
    "<h3>ボリューム / ネットワーク</h3>" +
    '<div class="scroll" id="docker-volumes">' +
    '<p class="empty">なし</p></div>' +
    '<div class="scroll" id="docker-networks">' +
    '<p class="empty">なし</p></div>';
  if (!features.docker.enabled) {
    ["docker-reload", "docker-filter", "docker-running-only",
     "docker-log-tail", "docker-log-ts"].forEach(function (id) {
      document.getElementById(id).disabled = true;
    });
  }
  document.getElementById("docker-reload").addEventListener("click",
    loadDocker);
  document.getElementById("docker-filter").addEventListener("input",
    loadDocker);
  document.getElementById("docker-running-only")
    .addEventListener("change", loadDocker);
}
async function loadDocker() {
  if (!features.docker.enabled ||
      !document.getElementById("docker-containers")) return;
  const status = document.getElementById("docker-status");
  try {
    const info = await api("/api/v1/docker/status")
      .catch(function () { return null; });
    const banner = document.getElementById("docker-banner");
    if (banner && info) {
      banner.innerHTML = info.available
        ? '<p class="state-box ok">Docker ' + esc(info.version) +
          " / コンテナ " + esc(info.containers) + " 件（稼働中 " +
          esc(info.running) + " 件）" +
          (info.allow_actions ? "" : " / 操作は無効（allow_actions=false）") +
          "</p>"
        : '<p class="state-box warn">Dockerデーモンへ接続できません: ' +
          esc(info.error || "理由不明") +
          "。Dockerが停止中なら、この表示のままで問題ありません。</p>";
      if (!info.available) {
        document.getElementById("docker-containers").innerHTML = "";
        status.textContent = "";
        return;
      }
    }
    const data = await api("/api/v1/docker/containers");
    const stats = await api("/api/v1/docker/stats")
      .catch(function () { return {stats: []}; });
    const byName = {};
    (stats.stats || []).forEach(function (s) { byName[s.name] = s; });
    const filter = (document.getElementById("docker-filter").value || "")
      .toLowerCase();
    const runningOnly =
      document.getElementById("docker-running-only").checked;
    const containers = (data.containers || []).filter(function (c) {
      if (runningOnly && String(c.state).toLowerCase() !== "running") {
        return false;
      }
      return !filter || (c.name + " " + c.image + " " + c.state)
        .toLowerCase().indexOf(filter) >= 0;
    });
    let html = "<table><thead><tr><th scope=col>名前</th><th scope=col>イメージ</th>" +
      "<th scope=col>状態</th><th scope=col>稼働</th><th scope=col>ポート</th>" +
      "<th scope=col>ネットワーク</th><th scope=col class=num>CPU</th>" +
      "<th scope=col class=num>メモリ</th><th scope=col>操作</th></tr></thead><tbody>";
    containers.forEach(function (c, idx) {
      const s = byName[c.name] || {};
      const running = String(c.state).toLowerCase() === "running";
      html += "<tr><td>" + esc(c.name) + "</td><td>" + esc(c.image) +
        '</td><td><span class="badge ' + (running ? "ok" : "warn") +
        '">' + esc(c.state) + "</span><div class=muted>" +
        esc(c.status) +
        (c.health ? " / health: " + esc(c.health) : "") +
        '</div></td><td>' + esc(c.running_for || "—") +
        '</td><td class="mono">' + esc(c.ports) +
        "</td><td>" + esc(c.networks || "—") +
        '</td><td class="num">' + esc(s.cpu_percent || "—") +
        '</td><td class="num">' + esc(s.memory_usage || "—") +
        "</td><td>" +
        '<button type="button" class="sub" data-inspect="' + idx +
        '">詳細</button>' +
        '<button type="button" class="sub" data-logs="' + idx +
        '">ログ</button>';
      if (features.docker.allow_actions) {
        ["start", "stop", "restart"].forEach(function (action) {
          const disabled = (action === "start" && running) ||
            (action !== "start" && !running);
          html += '<button type="button" data-docker-action="' + action +
            '" data-idx="' + idx + '"' +
            (action === "stop" ? ' class="danger sub"' : ' class="sub"') +
            (disabled ? " disabled" : "") + ">" +
            action + "</button>";
        });
      }
      html += "</td></tr>";
    });
    const allContainers = data.containers || [];
    const runningCount = allContainers.filter(function (c) {
      return String(c.state).toLowerCase() === "running";
    }).length;
    const healthyCount = allContainers.filter(function (c) {
      return c.health === "healthy";
    }).length;
    const dockerKpi = function (label, value, sub, cls) {
      return '<div class="kpi ' + (cls || "") + '"><div class="k">' +
        esc(label) + '</div><div class="v">' + esc(value) +
        '</div><div class="s">' + esc(sub || "") + "</div></div>";
    };
    document.getElementById("docker-summary").innerHTML =
      '<div class="docker-summary">' +
      dockerKpi("コンテナ", allContainers.length + " 件",
        "表示中 " + containers.length + " 件") +
      dockerKpi("稼働中", runningCount + " 件", "running", "ok") +
      dockerKpi("healthy", healthyCount + " 件", "healthcheck") +
      dockerKpi("操作", features.docker.allow_actions ? "有効" : "無効",
        "確認＋再認証＋監査ログ付き") + "</div>";
    document.getElementById("docker-containers").innerHTML =
      '<div class="scroll">' + html + "</tbody></table></div>" +
      (containers.length ? "" :
        '<p class="empty">条件に合うコンテナがありません。</p>');
    status.textContent = "更新 " + new Date().toLocaleTimeString();
    bindDockerButtons(containers);
    loadDockerLists();
  } catch (e) {
    status.textContent = "";
    document.getElementById("docker-containers").innerHTML =
      '<p class="state-box warn">Docker を利用できません: ' +
      esc(e.message) + "</p>";
  }
}
function bindDockerButtons(containers) {
  const box = document.getElementById("docker-containers");
  box.querySelectorAll("[data-inspect]").forEach(function (btn) {
    btn.addEventListener("click", async function () {
      const c = containers[Number(btn.dataset.inspect)];
      try {
        const data = await api("/api/v1/docker/containers/" +
          encodeURIComponent(c.id || c.name) + "/inspect");
        showDockerDetail(c.name + " 詳細",
          JSON.stringify(data, null, 2));
      } catch (e) { showToast("取得失敗: " + e.message, "ng"); }
    });
  });
  box.querySelectorAll("[data-logs]").forEach(function (btn) {
    btn.addEventListener("click", async function () {
      const c = containers[Number(btn.dataset.logs)];
      try {
        const tail = document.getElementById("docker-log-tail").value;
        const ts = document.getElementById("docker-log-ts").checked;
        const data = await api("/api/v1/docker/containers/" +
          encodeURIComponent(c.id || c.name) + "/logs?tail=" + tail +
          (ts ? "&timestamps=1" : ""));
        showDockerDetail(c.name + " ログ",
          (data.lines || []).join("\\n") || "（ログなし）");
      } catch (e) { showToast("取得失敗: " + e.message, "ng"); }
    });
  });
  box.querySelectorAll("[data-docker-action]").forEach(function (btn) {
    btn.addEventListener("click", async function () {
      const c = containers[Number(btn.dataset.idx)];
      const action = btn.dataset.dockerAction;
      if (!confirm(c.name + " を " + action + " しますか？")) return;
      try {
        await apiJsonWithReauth("/api/v1/docker/containers/" +
          encodeURIComponent(c.id || c.name) + "/action",
          {action: action, confirm: true});
        loadDocker();
      } catch (e) { showToast("操作失敗: " + e.message, "ng"); }
    });
  });
}
function showDockerDetail(title, text) {
  const box = document.getElementById("docker-detail");
  box.innerHTML = "<h3>" + esc(title) + "</h3>" +
    '<div class="row"><button type="button" class="sub" ' +
    'id="docker-detail-copy">コピー</button>' +
    '<button type="button" class="sub" id="docker-detail-close">' +
    '閉じる</button></div><pre class="log-view"></pre>';
  box.querySelector("pre").innerHTML = ansiHtml(text);
  document.getElementById("docker-detail-copy")
    .addEventListener("click", async function () {
      try { await navigator.clipboard.writeText(stripAnsi(text)); }
      catch (e) {}
    });
  document.getElementById("docker-detail-close")
    .addEventListener("click", function () { box.innerHTML = ""; });
  box.scrollIntoView({behavior: "smooth"});
}
async function loadDockerLists() {
  try {
    const images = await api("/api/v1/docker/images");
    document.getElementById("docker-images").innerHTML =
      (images.images || []).length
      ? "<table><thead><tr><th scope=col>リポジトリ</th><th scope=col>タグ</th>" +
      "<th scope=col>サイズ</th><th scope=col>作成日時</th></tr></thead><tbody>" +
      (images.images || []).map(function (im) {
        return "<tr><td>" + esc(im.repository) + "</td><td>" +
          esc(im.tag) + "</td><td>" + esc(im.size) + "</td><td>" +
          esc(im.created_at) + "</td></tr>";
      }).join("") + "</tbody></table>"
      : '<p class="empty">なし</p>';
  } catch (e) { /* 💡 コンテナ側でエラー表示済み */ }
  try {
    const volumes = await api("/api/v1/docker/volumes");
    document.getElementById("docker-volumes").innerHTML =
      (volumes.volumes || []).length
      ? "<table><thead><tr><th scope=col>ボリューム</th><th scope=col>ドライバ</th>" +
      "</tr></thead><tbody>" + (volumes.volumes || []).map(function (v) {
        return "<tr><td>" + esc(v.name) + "</td><td>" + esc(v.driver) +
          "</td></tr>";
      }).join("") + "</tbody></table>"
      : '<p class="empty">なし</p>';
    const networks = await api("/api/v1/docker/networks");
    document.getElementById("docker-networks").innerHTML =
      (networks.networks || []).length
      ? "<table><thead><tr><th scope=col>ネットワーク</th><th scope=col>ドライバ</th>" +
      "<th scope=col>スコープ</th></tr></thead><tbody>" +
      (networks.networks || []).map(function (n) {
        return "<tr><td>" + esc(n.name) + "</td><td>" + esc(n.driver) +
          "</td><td>" + esc(n.scope) + "</td></tr>";
      }).join("") + "</tbody></table>"
      : '<p class="empty">なし</p>';
  } catch (e) { /* 💡 同上 */ }
}
let autoRefresh = true;
// 📌 全体更新（並列取得・一部失敗でも他を表示）
async function refresh() {
  const jobs = [
    ["概要", api("/api/v1/summary")],
    ["サービス", api("/api/v1/services")],
    ["電源", api("/api/v1/power/status")],
    ["履歴", api("/api/v1/history?hours=" + historyHours)],
    ["監査ログ", api("/api/v1/audit?limit=50")],
    ["更新確認", api("/api/v1/update-check")]
  ];
  const results = await Promise.allSettled(
    jobs.map(function (job) { return job[1]; }));
  const value = function (index) {
    return results[index].status === "fulfilled"
      ? results[index].value : null;
  };
  const summary = value(0);
  const services = value(1);
  const power = value(2);
  const history = value(3);
  const audit = value(4);
  const updateCheck = value(5);
  if (summary) {
    csrfToken = summary.csrf_token || csrfToken;
    if (summary.features) features = summary.features;
  }
  const failures = [];
  results.forEach(function (result, index) {
    if (result.status !== "rejected") return;
    // 💡 電源機能が無効な場合の取得失敗は表示しない
    if (index === 2 && !(features.power && features.power.enabled)) {
      return;
    }
    failures.push(jobs[index][0]);
  });
  const failuresBox = document.getElementById("fetch-errors");
  failuresBox.hidden = !failures.length;
  failuresBox.textContent = failures.length
    ? "一部を取得できませんでした: " + failures.join("、") : "";
  if (!results.some(function (r) { return r.status === "fulfilled"; })) {
    document.getElementById("updated").textContent =
      "取得に失敗しました（接続を確認してください）";
    const banner = document.getElementById("banner");
    banner.className = "banner ng";
    banner.textContent = "Portal API に接続できません。";
    const pill = document.getElementById("status-pill");
    pill.className = "status-pill ng";
    pill.textContent = "接続不可";
    return;
  }
  if (history) renderHistory(history);
  else {
    document.getElementById("history-stats").textContent =
      "履歴を取得できませんでした。";
  }
  if (summary) {
    renderFeatures();
    renderOverview(summary.overview);
    renderMetrics(summary.metrics);
    renderGuard(summary.guard);
    renderPeers(summary.peers);
    renderProcesses(summary.processes);
    renderPorts(summary.ports);
    renderSecurityNote(summary);
  } else if (!lastOverview) {
    document.getElementById("overview").innerHTML =
      '<p class="empty">概要を取得できませんでした。</p>';
  }
  if (services) renderServices(services);
  else {
    document.getElementById("services").innerHTML =
      '<p class="state-box warn">サービス一覧を取得できませんでした。</p>';
  }
  renderPower(power);
  if (audit) renderAudit(audit);
  else {
    document.getElementById("audit").innerHTML =
      '<p class="state-box warn">監査ログを取得できませんでした。</p>';
  }
  if (updateCheck) renderUpdateCheck(updateCheck);
  else renderUpdateCheck({configured: true, error: "取得失敗"});
  renderBanner(summary || {}, services, power, failures);
  document.getElementById("updated").textContent =
    "更新 " + new Date().toLocaleTimeString() +
    (autoRefresh ? "（30秒ごとに自動更新）" : "（自動更新停止中）");
}
document.getElementById("refresh").addEventListener("click", refresh);
document.getElementById("pause").addEventListener("click", function () {
  autoRefresh = !autoRefresh;
  this.textContent = autoRefresh ? "自動更新を停止" : "自動更新を再開";
  this.setAttribute("aria-pressed", String(!autoRefresh));
  if (autoRefresh) refresh();
});
document.getElementById("logout").addEventListener("click", async function () {
  await fetch("/logout", {method: "POST",
    headers: {"X-CSRF-Token": csrfToken}});
  location.href = "/login";
});
refresh();
setInterval(function () {
  if (autoRefresh && !document.hidden) refresh();
}, 30000);
</script>
</body>
</html>
"""

LOGIN_HTML = """<!DOCTYPE html>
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
.password-row{display:flex;gap:.45rem;align-items:stretch}
.password-row input{flex:1;min-width:0}
button.password-toggle{width:auto;margin-top:0;padding:.7rem .9rem;
background:transparent;color:var(--accent);border:1px solid var(--line);
font-size:.9rem;white-space:nowrap}
button.password-toggle:hover{background:var(--accent-soft)}

/* 🎨 UI一新（2026-12-27） */
:root{--accent:#4f46e5;--accent-strong:#4338ca;--accent-soft:#e6e6fb;
--bg:#e8ebf3;--radius:20px}
@media (prefers-color-scheme:dark){
:root:not([data-theme="light"]){--accent:#818cf8;--accent-strong:#a5b4fc;
--accent-soft:#23264d;--bg:#0a0e1a;--surface:#131a2c;--surface-2:#182136;
--line:#2a3552}}
:root[data-theme="dark"]{--accent:#818cf8;--accent-strong:#a5b4fc;
--accent-soft:#23264d;--bg:#0a0e1a;--surface:#131a2c;--surface-2:#182136;
--line:#2a3552}
body{background:
radial-gradient(800px 420px at 85% -100px,var(--accent-soft),transparent 65%),
radial-gradient(600px 360px at 0% 110%,var(--accent-soft),transparent 60%),
var(--bg)}
.card{border-radius:var(--radius);padding:2rem 1.9rem}
.brand-mark{background:linear-gradient(140deg,#6366f1,#0d9488);
width:46px;height:46px;border-radius:14px}
button[type="submit"]{background:linear-gradient(135deg,var(--accent),
var(--accent-strong));border-radius:12px}
input{border-radius:12px}
/* 🎨 本格UI: ログイン */
body{background:radial-gradient(900px 500px at 85% -120px,#3b3f8f,transparent 62%),radial-gradient(760px 460px at -10% 110%,#0f766e,transparent 58%),#111936}
.card{width:min(430px,100%);padding:2.2rem 2.1rem;border:1px solid rgba(255,255,255,.16);box-shadow:0 28px 70px rgba(0,0,0,.38)}
.brand-mark{width:52px;height:52px;border-radius:16px}
h1{font-size:1.45rem;letter-spacing:-.01em}
.sub{margin:.75rem 0 1.35rem}
button.ghost{margin-top:.8rem}
@media (max-width:560px){.card{padding:1.6rem 1.35rem}}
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
<div class="password-row">
<input id="password" name="password" type="password" autocomplete="current-password" required autofocus>
<button type="button" class="password-toggle" id="password-toggle" aria-pressed="false" aria-label="パスワードを表示" aria-controls="password">表示</button>
</div>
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
  // 🔐 パスワード表示切替
  document.getElementById("password-toggle")
    .addEventListener("click", function () {
      var input = document.getElementById("password");
      var show = input.type === "password";
      input.type = show ? "text" : "password";
      this.textContent = show ? "隠す" : "表示";
      this.setAttribute("aria-pressed", String(show));
      this.setAttribute("aria-label",
        show ? "パスワードを隠す" : "パスワードを表示");
      input.focus();
    });
})();
</script>
</body>
</html>
"""
