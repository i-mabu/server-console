# ServerPortal / ServerGuard

[English](README.md) | [日本語](README.ja.md)

AI エージェント（Muse を含む）や外部 SaaS が無くても、自分でインストール・設定・更新・復旧・運用できる、独立したサーバー監視ツール群です。

- Bot管理タブ: Botごとの状態・ログ・再認証付き操作と、ホワイトリスト方式の設定編集（バックアップ→再起動→反映確認→失敗時自動ロールバック）。Docker移行済みBotはサービス設定の `container` 指定で状態・ログ・操作・設定保存後の再起動がDocker経由になり、旧systemd版との二重稼働を防ぎます。
- **ServerGuard**: 定期チェック、障害確定、対処（opt-in）、Webhook 通知を行う CLI ツール。単体で完結します。
- **ServerPortal**: サーバー状態をブラウザで見るためのポータル。単体でも動き、ServerGuard の状態ファイルがあれば連携表示します。複数台のピア集約もできます。
- 両者は互いに import 依存しません。連携は Guard の `state.json` / `events.jsonl` を Portal が読むだけです。

## 依存関係（ゼロ）

| 項目 | 内容 |
|---|---|
| 言語 | Python 3.11 以上 |
| ライブラリ | **標準ライブラリのみ**（pip / npm / Bun 不要） |
| 外部アセット | なし（CDN・外部フォント・外部画像なし。オフラインで表示可能） |
| クラウド / AI API | なし |
| 状態保存 | TOML 設定、JSON / JSONL、SQLite（標準ライブラリ） |
| systemd | 任意（無くても cron や手動実行で運用可能） |

更新は「新しい ZIP / ディレクトリで置き換える」だけです。自己アップデート機能は意図的に入れていません（後述）。

## クイックスタート（5 分）

```sh
# 1. 展開して入る
unzip serverportal-serverguard.zip
cd serverportal-serverguard

# 2. Guard: 設定を作って検証し、dry-run で試す
python3 -m serverguard init-config --config serverguard.toml
python3 -m serverguard check-config --config serverguard.toml
python3 -m serverguard run --config serverguard.toml --dry-run

# 3. Portal: 設定を作り、対話入力でパスワードを設定して起動する
python3 -m serverportal init-config --config serverportal.toml --set-password
python3 -m serverportal doctor --config serverportal.toml
python3 -m serverportal serve --config serverportal.toml
#    ブラウザで http://127.0.0.1:8801 を開く
```

パスワード未設定のままでも、ループバック（127.0.0.1）専用モードで起動できます。外部から見る場合は SSH トンネル（`ssh -L 8801:127.0.0.1:8801 サーバー`）が最も安全です。

## インストール（常設運用）

```sh
# 実行内容の確認だけ（何も変更しない）
./install.sh --dry-run

# 配置（既存設定は上書きしない）
sudo ./install.sh
```

既定の配置先:

| 種別 | パス |
|---|---|
| プログラム | `/opt/serverportal-serverguard/` |
| 設定 | `/etc/serverportal-serverguard/serverportal.toml` / `serverguard.toml` |
| 状態データ | `/var/lib/serverportal/` / `/var/lib/serverguard/` |

オプション: `--prefix DIR`、`--config-dir DIR`。

### systemd で常駐・定期実行（任意）

```sh
sudo cp deploy/serverportal.service deploy/serverguard.service deploy/serverguard.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now serverportal.service
sudo systemctl enable --now serverguard.timer
systemctl status serverportal.service
systemctl list-timers serverguard.timer
```

秘密値（Webhook URL、API トークン）は unit の `EnvironmentFile`（例: `/etc/serverportal-serverguard/serverguard.env`、権限 600）に書きます。

```sh
# /etc/serverportal-serverguard/serverguard.env の例（権限 600 にする）
SERVERGUARD_WEBHOOK_URL=https://discord.com/api/webhooks/...
```

### cron で定期実行（systemd が無い場合）

```cron
* * * * * cd /opt/serverportal-serverguard && /usr/bin/python3 -m serverguard run --config /etc/serverportal-serverguard/serverguard.toml >> /var/log/serverguard.log 2>&1
```

## ServerGuard の使い方

```sh
python3 -m serverguard init-config [--config PATH] [--force]
python3 -m serverguard check-config [--config PATH]
python3 -m serverguard list-checks [--config PATH] [--json]
python3 -m serverguard doctor [--config PATH] [--json]
python3 -m serverguard test-notification [--config PATH]
python3 -m serverguard run [--config PATH] [--dry-run] [--json]
python3 -m serverguard status [--config PATH] [--json]
python3 -m serverguard history [--config PATH] [--limit N] [--json]
```

終了コード:

| コード | 意味 |
|---|---|
| 0 | 正常（全チェック成功、またはコマンド成功） |
| 1 | チェック失敗あり（`run`）、診断 error あり（`doctor`）、テスト通知失敗 |
| 2 | 設定・引数エラー |
| 3 | 実行時エラー |
| 4 | 別の `run` と重なったため実行しなかった（排他ロック） |

### チェック種別

| type | 内容 | 主な設定 |
|---|---|---|
| `systemd` | サービスが active か | `unit` |
| `process` | プロセス名・コマンドライン部分一致 | `pattern` |
| `tcp_connect` | TCP 接続できるか | `host`, `port` |
| `tcp_listen` | ポートが待ち受け中か | `port` |
| `http` | ステータス＋任意キーワード＋証明書期限警告 | `url`, `expect_status`, `keyword`, `cert_warn_days` |
| `disk` | ディスク使用率 | `path`, `threshold_percent` |
| `inode` | inode 使用率 | `path`, `threshold_percent` |
| `memory` | メモリ使用率 | `threshold_percent` |
| `swap` | swap 使用率 | `threshold_percent` |
| `load` | load average（CPU 1 台あたり） | `threshold_per_cpu` |
| `cpu` | CPU 使用率（サンプリング） | `threshold_percent`, `sample_seconds` |
| `file_size` | ファイル／ログサイズ上限（glob合計可） | `path` または `path_glob`, `max_bytes`, `max_file_bytes` |
| `file_age` | ファイル更新経過（バックアップ鮮度等） | `path`, `max_age_seconds` / `max_age_hours`, `status_prefix` |
| `apt_updates` | apt更新件数・再起動要否（更新は実行しない） | `threshold_count`, `fail_on_reboot_required` |
| `public_ports` | 許可外の公開待ち受けポート | `allowed_ports` |
| `command` | 設定済み argv の終了コード（shell 不使用） | `argv`, `expect_exit_code` |

各チェックには `failure_threshold`（連続失敗回数）、`cooldown_seconds`、`timeout_seconds` を個別指定できます。

### 状態遷移と対処

- 連続失敗が `failure_threshold` 回に達すると障害確定（`down`）となり、通知と対処の対象になります。それ未満は `failing` です。
- 復旧すると `recovery` イベントと通知が出て、対処回数がリセットされます。
- 状態は `state.json`（原子書込）、履歴は `events.jsonl` に保存されます。`events_max_bytes`（既定 5MB）を超えると `events_keep` 世代までローテーションします。状態ファイルが破損していた場合は `state.json.corrupt-*` へ退避して初期化し、`state_recovered` イベントを残します。
- 通常実行は排他ロックで重なりを防ぎます（timer が重なっても二重対処しません）。
- 対処は **opt-in** です。`[checks.action]` に `enabled = true` を明示したときだけ実行されます。`--dry-run` では対処・通知・状態保存のいずれも行いません。
- 対処種別: `systemd_restart`、`pm2_restart`、`truncate_file`（設定済みログファイルのみ）、`command`（設定済み argv のみ）。`max_actions` で 1 障害あたりの上限、`cooldown_seconds` で最短間隔を制御します。

```toml
[[checks]]
name = "my-service"
type = "systemd"
unit = "my-service.service"
[checks.action]
type = "systemd_restart"
unit = "my-service.service"
enabled = true
max_actions = 3
```

### 通知

`generic`（JSON）、`discord`、`slack` 形式の Webhook に対応します。URL は `url_env` で環境変数から読むことを推奨します。URL は状態・ログ・エラーに出力されません。通知が失敗しても監視は継続します。リダイレクトは追跡しません。設定後は `test-notification` で到達確認できます。

```toml
[[notifications]]
type = "discord"
url_env = "SERVERGUARD_WEBHOOK_URL"
events = ["failure", "recovery", "action"]
timeout_seconds = 10
```

## ServerPortal の使い方

```sh
python3 -m serverportal init-config [--config PATH] [--force] [--set-password]
python3 -m serverportal check-config [--config PATH]
python3 -m serverportal set-password [--config PATH] [--from-env VAR]
python3 -m serverportal hash-password [--from-env VAR]
python3 -m serverportal doctor [--config PATH] [--json]
python3 -m serverportal serve [--config PATH]
```

終了コード: 0=正常、1=診断 error あり（`doctor`）、2=設定・引数エラー、3=実行時エラー。

`set-password` は対話入力（画面・履歴に残らない）で受け取り、コメントと他の設定を保持したまま `password_hash` だけを原子的に書き換えます。変更前は `serverportal.toml.bak-日時` へ退避し、ファイル権限は維持します。反映には Portal の再起動が必要です。

### 表示内容

- サーバー概要（ダッシュボード上部）: ホスト名、OS、カーネル、アーキテクチャ、仮想化、稼働時間・起動日時、タイムゾーン、CPU モデル・コア数、メモリ総量、ディスク総量・空き、パッケージ更新件数（キャッシュ参照のみ）と再起動要否、主要 IF の IP アドレス（仮想 IF は集約、MAC は出さない）、systemd / Docker / Guard / ピアの集計、バージョン、有効機能
- CPU / メモリ / swap / disk / inode / load / uptime / ネットワーク累計
- プロセス上位（メモリ順、systemdユニット付き）、待ち受けポート（bind範囲＝公開/tailnet/localhost/私設、プロセス、ユニット。公開ポートは警告表示）
- 設定済み systemd サービスの状態、failed units、設定済みサービスの journal ログ
- ServerGuard の状態・直近イベント（`guard_state_dir` 設定時）
- SQLite 履歴サンプリングとグラフ（24時間/7日/30日、サーバー側集約）、メモリ/swap傾向警告、監査ログとGuardイベント履歴、公開IPマスク、任意の更新確認（`portal.update_check_repo`）
- ピア Portal 集約（設定済み URL＋トークンのみ、並列取得・タイムアウト・リダイレクト追跡なし）
- 画面上部に異常バナー（Guard 障害・ピア失敗・failed units）、自動更新の一時停止、Guard 状態の鮮度表示
- ライト/ダークテーマ（OS 設定に追従、手動切替も可能で選択を保持）、メトリクスの閾値色、状態バッジ、レスポンシブ表示

### 認証と安全な既定値

- 既定バインドは `127.0.0.1`。パスワード未設定のままループバック以外へバインドする設定は **エラー**（fail-closed）。
- パスワードは PBKDF2 ハッシュのみ保存。セッション Cookie は HttpOnly / SameSite=Lax。
- CSRF トークン、ログイン試行制限（5 分間に 5 回）、セキュリティヘッダー付き。HTTPS 経由では `cookie_secure = true` を推奨します（`X-Forwarded-Proto: https` でもSecureを自動付与）。電源コマンドとターミナル作成はパスワード再認証（5分間有効）が追加で必要です。
- 設定の未知キーはタイプミス警告として表示されます（起動は止めません）。不正な `password_hash` 形式は起動前にエラーになります。
- プロセスのコマンドライン表示では `--token` 等の秘密値らしき引数をマスクします。
- ピア参照用 API トークンは環境変数（`api_token_env`）から読みます。
- サービス操作（start / stop / restart）は **opt-in**（`allow_actions = true` ＋パスワード設定＋対象サービス列挙が必須）で、CSRF＋確認＋監査ログ付き。操作対象は設定済みサービスのみです。

### 追加機能（ターミナル / ファイル / Docker / 電源、すべて opt-in）

4 機能とも **既定無効** です。有効化には `password_hash` の設定が必須で、無効時は画面に「無効」と表示され API は 403 になります。ピア用 API トークンでは使えず、ログインセッション＋CSRF が必要です。全操作が監査ログに残ります（ターミナルの入力内容は記録しません）。

```toml
[terminal]
enabled = true
shell = "/bin/bash"
shell_args = ["-l"]
max_sessions = 3
idle_timeout_seconds = 900

[files]
enabled = true
roots = ["/srv", "/var/log"]   # 見せてよい範囲だけ列挙する
allow_write = false             # 書込・削除を許す場合だけ true
trash = true                    # 削除はルート内ゴミ箱へ移動

[docker]
enabled = true
allow_actions = false           # start/stop/restart を許す場合だけ true
command = "docker"

[power]
enabled = true                  # 再起動の予約・キャンセル
allow_shutdown = false          # シャットダウンも許す場合だけ true
default_delay_minutes = 1
max_delay_minutes = 1440
```

- **ターミナル**: pty セッション（色・カーソル・リサイズ・Ctrl-C 等の制御文字、モバイル用入力欄、セッション一覧と再接続、残り時間表示）。ログインセッションに紐付き、アイドル／最大寿命で自動終了、Portal 終了時に子プロセスを残しません。⚠️ ログインした人に Portal 実行ユーザーと同等のシェルを渡します。root で Portal を動かしている場合は root シェルになります。信頼できるネットワーク内でのみ有効化してください。
- **ファイルマネージャー**: 一覧・再帰検索・画像プレビュー・ダウンロード・テキスト閲覧/編集・末尾表示・複数アップロード・mkdir・rename・コピー・削除（ゴミ箱方式、完全削除は再認証）。`roots` の外へはパス走査・symlink 経由でも出られません。書込は `allow_write` で分離しています。
- **コンテナ（Docker）**: 状態・コンテナ一覧（稼働時間/health付き）・詳細・ログ・stats、イメージ／ボリューム／ネットワーク一覧。操作は `allow_actions` 時の start / stop / restart のみ（再認証必須）で、イメージ削除・prune・pull・exec・run は実装していません。Docker 未導入／デーモン停止時は理由を表示します。`doctor` でも確認できます。

- **電源コマンド**: ダッシュボードの「電源」セクションから再起動（`allow_shutdown` 時はシャットダウンも）の予約とキャンセルができます。遅延（即時〜指定分）と理由（壁通知に表示）を付けられ、実行前に対象ホスト名と遅延を示す確認モーダルでホスト名のタイプ入力が必須です。予約中は状態と残り時間が表示され、新規予約は拒否されます（キャンセルか置き換え確認）。⚠️ シャットダウン後は手元から起動できない場合があるため、再起動だけの有効化から始めることを推奨します。サスペンド／ハイバネートは VPS では復帰不能の恐れがあるため実装していません。

設定項目の詳細は [docs/config.md](docs/config.md)、危険性の整理は [SECURITY.md](SECURITY.md) を参照してください。

### API

| パス | 認証 | 内容 |
|---|---|---|
| `GET /healthz` | 不要 | `{"status":"ok"}` のみ（最小情報） |
| `GET /api/v1/summary` | セッション or トークン | 指標・概要・プロセス・ポート・Guard・ピア集約 |
| `GET /api/v1/overview` | セッション or トークン | サーバー概要（OS・CPU・IP・更新要否・集計） |
| `GET /api/v1/metrics` | 同上 | 指標・プロセス・ポート |
| `GET /api/v1/services` | 同上 | 設定済みサービス＋failed units |
| `GET /api/v1/services/<unit>/logs?lines=100` | 同上 | 設定済みサービスの journal ログ |
| `POST /api/v1/services/<unit>/action` | セッション＋CSRF | `{"action":"restart","confirm":true}` |
| `GET /api/v1/guard` | セッション or トークン | Guard 状態・イベント |
| `GET /api/v1/history?hours=24` | 同上 | 履歴サンプル |
| `POST /api/v1/terminal/sessions` ほか | セッション＋CSRF | ターミナル（opt-in）。入力・リサイズ・終了・出力取得 |
| `GET/POST /api/v1/files/*` | セッション（変更は＋CSRF） | ファイル（opt-in）。一覧・閲覧・編集・アップロード・削除 |
| `GET /api/v1/docker/*` | セッション | Docker 一覧・詳細・ログ・stats（opt-in） |
| `POST /api/v1/docker/containers/<id>/action` | セッション＋CSRF | start/stop/restart（`allow_actions` 時のみ） |
| `GET /api/v1/power/status` | セッション | 電源予約状態（opt-in） |
| `POST /api/v1/power/reboot`・`/shutdown`・`/cancel` | セッション＋CSRF | 予約・キャンセル（ホスト名確認必須、shutdown は `allow_shutdown` 時のみ） |

### ピア集約（複数台）

各台で Portal を起動し、集約側に `[[peers]]` を書きます。ピア側は `api_token_env` の環境変数にトークンを設定し、集約側は同じ値を `token_env` の環境変数に入れます。設定に無い URL へは接続しません。

```toml
[[peers]]
name = "peer-example"
url = "http://127.0.0.1:8802"
token_env = "SERVERPORTAL_PEER_TOKEN"
```

ピア URL は原則としてプライベートネットワーク内（VPN / SSH トンネル等）か HTTPS にしてください。平文 HTTP でインターネット越しにトークンを送らないでください。

## 設定リファレンス

全項目は [docs/config.md](docs/config.md) と `config/*.example.toml` を参照してください。

## 更新手順（ロールバック付き）

自己アップデートはありません。手動置換が正式手順です。

```sh
# 1. バックアップ（プログラム・設定・状態）
sudo tar czf /root/serverportal-serverguard-backup-$(date +%Y%m%d).tar.gz \
  /opt/serverportal-serverguard /etc/serverportal-serverguard \
  /var/lib/serverportal /var/lib/serverguard

# 2. 新版を展開し、設定検証してから配置
unzip serverportal-serverguard.zip -d /tmp/new-version
cd /tmp/new-version/serverportal-serverguard
python3 -m serverguard check-config --config /etc/serverportal-serverguard/serverguard.toml
python3 -m serverportal check-config --config /etc/serverportal-serverguard/serverportal.toml
python3 -m serverguard doctor --config /etc/serverportal-serverguard/serverguard.toml
python3 -m serverportal doctor --config /etc/serverportal-serverguard/serverportal.toml
python3 -m unittest discover -s tests
sudo ./install.sh   # 既存設定・状態は上書きされません（新規設定項目はすべて任意）

# 3. 再起動と確認
sudo systemctl restart serverportal.service
curl -s http://127.0.0.1:8801/healthz
python3 -m serverguard run --config /etc/serverportal-serverguard/serverguard.toml --dry-run
```

ロールバックは、バックアップ tar を展開して元のディレクトリへ戻し、サービスを再起動するだけです。設定と状態データは install で上書きされないため、プログラムだけ戻せば復旧できます。

## バックアップ / 復元

バックアップ対象は次の 3 つだけです。

| 対象 | 内容 |
|---|---|
| 設定ディレクトリ | TOML 設定、環境変数ファイル（秘密値を含むため暗号化推奨） |
| Guard 状態 | `state.json` / `events.jsonl` |
| Portal 状態 | 履歴 SQLite、監査ログ JSONL |

復元は、プログラムを配置し直して上記を元のパスへ戻し、権限（環境変数ファイルは 600）を付け直して起動するだけです。状態ファイルが無くても両ツールとも新規状態で起動できます（履歴が空になるだけです）。

## トラブルシューティング

| 症状 | 確認すること |
|---|---|
| `設定エラー: ...` で起動しない | メッセージの項目を修正し `check-config` を再実行。TOML の括弧・クォート崩れが多い |
| ループバック以外へバインドできない | 仕様です。`set-password` でパスワードを設定するか、SSH トンネルを使う |
| まず何を確認すればいいか分からない | 両ツールの `doctor` を実行する（読み取り専用診断） |
| Portal に接続できない | `systemctl status serverportal`、`ss -ltnp` で待ち受け確認、ファイアウォール確認 |
| ログインできない | `set-password` で設定し直して Portal を再起動する。試行制限（5 分 5 回）に当たっていないか待つ |
| サービスが `unknown` 表示 | systemd が無い環境、または unit 名の誤り。`systemctl status <unit>` で確認 |
| 操作ボタンが出ない | `allow_actions = true`、パスワード設定、対象サービス列挙の 3 点を確認 |
| Guard が通知しない | `test-notification` で到達確認。環境変数が実行環境（systemd の EnvironmentFile / cron）に渡っているか、`events` の指定、障害確定（連続失敗回数）に達しているかを確認 |
| 対処が実行されない | `enabled = true`、`max_actions` 上限、cooldown、`--dry-run` でないかを確認 |
| Guard 状態が Portal に出ない | `guard_state_dir` が Guard の `state_dir` と一致しているか、Guard を 1 回実行済みかを確認 |
| ピアが取得失敗になる | ピア側 Portal の起動、トークンの一致、URL 到達性を確認。失敗しても自画面は表示されます |

ログ確認: `journalctl -u serverportal.service -n 100`、`journalctl -u serverguard.service -n 100`。

## セキュリティ

詳細は [SECURITY.md](SECURITY.md) を参照してください。要点:

- 既定はループバックのみ、危険操作は opt-in、fail-closed。
- 外部公開する場合はリバースプロキシで TLS を終端し、Portal 自体はループバックに置く構成を推奨します。
- 秘密値は環境変数ファイル（権限 600）へ。設定ファイルへ直書きしないでください。

## 意図的に対象外の機能

安全側に倒すため、以下は実装していません。必要なら SSH 等の既存手段を使ってください。

- Docker のイメージ削除・prune・pull・exec・run（コンテナの start/stop/restart のみ）
- サスペンド／ハイバネート（VPS では復帰不能の恐れがあるため）
- 設定範囲外のファイル閲覧・編集（`files.roots` の外は不可）
- 自己アップデート（手動置換が正式手順）
- ユーザー管理（単一パスワード＋API トークンのみ）

## 開発・テスト

```sh
python3 -m unittest discover -s tests -v
python3 -m py_compile serverportal/*.py serverguard/*.py
```

テストは標準ライブラリ `unittest` のみで、外部ネットワークを使いません（ローカルサーバーと一時ファイルで検証）。

## ライセンス

MIT License（[LICENSE](LICENSE)）。変更履歴は [CHANGELOG.md](CHANGELOG.md)。
