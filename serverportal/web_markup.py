# 🎨 Web画面の本文マークアップ
# 💡 serverportal.web が連結して配信する。単体では完結しない断片

from __future__ import annotations

INDEX_MARKUP = r"""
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
<button class="sub" id="refresh" type="button">更新</button>
<button class="sub" id="logout" type="button">ログアウト</button>
</div>
</header>
<main>
<div class="banner" id="banner" role="alert">状態を確認中…</div>
<nav class="tabs" role="tablist" aria-label="機能切替">
<button type="button" role="tab" data-tab="dashboard" aria-selected="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><rect x="3" y="3" width="7" height="9" rx="1.5"/><rect x="14" y="3" width="7" height="5" rx="1.5"/><rect x="14" y="12" width="7" height="9" rx="1.5"/><rect x="3" y="16" width="7" height="5" rx="1.5"/></svg>ダッシュボード</button>
<button type="button" role="tab" data-tab="terminal" aria-selected="false"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="4" width="18" height="16" rx="2"/><path d="m7 9 3 3-3 3M12.5 15H17"/></svg>ターミナル</button>
<button type="button" role="tab" data-tab="files" aria-selected="false"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 7a2 2 0 0 1 2-2h4l2 2.5h8A2 2 0 0 1 21 9.5v8A2 2 0 0 1 19 19.5H5A2 2 0 0 1 3 17.5z"/></svg>ファイル</button>
<button type="button" role="tab" data-tab="docker" aria-selected="false"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3 21 8v8l-9 5-9-5V8z"/><path d="M3 8l9 5 9-5M12 13v8"/></svg>コンテナ</button>
</nav>
<div class="panel" id="panel-dashboard">
<section class="card" aria-label="サーバー概要">
<div class="section-head"><h2>サーバー概要</h2><span class="section-note" id="overview-note">ホストの素性と状態集計</span></div>
<div id="overview"><p class="loading">読み込み中…</p></div>
</section>
<section class="card power" aria-label="電源コマンド">
<div class="section-head"><h2>電源</h2><span class="section-note">危険操作（opt-in）</span></div>
<div id="power-body"><p class="loading">読み込み中…</p></div>
</section>
<section class="grid" id="metrics" aria-label="主要指標"></section>
<section class="card">
<div class="section-head"><h2>履歴グラフ</h2>
<p class="legend"><span><i style="background:var(--chart-cpu)"></i>CPU%</span><span><i style="background:var(--chart-memory)"></i>メモリ%</span><span><i style="background:var(--chart-disk)"></i>ディスク%</span></p></div>
<canvas id="chart" width="1000" height="360" role="img" aria-label="直近24時間の CPU・メモリ・ディスク使用率グラフ"></canvas>
</section>
<section class="card">
<div class="section-head"><h2>サービス</h2><span class="section-note">設定済みユニットと failed units</span></div>
<div id="services"><p class="loading">読み込み中…</p></div>
<div id="failed"></div>
<pre id="logs" hidden></pre>
</section>
<section class="card">
<div class="section-head"><h2>ServerGuard</h2><span class="section-note">自己監視チェックの判定</span></div>
<div id="guard"><p class="loading">読み込み中…</p></div>
</section>
<section class="card">
<div class="section-head"><h2>ピア Portal</h2><span class="section-note">他ホストの状態</span></div>
<div id="peers"><p class="loading">読み込み中…</p></div>
</section>
<section class="card">
<div class="section-head"><h2>プロセス上位（メモリ順）</h2><span class="section-note">RSS の大きい順</span></div>
<div class="scroll" id="processes"></div>
</section>
<section class="card">
<div class="section-head"><h2>待ち受けポート</h2><span class="section-note">TCP / UDP</span></div>
<div id="ports"></div>
</section>
</div>
<div class="panel" id="panel-terminal" hidden>
<section class="card">
<div class="section-head"><h2>ターミナル</h2><span class="section-note">opt-in 機能</span></div>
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
<div class="section-head"><h2>コンテナ（Docker）</h2><span class="section-note">閲覧と opt-in 操作</span></div>
<div id="docker-body"><p class="loading">読み込み中…</p></div>
</section>
</div>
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
</main>
"""
