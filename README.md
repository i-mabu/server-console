# ServerPortal / ServerGuard

[English](README.md) | [日本語](README.ja.md)

Standalone server monitoring tools you can install, configure, update,
recover, and operate yourself, with no AI agent (including Muse) or
external SaaS required.

- Bot console tab: per-bot status, logs, guarded actions, and whitelist-only settings editing with backup, restart, verification, and automatic rollback. Bots migrated to Docker can set `container` in the service entry so status, logs, actions, and post-save restarts go through Docker instead of reviving the old systemd unit.
- **ServerGuard**: A CLI tool for periodic checks, failure confirmation,
  actions (opt-in), and webhook notifications. Fully self-contained.
- **ServerPortal**: A portal for viewing server status in a browser.
  Works standalone, and shows integrated state when ServerGuard's state
  files are present. Multi-host peer aggregation is also supported.
- The two never import each other. Integration is just Portal reading
  Guard's `state.json` / `events.jsonl`.

## Dependencies (zero)

| Item | Details |
|---|---|
| Language | Python 3.11 or later |
| Libraries | **Standard library only** (no pip / npm / Bun needed) |
| External assets | None (no CDN, external fonts, or external images; works offline) |
| Cloud / AI APIs | None |
| State storage | TOML config, JSON / JSONL, SQLite (standard library) |
| systemd | Optional (cron or manual runs work without it) |

Updating is just "replace with the new ZIP / directory". There is
intentionally no self-update feature (see below).

## Quick start (5 minutes)

```sh
# 1. Extract and enter
unzip serverportal-serverguard.zip
cd serverportal-serverguard

# 2. Guard: create and validate config, try a dry run
python3 -m serverguard init-config --config serverguard.toml
python3 -m serverguard check-config --config serverguard.toml
python3 -m serverguard run --config serverguard.toml --dry-run

# 3. Portal: create config, set a password interactively, start
python3 -m serverportal init-config --config serverportal.toml --set-password
python3 -m serverportal doctor --config serverportal.toml
python3 -m serverportal serve --config serverportal.toml
#    Open http://127.0.0.1:8801 in a browser
```

Even without a password, it can start in loopback-only (127.0.0.1) mode.
To view it from elsewhere, an SSH tunnel
(`ssh -L 8801:127.0.0.1:8801 server`) is the safest option.

## Installation (permanent operation)

```sh
# Preview only (changes nothing)
./install.sh --dry-run

# Install (existing config is not overwritten)
sudo ./install.sh
```

Default locations:

| Kind | Path |
|---|---|
| Program | `/opt/serverportal-serverguard/` |
| Config | `/etc/serverportal-serverguard/serverportal.toml` / `serverguard.toml` |
| State data | `/var/lib/serverportal/` / `/var/lib/serverguard/` |

Options: `--prefix DIR`, `--config-dir DIR`.

### Resident / periodic execution with systemd (optional)

```sh
sudo cp deploy/serverportal.service deploy/serverguard.service deploy/serverguard.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now serverportal.service
sudo systemctl enable --now serverguard.timer
systemctl status serverportal.service
systemctl list-timers serverguard.timer
```

Write secret values (webhook URLs, API tokens) in the unit's
`EnvironmentFile` (for example
`/etc/serverportal-serverguard/serverguard.env`, mode 600).

```sh
# Example /etc/serverportal-serverguard/serverguard.env (mode 600)
SERVERGUARD_WEBHOOK_URL=https://discord.com/api/webhooks/...
```

### Periodic execution with cron (no systemd)

```cron
* * * * * cd /opt/serverportal-serverguard && /usr/bin/python3 -m serverguard run --config /etc/serverportal-serverguard/serverguard.toml >> /var/log/serverguard.log 2>&1
```

## Using ServerGuard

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

Exit codes:

| Code | Meaning |
|---|---|
| 0 | OK (all checks passed, or command succeeded) |
| 1 | Check failures present (`run`), doctor errors (`doctor`), test notification failed |
| 2 | Config / argument error |
| 3 | Runtime error |
| 4 | Skipped because another `run` overlapped (exclusive lock) |

### Check types

| type | What it checks | Main settings |
|---|---|---|
| `systemd` | Whether a service is active | `unit` |
| `process` | Process name / command-line substring match | `pattern` |
| `tcp_connect` | Whether a TCP connection succeeds | `host`, `port` |
| `tcp_listen` | Whether a port is listening | `port` |
| `http` | Status + optional keyword + certificate expiry warning | `url`, `expect_status`, `keyword`, `cert_warn_days` |
| `disk` | Disk usage | `path`, `threshold_percent` |
| `inode` | Inode usage | `path`, `threshold_percent` |
| `memory` | Memory usage | `threshold_percent` |
| `swap` | Swap usage | `threshold_percent` |
| `load` | Load average (per CPU) | `threshold_per_cpu` |
| `cpu` | CPU usage (sampled) | `threshold_percent`, `sample_seconds` |
| `file_size` | File / log size limit (glob totals supported) | `path` or `path_glob`, `max_bytes`, `max_file_bytes` |
| `file_age` | File age (backup freshness, etc.) | `path`, `max_age_seconds` / `max_age_hours`, `status_prefix` |
| `apt_updates` | Pending apt updates / reboot requirement (never installs) | `threshold_count`, `fail_on_reboot_required` |
| `public_ports` | Unexpected publicly listening ports | `allowed_ports` |
| `command` | Exit code of a configured argv (no shell) | `argv`, `expect_exit_code` |

Each check can individually set `failure_threshold` (consecutive
failures), `cooldown_seconds`, and `timeout_seconds`.

### State transitions and actions

- When consecutive failures reach `failure_threshold`, the failure is
  confirmed (`down`) and becomes eligible for notification and action.
  Below that it is `failing`.
- On recovery, a `recovery` event and notification are emitted and the
  action count resets.
- State is stored in `state.json` (atomic write), history in
  `events.jsonl`. Exceeding `events_max_bytes` (default 5 MB) rotates
  up to `events_keep` generations. A corrupt state file is moved aside
  to `state.json.corrupt-*`, reinitialized, and a `state_recovered`
  event is recorded.
- Normal runs use an exclusive lock to prevent overlap (no double
  actions even if timers overlap).
- Actions are **opt-in**. They run only when `[checks.action]` explicitly
  sets `enabled = true`. With `--dry-run`, no actions, notifications, or
  state saving happen at all.
- Action types: `systemd_restart`, `pm2_restart`, `truncate_file`
  (configured log files only), `command` (configured argv only).
  `max_actions` caps actions per incident; `cooldown_seconds` sets the
  minimum interval.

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

### Notifications

Supports `generic` (JSON), `discord`, and `slack` webhook formats.
Reading the URL from an environment variable via `url_env` is
recommended. URLs never appear in state, logs, or errors. Monitoring
continues even if a notification fails. Redirects are not followed.
After configuring, verify reachability with `test-notification`.

```toml
[[notifications]]
type = "discord"
url_env = "SERVERGUARD_WEBHOOK_URL"
events = ["failure", "recovery", "action"]
timeout_seconds = 10
```

## Using ServerPortal

```sh
python3 -m serverportal init-config [--config PATH] [--force] [--set-password]
python3 -m serverportal check-config [--config PATH]
python3 -m serverportal set-password [--config PATH] [--from-env VAR]
python3 -m serverportal hash-password [--from-env VAR]
python3 -m serverportal doctor [--config PATH] [--json]
python3 -m serverportal serve [--config PATH]
```

Exit codes: 0 = OK, 1 = doctor errors (`doctor`), 2 = config / argument
error, 3 = runtime error.

`set-password` reads the password interactively (never shown or kept in
history) and atomically rewrites only `password_hash`, preserving
comments and other settings. The previous file is backed up to
`serverportal.toml.bak-<timestamp>` and file permissions are kept.
Restart Portal to apply.

### What it shows

- Server overview (top of dashboard): hostname, OS, kernel,
  architecture, virtualization, uptime / boot time, timezone, CPU model
  and cores, total memory, total / free disk, pending package updates
  (cache lookup only) and reboot requirement, main interface IP
  addresses (virtual interfaces aggregated, no MAC addresses),
  systemd / Docker / Guard / peer aggregates, version, enabled features
- CPU / memory / swap / disk / inode / load / uptime / cumulative network
- Top processes (by memory, with systemd unit), listening ports
  with bind scope (public / tailnet / localhost / private),
  process and unit; public ports are highlighted
- Configured systemd service states, failed units, journal logs of
  configured services
- ServerGuard state and recent events (when `guard_state_dir` is set)
- SQLite history sampling and graphs (24h / 7d / 30d, server-side
  aggregated), memory/swap trend warnings, audit log and Guard
  event history, public-IP masking, optional update check
  (`portal.update_check_repo`)
- Peer Portal aggregation (configured URLs + tokens only, parallel
  fetch, timeouts, no redirect following)
- Anomaly banner at the top (Guard failures, peer failures, failed
  units), auto-refresh pause, Guard state freshness display
- Light / dark theme (follows OS setting, manual toggle remembered),
  metric threshold colors, status badges, responsive layout

### Authentication and safe defaults

- Default bind is `127.0.0.1`. Binding beyond loopback without a
  password is an **error** (fail-closed).
- Only a PBKDF2 hash of the password is stored. Session cookies are
  HttpOnly / SameSite=Lax.
- CSRF token, login attempt limiting (5 per 5 minutes), and security
  headers included. Behind HTTPS, `cookie_secure = true` is recommended
  (Secure is also added automatically when `X-Forwarded-Proto: https`
  is present). Power commands and terminal creation additionally
  require password re-authentication (valid for 5 minutes).
- Unknown config keys are shown as typo warnings (startup is not
  blocked). An invalid `password_hash` format errors before startup.
- Secret-looking arguments such as `--token` are masked in process
  command-line display.
- The peer API token is read from an environment variable
  (`api_token_env`).
- Service operations (start / stop / restart) are **opt-in**
  (`allow_actions = true` + password set + target services listed are
  all required), with CSRF + confirmation + audit logging. Only
  configured services can be operated.

### Extra features (terminal / files / Docker / power, all opt-in)

All four are **disabled by default**. Enabling requires a
`password_hash`; when disabled the UI shows "disabled" and the API
returns 403. The peer API token cannot use them; a login session + CSRF
is required. Every operation is audit-logged (terminal input contents
are not recorded).

```toml
[terminal]
enabled = true
shell = "/bin/bash"
shell_args = ["-l"]
max_sessions = 3
idle_timeout_seconds = 900

[files]
enabled = true
roots = ["/srv", "/var/log"]   # list only what may be shown
allow_write = false             # true only to allow writes / deletes
trash = true                    # deletes move to a trash dir inside the root

[docker]
enabled = true
allow_actions = false           # true only to allow start/stop/restart
command = "docker"

[power]
enabled = true                  # schedule / cancel reboots
allow_shutdown = false          # true only to also allow shutdown
default_delay_minutes = 1
max_delay_minutes = 1440
```

- **Terminal**: pty sessions (colors, cursor, resize, control characters
  such as Ctrl-C, mobile input field, session list and reconnect,
  remaining-time display). Tied to the login session, ends
  automatically on idle / max lifetime, and leaves no child processes
  when Portal exits. ⚠️ This gives logged-in users a shell equivalent
  to the Portal user. If Portal runs as root, it is a root shell. Enable
  only inside a trusted network.
- **File manager**: list, recursive search, image preview, download,
  view/edit text, tail view, multi-file upload, mkdir, rename, copy,
  delete (trash-based; permanent delete requires re-authentication). Cannot escape `roots` via path traversal
  or symlinks. Writes are separated by `allow_write`.
- **Containers (Docker)**: status, container list (uptime/health),
  details / logs / stats,
  image / volume / network lists. Operations are start / stop / restart
  only when `allow_actions` is set (re-authentication required); image deletion, prune, pull, exec,
  and run are not implemented. When Docker is absent or the daemon is
  stopped, the reason is shown. Also checkable via `doctor`.
- **Power commands**: From the dashboard's "Power" section, schedule and
  cancel reboots (and shutdowns when `allow_shutdown` is set). A delay
  (immediate to a set number of minutes) and a reason (shown in the wall
  notice) can be attached; before execution, a confirmation modal
  showing the target hostname and delay requires typing the hostname.
  While scheduled, the status and remaining time are shown and new
  schedules are rejected (cancel or confirm replacement). ⚠️ After a
  shutdown you may be unable to power the machine back on remotely, so
  starting with reboot-only is recommended. Suspend / hibernate are not
  implemented because a VPS might never come back.

See [docs/config.md](docs/config.md) for configuration details and
[SECURITY.md](SECURITY.md) for the risk analysis.

### API

| Path | Auth | Contents |
|---|---|---|
| `GET /healthz` | None | `{"status":"ok"}` only (minimal info) |
| `GET /api/v1/summary` | Session or token | Metrics, overview, processes, ports, Guard, peer aggregation |
| `GET /api/v1/overview` | Session or token | Server overview (OS, CPU, IP, update requirement, aggregates) |
| `GET /api/v1/metrics` | Same | Metrics, processes, ports |
| `GET /api/v1/services` | Same | Configured services + failed units |
| `GET /api/v1/services/<unit>/logs?lines=100` | Same | Journal logs of a configured service |
| `POST /api/v1/services/<unit>/action` | Session + CSRF | `{"action":"restart","confirm":true}` |
| `GET /api/v1/guard` | Session or token | Guard state and events |
| `GET /api/v1/history?hours=24` | Same | History samples |
| `POST /api/v1/terminal/sessions` etc. | Session + CSRF | Terminal (opt-in): input, resize, terminate, output |
| `GET/POST /api/v1/files/*` | Session (changes + CSRF) | Files (opt-in): list, view, edit, upload, delete |
| `GET /api/v1/docker/*` | Session | Docker list, details, logs, stats (opt-in) |
| `POST /api/v1/docker/containers/<id>/action` | Session + CSRF | start/stop/restart (only with `allow_actions`) |
| `GET /api/v1/power/status` | Session | Power schedule status (opt-in) |
| `POST /api/v1/power/reboot` / `/shutdown` / `/cancel` | Session + CSRF | Schedule / cancel (hostname confirmation required; shutdown only with `allow_shutdown`) |

### Peer aggregation (multiple hosts)

Start Portal on each host and write `[[peers]]` on the aggregating side.
The peer side sets a token in the `api_token_env` environment variable;
the aggregating side puts the same value in the `token_env` environment
variable. It never connects to URLs that are not configured.

```toml
[[peers]]
name = "peer-example"
url = "http://127.0.0.1:8802"
token_env = "SERVERPORTAL_PEER_TOKEN"
```

Peer URLs should be inside a private network (VPN / SSH tunnel, etc.) or
HTTPS. Never send tokens over plain HTTP across the internet.

## Configuration reference

See [docs/config.md](docs/config.md) and `config/*.example.toml` for all
settings.

## Updating (with rollback)

There is no self-update. Manual replacement is the official procedure.

```sh
# 1. Back up (program, config, state)
sudo tar czf /root/serverportal-serverguard-backup-$(date +%Y%m%d).tar.gz \
  /opt/serverportal-serverguard /etc/serverportal-serverguard \
  /var/lib/serverportal /var/lib/serverguard

# 2. Extract the new version, validate config, then install
unzip serverportal-serverguard.zip -d /tmp/new-version
cd /tmp/new-version/serverportal-serverguard
python3 -m serverguard check-config --config /etc/serverportal-serverguard/serverguard.toml
python3 -m serverportal check-config --config /etc/serverportal-serverguard/serverportal.toml
python3 -m serverguard doctor --config /etc/serverportal-serverguard/serverguard.toml
python3 -m serverportal doctor --config /etc/serverportal-serverguard/serverportal.toml
python3 -m unittest discover -s tests
sudo ./install.sh   # existing config / state are not overwritten (new settings are all optional)

# 3. Restart and verify
sudo systemctl restart serverportal.service
curl -s http://127.0.0.1:8801/healthz
python3 -m serverguard run --config /etc/serverportal-serverguard/serverguard.toml --dry-run
```

Rollback is just extracting the backup tar back over the original
directories and restarting the service. Since config and state are not
overwritten by install, restoring only the program is enough to recover.

## Backup / restore

Only these three things need backing up:

| Target | Contents |
|---|---|
| Config directory | TOML config, environment files (contain secrets; encryption recommended) |
| Guard state | `state.json` / `events.jsonl` |
| Portal state | History SQLite, audit log JSONL |

To restore, reinstall the program, put the above back at their original
paths, restore permissions (600 for environment files), and start.
Both tools also start with fresh state if state files are missing (only
history is empty).

## Troubleshooting

| Symptom | What to check |
|---|---|
| Won't start with `設定エラー: ...` (config error) | Fix the item in the message and re-run `check-config`. Broken TOML brackets/quotes are common |
| Cannot bind beyond loopback | By design. Set a password with `set-password`, or use an SSH tunnel |
| Don't know what to check first | Run both tools' `doctor` (read-only diagnostics) |
| Cannot connect to Portal | `systemctl status serverportal`, listening check with `ss -ltnp`, firewall |
| Cannot log in | Reset with `set-password` and restart Portal. Check whether the attempt limit (5 per 5 minutes) is in effect |
| Service shows `unknown` | No systemd, or a wrong unit name. Check with `systemctl status <unit>` |
| No operation buttons | Check all three: `allow_actions = true`, password set, target services listed |
| Guard does not notify | Verify reachability with `test-notification`. Check that environment variables reach the execution environment (systemd EnvironmentFile / cron), the `events` setting, and whether failure confirmation (consecutive failures) was reached |
| Actions do not run | Check `enabled = true`, `max_actions` limit, cooldown, and that it is not `--dry-run` |
| Guard state not shown in Portal | Check that `guard_state_dir` matches Guard's `state_dir` and that Guard has run at least once |
| Peer fetch fails | Check the peer Portal is running, tokens match, and the URL is reachable. Your own screen still renders on failure |

Logs: `journalctl -u serverportal.service -n 100`,
`journalctl -u serverguard.service -n 100`.

## Security

See [SECURITY.md](SECURITY.md) for details. Key points:

- Loopback-only by default, dangerous operations opt-in, fail-closed.
- For external exposure, terminate TLS at a reverse proxy and keep
  Portal itself on loopback.
- Put secret values in environment files (mode 600). Never write them
  directly in config files.

## Intentionally out of scope

The following are not implemented, to stay on the safe side. Use
existing means such as SSH if you need them.

- Docker image deletion / prune / pull / exec / run (container
  start/stop/restart only)
- Suspend / hibernate (a VPS might never come back)
- Viewing / editing files outside the configured scope (nothing outside
  `files.roots`)
- Self-update (manual replacement is the official procedure)
- User management (single password + API token only)

## Development / tests

```sh
python3 -m unittest discover -s tests -v
python3 -m py_compile serverportal/*.py serverguard/*.py
```

Tests use only the standard-library `unittest` and no external network
(verified with local servers and temporary files).

## License

MIT License ([LICENSE](LICENSE)). See [CHANGELOG.md](CHANGELOG.md) for
the change history.
