# 🎨 Web画面のスタイル
# 💡 serverportal.web が連結して配信する。単体では完結しない断片

from __future__ import annotations

INDEX_STYLE = r"""<style>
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
.badge.plain::before{display:none}
.port-chip{display:inline-block;font-family:var(--mono);font-size:.8rem;
background:var(--surface-2);border:1px solid var(--line);
border-radius:8px;padding:.22rem .55rem;margin:.14rem .1rem}
/*
 * 🎨 状態表示
 */
.empty p{margin:.25rem 0}
.empty{border:1.5px dashed var(--line);border-radius:10px;
padding:1.1rem;text-align:center;color:var(--muted);font-size:.9rem;
background:var(--surface-2)}
.state-box{border-radius:10px;padding:.9rem 1rem;font-size:.92rem}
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
.term:focus{box-shadow:inset 0 2px 14px rgba(0,0,0,.45),
0 0 0 3px var(--accent-soft);border-color:var(--accent)}
.term-input{margin-top:.7rem}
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
</style>"""
