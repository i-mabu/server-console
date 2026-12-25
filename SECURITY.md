# Security

[English](SECURITY.md) | [日本語](SECURITY.ja.md)

## Design policy

- **Safe defaults**: ServerPortal binds to loopback (127.0.0.1), service operations are disabled, and ServerGuard actions are disabled by default. Every dangerous feature requires explicit opt-in.
- **Fail-closed**: Binding beyond loopback without a password, or enabling operations without a password, is an error before startup.
- **Least privilege**: Operation targets are configured services only; action targets are configured units / process names / files / argv only. Self-update is not implemented.
- **Extra features are opt-in**: Terminal, file manager, Docker, and power commands are disabled by default, and enabling them requires a password (enabling without one is a startup error). The peer API token cannot use them; a login session + CSRF is required. Every operation is audit-logged (terminal input contents are not recorded).
- **No shell**: External commands always run as argv arrays (the terminal feature starts the configured shell itself under a pty).
- **Secrets are never output**: Webhook URLs and tokens never appear in state files, logs, errors, or API responses. Only a PBKDF2 hash of the password is stored. The server overview includes main interface IP addresses but not MAC addresses, and is returned only to authenticated callers (session or peer token).
- **No external sending**: Destinations are only configured webhooks and configured peer URLs. No telemetry or external API calls. Redirects are not followed, so tokens and webhook posts are never forwarded to another host.

## Authentication

- Password hash: PBKDF2-HMAC-SHA256, 600,000 iterations, random salt.
- Sessions: random tokens, HttpOnly / SameSite=Lax cookies, server-side expiry (all invalidated on restart).
- CSRF: CSRF token required for state-changing POSTs (operations, logout).
- Login attempt limiting: temporary block after 5 failures in 5 minutes per IP.
- API token: read from an environment variable, constant-time comparison. Peer reference only; cannot use operation APIs (operations require session + CSRF).
- Security headers: CSP (including frame-ancestors), X-Content-Type-Options, X-Frame-Options, Referrer-Policy, Permissions-Policy, Cache-Control: no-store. Behind HTTPS, set `cookie_secure = true` to add the Secure attribute to cookies.
- Config validation: invalid `password_hash` formats, option injection into unit names, and credentials embedded in peer URLs error before startup. Unknown keys are shown as typo warnings.

## Risks of the extra features

- **Terminal** (`[terminal] enabled = true`): Gives logged-in users a shell equivalent to the Portal user; root execution means a root shell. A leaked password means full server compromise. Enable only inside a trusted network (VPN / SSH tunnel / private network), and leave it disabled if unneeded. Sessions are tied to the login session and end automatically on idle / max lifetime. Portal secrets such as the API token are not inherited into the shell environment.
- **File manager** (`[files] enabled = true`): Only the ranges listed in `roots` are visible (path traversal and symlink escapes are rejected). However, secret files inside roots (keys, configs, env files) can be read by logged-in users. Do not casually put `/` or an entire home directory in roots. Writes are separated by `allow_write`; deletes go to the trash by default.
- **Docker** (`[docker] enabled = true`): Containers, images, and logs become visible (inspect env / labels are not returned). `allow_actions` enables start/stop/restart. Image deletion, prune, pull, exec, and run are not implemented. Note that access to the Docker daemon is itself a strong privilege.
- **Power commands** (`[power] enabled = true`): Logged-in users can schedule a full server reboot (and shutdown if `allow_shutdown = true`). A leaked password leads directly to stopping all services. Before execution, a confirmation modal showing the target hostname and delay requires typing the hostname; schedules, cancels, and rejections are audit-logged. Shutdown is separated even further from reboot and is not allowed by default. On a VPS you may be unable to power back on after shutdown, so enabling reboot-only first is recommended. Suspend / hibernate are not implemented because the machine might never come back.

## Recommended configurations

1. **Safest**: Keep Portal on loopback and connect via SSH tunnel.
2. **External exposure**: Terminate TLS at a reverse proxy (nginx / Caddy, etc.) and keep Portal itself on loopback. Password required; add proxy-side access restrictions if possible.
3. Peer aggregation URLs should be inside a private network or HTTPS. Never send tokens over plain HTTP across the internet.
4. Environment files (webhook URLs, tokens) should be mode 600 and owned by the executing user.
5. Keep the sandbox settings (`NoNewPrivileges`, `ProtectSystem`, etc.) in the example systemd units. When enabling service operations, give the executing user only the permissions needed (root is simplest, but consider minimizing privileges).
6. Review the audit log (`audit_log`) regularly. Login successes, failures, operations, and operation rejections are recorded.

## Known limitations

- Single-password scheme: multiple users means sharing the password. If users need separation, combine with reverse-proxy authentication.
- Portal itself does not terminate TLS (standard library only, no certificate management). Leave TLS to the reverse proxy.
- Sessions are kept in memory, so everyone is logged out on restart.

## Reporting a vulnerability

If you find a vulnerability, please report it via GitHub's Security Advisories (Private vulnerability reporting) instead of a public issue. Include reproduction steps, impact, and the affected version, and please do not disclose details until a fix is published. Also check the impact in your own environment and disable what you can via config (operations, actions, external bind) first.

Only the latest release is supported (see [CHANGELOG.md](CHANGELOG.md)).
