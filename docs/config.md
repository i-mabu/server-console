# 設定リファレンス

設定は TOML 形式です。例は `config/serverguard.example.toml` と `config/serverportal.example.toml` にあります。編集後は必ず `check-config` で検証してください。未知のキーはタイプミスの可能性として警告表示されます（エラーにはなりません）。新規項目はすべて任意で、旧設定ファイルはそのまま使えます。

## ServerGuard（serverguard.toml）

### [guard]

| キー | 既定値 | 説明 |
|---|---|---|
| `state_dir` | `./serverguard-state` | `state.json` / `events.jsonl` の置き場所 |
| `failure_threshold` | `3` | 連続失敗が何回で障害確定か（チェック個別指定で上書き可） |
| `cooldown_seconds` | `300` | 対処・再通知の最短間隔（秒、個別指定可） |
| `events_max_bytes` | `5000000` | `events.jsonl` ローテーション上限（0 で無効） |
| `events_keep` | `3` | ローテーション保持世代数 |

### [[checks]] 共通

| キー | 説明 |
|---|---|
| `name` | 一意な名前（必須） |
| `type` | チェック種別（必須） |
| `failure_threshold` | 個別の連続失敗回数 |
| `cooldown_seconds` | 個別の最短間隔 |
| `timeout_seconds` | 個別タイムアウト |

### チェック種別ごとのキー

| type | キー |
|---|---|
| `systemd` | `unit` |
| `process` | `pattern`（プロセス名・コマンドライン部分一致） |
| `tcp_connect` | `host`（既定 127.0.0.1）、`port` |
| `tcp_listen` | `port` |
| `http` | `url`、`expect_status`（既定 200）、`keyword`、`cert_warn_days` |
| `disk` / `inode` | `path`（既定 `/`）、`threshold_percent`（既定 90） |
| `memory` / `swap` / `cpu` | `threshold_percent`（cpu は `sample_seconds` も可） |
| `load` | `threshold_per_cpu`（既定 2.0） |
| `file_size` | `path` または `path_glob`、`max_bytes`（合計上限）、`max_file_bytes`（単体上限） |
| `file_age` | `path`、`max_age_seconds` / `max_age_hours`、`status_prefix`（内容先頭一致） |
| `apt_updates` | `threshold_count`、`fail_on_reboot_required`、`cache_seconds`（更新は実行しない） |
| `public_ports` | `allowed_ports`（公開待ち受けを許可するポート配列） |
| `command` | `argv`（文字列配列、shell 不使用）、`expect_exit_code`（既定 0） |

### [checks.action]（対処、opt-in）

直前の `[[checks]]` に紐づきます。`enabled = true` を明示したときだけ実行されます。

| type | キー |
|---|---|
| `systemd_restart` | `unit` |
| `pm2_restart` | `name` |
| `truncate_file` | `path`（設定済みファイルのみ） |
| `command` | `argv`（設定済み argv のみ） |

共通キー: `enabled`（既定 false）、`max_actions`（既定 3、1 障害あたり上限）、`timeout_seconds`。

```toml
[[checks]]
name = "app-process"
type = "process"
pattern = "my-app"
[checks.action]
type = "pm2_restart"
name = "my-app"
enabled = true
max_actions = 3
```

### [[maintenance]]（計画メンテナンス、任意）

計画作業の時間帯を指定すると、その間はチェックと状態・履歴の記録を
続けながら、障害・復旧の通知と自動対処だけを抑制します。抑制された
障害確定・復旧は履歴に `suppressed` 付きで残り、通知済みにはならない
ため、時間帯の終了後も障害が続いていれば通常どおり通知されます。
既定は時間帯なし（従来挙動）です。

| キー | 説明 |
|---|---|
| `start` | 開始日時（ISO 8601、例 `2026-12-26T02:00:00+09:00`。タイムゾーンなしはローカル時刻） |
| `end` | 終了日時（`start` より後） |
| `checks` | 対象チェック名の配列（省略・空配列は全チェック） |
| `reason` | 理由（任意、200文字以内。状態とCLI表示に出る） |

```toml
[[maintenance]]
start = "2026-12-26T02:00:00+09:00"
end = "2026-12-26T04:00:00+09:00"
checks = ["example-service"]
reason = "定期アップデート"
```

### [[notifications]]

| キー | 説明 |
|---|---|
| `type` | `generic` / `discord` / `slack` |
| `url_env` | Webhook URL を読む環境変数名（推奨） |
| `url` | Webhook URL 直書き（https のみ。ローカル検証時のみ http://127.0.0.1 可） |
| `events` | `["failure", "recovery", "action", "test"]` の部分集合 |
| `timeout_seconds` | 既定 10 |

```toml
[[notifications]]
type = "slack"
url_env = "SERVERGUARD_SLACK_WEBHOOK_URL"
events = ["failure", "recovery"]

[[notifications]]
type = "generic"
url_env = "SERVERGUARD_GENERIC_WEBHOOK_URL"
events = ["failure", "recovery", "action"]
```

generic 形式のペイロードは `{"source":"serverguard","title":"...","event":{...}}` です。

## ServerPortal（serverportal.toml）

### [portal]

| キー | 既定値 | 説明 |
|---|---|---|
| `bind` | `127.0.0.1` | 待ち受けアドレス。パスワード未設定時はループバック以外不可 |
| `port` | `8801` | 待ち受けポート |
| `password_hash` | `""` | `set-password` で設定（手書きなら `hash-password` の出力）。空ならループバック専用モード。形式不正は起動前エラー |
| `api_token_env` | `""` | ピア参照用トークンの環境変数名 |
| `session_ttl_seconds` | `28800` | セッション有効期間 |
| `allow_actions` | `false` | サービス操作の許可（opt-in） |
| `services` | `[]` | 表示・操作対象 systemd サービス。文字列、または `{unit, expected = "running"\|"stopped", label, container}` テーブル。`expected = "stopped"` は意図的停止として分けて表示し、Portalからの起動を拒否。`container = "名前"` を付けた Docker 移行済み Bot は、状態・ログ・起動/停止/再起動・設定保存後の再起動と反映確認が Docker 経由になり、旧 systemd 版を起こして二重稼働にしない |
| `update_check_repo` | `""` | 更新確認するGitHubリポジトリ（`owner/repo`、空なら無効） |
| `guard_state_dir` | `""` | ServerGuard 状態ディレクトリ（空なら連携なし） |
| `history_db` | `./serverportal-history.sqlite3` | 履歴 SQLite |
| `audit_log` | `./serverportal-audit.jsonl` | 監査ログ（ログイン・操作） |
| `sample_interval_seconds` | `60` | 履歴サンプリング間隔（5 以上） |
| `history_retention_days` | `30` | 履歴保持日数 |
| `cookie_secure` | `false` | セッション Cookie に Secure 属性を付ける（HTTPS 経由で true 推奨。`X-Forwarded-Proto: https` でも自動付与） |
| `peer_timeout_seconds` | `3.0` | ピア取得タイムアウト（秒） |
| `audit_max_bytes` | `5000000` | 監査ログ上限。超過時は `.1` へ 1 世代退避（0 で無効） |

### [terminal]（opt-in、既定無効）

有効化には `password_hash` 必須。ログインした人に Portal 実行ユーザーと同等のシェルを渡します。

| キー | 既定値 | 説明 |
|---|---|---|
| `enabled` | `false` | ターミナル機能の有効化 |
| `shell` | `"/bin/bash"` | 起動シェル（絶対パスのみ） |
| `shell_args` | `["-l"]` | シェル引数 |
| `cwd` | `""` | 開始ディレクトリ（絶対パス、空なら実行ユーザーのホーム等） |
| `max_sessions` | `3` | ログインセッションごとの同時セッション上限（1〜20） |
| `idle_timeout_seconds` | `900` | 無入力で自動終了するまでの秒数 |
| `max_lifetime_seconds` | `14400` | セッション最大寿命（秒） |
| `scrollback_bytes` | `262144` | 出力保持上限バイト数 |

### [files]（opt-in、既定無効）

有効化には `password_hash` と `roots` が必須。ルート外へはパス走査・symlink 経由でも出られません。

| キー | 既定値 | 説明 |
|---|---|---|
| `enabled` | `false` | ファイルマネージャーの有効化 |
| `roots` | `[]` | 見せてよいルートの絶対パス配列（最大20件） |
| `allow_write` | `false` | 編集・アップロード・mkdir・rename・削除の許可 |
| `max_upload_bytes` | `50000000` | アップロード上限バイト数 |
| `max_edit_bytes` | `1000000` | テキスト閲覧・編集の上限バイト数 |
| `trash` | `true` | 削除時にルート内 `.serverportal-trash/` へ移動（false で完全削除） |

### [docker]（opt-in、既定無効）

有効化には `password_hash` 必須。操作は start / stop / restart のみ（削除・prune・pull・exec・run は対象外）で、再認証が必要です。接続先はローカルソケットに固定し、`DOCKER_HOST` 等の環境変数は無視します。Dockerソケットへアクセスできるユーザーは実質root相当のため、Portal実行ユーザーの権限に注意してください。

| キー | 既定値 | 説明 |
|---|---|---|
| `enabled` | `false` | Docker 表示の有効化 |
| `allow_actions` | `false` | start/stop/restart の許可 |
| `command` | `"docker"` | docker コマンド（名前か絶対パス、argv 実行） |
| `timeout_seconds` | `15` | コマンド実行タイムアウト（秒） |

### [power]（opt-in、既定無効）

有効化には `password_hash` 必須。再起動・シャットダウンの予約とキャンセルを行います。実行前に対象ホスト名と遅延を示す確認モーダルでホスト名のタイプ入力が必須で、ピア用 API トークンでは使えません。サスペンド／ハイバネートはありません。

| キー | 既定値 | 説明 |
|---|---|---|
| `enabled` | `false` | 電源コマンド（再起動の予約・キャンセル）の有効化 |
| `allow_shutdown` | `false` | シャットダウンの許可（再起動よりさらに分離） |
| `default_delay_minutes` | `1` | 遅延の既定値（分、0 は即時） |
| `max_delay_minutes` | `1440` | 遅延の上限（分、最大 10080） |
| `command` | `"shutdown"` | shutdown コマンド（名前か絶対パス、argv 実行） |
| `timeout_seconds` | `15` | コマンド実行タイムアウト（秒） |
| `scheduled_path` | `"/run/systemd/shutdown/scheduled"` | systemd の予約ファイル（状態表示用） |

### [[peers]]

| キー | 説明 |
|---|---|
| `name` | 表示名 |
| `url` | ピア Portal のベース URL（設定済み URL のみに接続。認証情報の埋め込み不可、リダイレクト追跡なし） |
| `token_env` | ピアの API トークンを読む環境変数名 |

## 環境変数の例

```sh
# ServerGuard 側
SERVERGUARD_WEBHOOK_URL=https://discord.com/api/webhooks/...

# ServerPortal 側（この台のトークンと、ピア参照用トークン）
SERVERPORTAL_API_TOKEN=十分に長いランダム文字列
SERVERPORTAL_PEER_TOKEN=ピア側と共通の十分に長いランダム文字列
```

トークン生成例: `python3 -c "import secrets; print(secrets.token_urlsafe(32))"`

環境変数ファイルは権限 600 にしてください（`chmod 600 /etc/serverportal-serverguard/*.env`）。
