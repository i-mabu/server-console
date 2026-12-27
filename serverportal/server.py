# 🌐 HTTP サーバーと API
"""標準ライブラリ http.server による実装。認証・CSRF・セキュリティ
ヘッダー・監査ログを含む。ターミナル・ファイルマネージャー・
Docker・電源コマンドは既定無効の明示 opt-in で、セッション認証必須
（ピア用 API トークンでは使えない）。自己アップデートは実装しない。"""

from __future__ import annotations

import hashlib
import hmac
import json
import mimetypes
import os
import pwd
import socket
import re
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from http import cookies
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, quote, unquote, urlparse

from . import __version__
from .auth import LoginLimiter, SessionStore, verify_api_token, verify_password
from .config import ConfigError, is_loopback, normalize_service_entries
from .botsettings import (SettingsError, apply_pm2_settings,
                        apply_unit_settings, get_pm2_settings,
                        get_settings)
from .boticons import BotIconCache, builtin_icon_svg
from .bots import (CATEGORY_LABELS, categorize, config_locations,
                   filter_lines, pm2_action, pm2_log_tail,
                   pm2_processes, related_guard_checks, unit_detail)
from .docker import DockerClient, DockerError
from .files import FileError, FileManager
from .terminal import TerminalError, TerminalManager
from .history import HistoryStore, Sampler, history_stats
from .overview import OverviewCollector
from .power import PowerError, PowerManager
from .metrics import (CpuSampler, collect_metrics, failed_units,
                      failed_units_by_type, guard_summary,
                      listening_ports, service_action, service_logs,
                      service_status, top_processes)
from .peers import fetch_peers
from .web import INDEX_HTML, LOGIN_HTML

SESSION_COOKIE = "serverportal_session"

# 🔐 再認証の有効期間と更新確認キャッシュ期間（秒）
REAUTH_TTL_SECONDS = 300
_UPDATE_CHECK_TTL_SECONDS = 6 * 3600

# 🔐 監査ログでマスクするキー
_SECRET_KEY_RE = re.compile(
    r"(?i)password|passwd|token|secret|api[-_]?key|auth|cookie|"
    r"credential|private|session")


def mask_audit_value(value: Any) -> Any:
    """監査レコード中の秘密値らしきキーの値を再帰的にマスクする。"""
    if isinstance(value, dict):
        return {
            key: ("***" if _SECRET_KEY_RE.search(str(key))
                  else mask_audit_value(item))
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [mask_audit_value(item) for item in value]
    return value


# 🌐 更新確認（GitHub releases/latest）
def _version_tuple(version: str) -> tuple[int, ...] | None:
    text = version.strip().lstrip("vV")
    # 💡 プレリリース等の接尾辞は比較から外す
    text = re.split(r"[-+]", text, maxsplit=1)[0]
    if not text:
        return None
    parts: list[int] = []
    for piece in text.split("."):
        if not piece.isdigit():
            return None
        parts.append(int(piece))
    # 💡 "1.5" と "1.5.0" を同等に扱う
    while len(parts) < 3:
        parts.append(0)
    return tuple(parts)


def _fetch_latest_release(repo: str) -> dict[str, Any]:
    """GitHub API から最新リリースを取得する（失敗は例外）。"""
    request = urllib.request.Request(
        f"https://api.github.com/repos/{repo}/releases/latest",
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": f"ServerPortal/{__version__}",
        })
    with urllib.request.urlopen(request, timeout=5) as response:
        payload = json.loads(
            response.read(1_000_000).decode("utf-8", "replace"))
    if not isinstance(payload, dict):
        raise ValueError("unexpected release payload")
    return payload



# 🐳 コンテナ化 Bot の状態変換
_MEMORY_UNIT_BYTES = {
    "b": 1, "kib": 1024, "mib": 1024 ** 2, "gib": 1024 ** 3,
    "kb": 1000, "mb": 1000 ** 2, "gb": 1000 ** 3,
}


def parse_memory_usage(text: str) -> int | None:
    """docker stats の "12.3MiB / 256MiB" から使用量をバイト化する。"""
    match = re.match(r"\s*([0-9.]+)\s*([A-Za-z]+)",
                     str(text or ""))
    if not match:
        return None
    unit = _MEMORY_UNIT_BYTES.get(match.group(2).lower())
    if unit is None:
        return None
    try:
        return int(float(match.group(1)) * unit)
    except ValueError:
        return None


def container_runtime(container: dict[str, Any] | None,
                      inspect: dict[str, Any] | None = None,
                      stats: dict[str, Any] | None = None
                      ) -> dict[str, Any]:
    """コンテナ状態を Bot 一覧・詳細の共通形へそろえる。"""
    if not container:
        return {"runtime": "container", "available": False,
                "active_state": "unknown", "sub_state": "not found",
                "ok": False, "main_pid": None, "restarts": None,
                "memory_bytes": None, "uptime_seconds": None,
                "container": None}
    state = str(container.get("state", "")).lower()
    running = state == "running"
    inspect = inspect or {}
    state_info = inspect.get("state") or {}
    started_at = None
    started_text = str(state_info.get("started_at", ""))
    if running and started_text:
        try:
            started_at = int(datetime.fromisoformat(
                started_text.replace("Z", "+00:00")).timestamp())
        except ValueError:
            started_at = None
    return {
        "runtime": "container",
        "available": True,
        "active_state": "active" if running else "inactive",
        "sub_state": state or str(container.get("status", "")),
        "ok": running,
        "main_pid": None,
        "restarts": inspect.get("restart_count"),
        "memory_bytes": parse_memory_usage(
            str((stats or {}).get("memory_usage", ""))),
        "cpu_percent": str((stats or {}).get("cpu_percent", "")),
        "uptime_seconds": (max(0, int(time.time()) - started_at)
                           if started_at else None),
        "started_at": started_at,
        "container": {
            "name": container.get("name", ""),
            "id": container.get("id", ""),
            "image": container.get("image", ""),
            "state": state,
            "status": container.get("status", ""),
            "health": inspect.get("health")
            or container.get("health", ""),
            "networks": inspect.get("networks")
            or container.get("networks", ""),
            "ports": inspect.get("ports", []),
            "mounts": inspect.get("mounts", []),
            "restart_policy": inspect.get("restart_policy", ""),
            "user": inspect.get("user", ""),
            "working_dir": inspect.get("working_dir", ""),
            "exit_code": state_info.get("exit_code"),
        },
    }

# 🔄 アプリケーション状態
class PortalApp:
    def __init__(self, cfg: dict[str, Any]) -> None:
        self.cfg = cfg
        self.cpu = CpuSampler()
        self.sessions = SessionStore(float(cfg["session_ttl_seconds"]))
        self.limiter = LoginLimiter()
        # 🔐 再認証の失敗制限（ログインとは別枠）
        self.reauth_limiter = LoginLimiter()
        # 🌐 更新確認キャッシュ（取得関数はテストで差し替え可能）
        self.update_fetcher = _fetch_latest_release
        self._update_cache: tuple[float, str,
                                  dict[str, Any]] | None = None
        self._update_lock = threading.Lock()
        self.history = HistoryStore(str(cfg["history_db"]))
        self.sampler = Sampler(
            self.history, self.cpu,
            float(cfg["sample_interval_seconds"]),
            float(cfg["history_retention_days"]))
        self._audit_lock = threading.Lock()
        # 📌 追加機能（既定無効の opt-in）
        terminal_cfg = dict(cfg.get("terminal", {}))
        # 🔐 Portal の秘密値をシェルへ継承させない
        exclude = [str(cfg.get("api_token_env", ""))]
        exclude += [str(p.get("token_env", ""))
                    for p in cfg.get("peers", [])]
        terminal_cfg["env_exclude"] = [x for x in exclude if x]
        self.terminal = TerminalManager(terminal_cfg)
        self.files = FileManager(dict(cfg.get("files", {})))
        self.docker = DockerClient(dict(cfg.get("docker", {})))
        self.power = PowerManager(dict(cfg.get("power", {})))
        self.overview_collector = OverviewCollector()
        # 🤖 Bot アイコンキャッシュ（履歴 DB と同じ場所へ永続化）
        icon_cache = str(cfg.get("bot_icon_cache") or
                         Path(str(cfg["history_db"])).parent
                         / "bot-icons.json")
        self.bot_icons = BotIconCache(icon_cache)
        self._docker_info_cache: tuple[float, dict[str, Any]] | None = None
        self._docker_info_lock = threading.Lock()

    def features(self) -> dict[str, Any]:
        """追加機能の有効状態と、画面説明に必要な最小限の詳細。"""
        files_cfg = self.cfg.get("files", {})
        terminal_cfg = self.cfg.get("terminal", {})
        try:
            user = pwd.getpwuid(os.getuid()).pw_name
        except (KeyError, OSError):
            user = str(os.getuid())
        return {
            "password_set": bool(self.cfg.get("password_hash")),
            "terminal": {
                "enabled": bool(terminal_cfg.get("enabled")),
                "shell": str(terminal_cfg.get("shell", "/bin/sh")),
                "cwd": str(terminal_cfg.get("cwd", "") or os.getcwd()),
                "user": user,
                "is_root": os.getuid() == 0,
                "host": socket.gethostname(),
                "idle_timeout_seconds": terminal_cfg.get(
                    "idle_timeout_seconds", 900),
                "max_lifetime_seconds": terminal_cfg.get(
                    "max_lifetime_seconds", 14400),
                "max_sessions": terminal_cfg.get("max_sessions", 2),
            },
            "files": {
                "enabled": bool(files_cfg.get("enabled")),
                "allow_write": bool(files_cfg.get("allow_write")),
                "max_upload_bytes": files_cfg.get(
                    "max_upload_bytes", 10 * 1024 * 1024),
                "max_edit_bytes": files_cfg.get(
                    "max_edit_bytes", 1024 * 1024),
                "roots": self.files.roots_info()
                if files_cfg.get("enabled") else [],
            },
            "docker": {
                "enabled": bool(self.cfg.get("docker", {}).get("enabled")),
                "allow_actions": bool(self.cfg.get("docker", {})
                                      .get("allow_actions")),
            },
            "power": {
                "enabled": bool(self.cfg.get("power", {}).get("enabled")),
                "allow_shutdown": bool(self.cfg.get("power", {})
                                       .get("allow_shutdown")),
                "default_delay_minutes": int(
                    self.cfg.get("power", {})
                    .get("default_delay_minutes", 1)),
                "max_delay_minutes": int(
                    self.cfg.get("power", {})
                    .get("max_delay_minutes", 1440)),
            },
        }

    @property
    def password_required(self) -> bool:
        return bool(self.cfg.get("password_hash"))

    def audit(self, record: dict[str, Any]) -> None:
        entry = {
            "time": datetime.now(timezone.utc).astimezone()
            .isoformat(timespec="seconds"),
            **record,
        }
        path = Path(str(self.cfg["audit_log"]))
        with self._audit_lock:
            if str(path.parent):
                path.parent.mkdir(parents=True, exist_ok=True)
            # 📌 上限超過時は 1 世代だけ退避
            max_bytes = int(self.cfg.get("audit_max_bytes", 5_000_000))
            try:
                if max_bytes > 0 and path.is_file() \
                        and path.stat().st_size >= max_bytes:
                    os.replace(path, path.with_name(path.name + ".1"))
            except OSError:
                pass
            with path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(entry, ensure_ascii=False) + "\n")

    def service_settings(self) -> list[dict[str, Any]]:
        """表示対象サービスの正規化済み設定一覧を返す。"""
        settings = self.cfg.get("service_settings")
        if isinstance(settings, list) and settings:
            return [dict(entry) for entry in settings
                    if isinstance(entry, dict)]
        try:
            return normalize_service_entries(
                self.cfg.get("services", []))
        except ConfigError:
            return []

    def container_map(self) -> dict[str, dict[str, Any]]:
        """設定済みコンテナ名から現在のコンテナ状態を引く。"""
        names = {str(e.get("container", ""))
                 for e in self.service_settings()
                 if e.get("container")}
        if not names or not self.docker.enabled:
            return {}
        try:
            return {str(c.get("name", "")): c
                    for c in self.docker.containers()
                    if str(c.get("name", "")) in names}
        except DockerError:
            return {}

    def container_stats_map(self) -> dict[str, dict[str, Any]]:
        if not any(e.get("container")
                   for e in self.service_settings()) \
                or not self.docker.enabled:
            return {}
        try:
            return {str(c.get("name", "")): c
                    for c in self.docker.stats()}
        except DockerError:
            return {}

    def container_inspect(self, name: str) -> dict[str, Any] | None:
        if not name or not self.docker.enabled:
            return None
        try:
            return self.docker.inspect(name)
        except DockerError:
            return None

    def verify_container(self, name: str, _store_path: str = "",
                         _heartbeat_before: int | None = None
                         ) -> dict[str, Any]:
        """設定保存後のコンテナ稼働と直近ログのエラーを確認する。"""
        deadline = time.time() + 30
        runtime: dict[str, Any] = {}
        while time.time() < deadline:
            containers = self.container_map()
            runtime = container_runtime(containers.get(name))
            if runtime["ok"]:
                break
            time.sleep(1)
        errors: list[str] = []
        sync_ok = False
        log_deadline = time.time() + 20
        while True:
            try:
                lines = self.docker.logs(
                    name, tail=80).get("lines", [])
            except DockerError:
                lines = []
            errors = [line[-200:] for line in lines
                      if re.search(r"\b(ERROR|Traceback|CRITICAL)\b",
                                   line)]
            sync_ok = any("コマンドを同期しました" in line
                          or "が起動しました" in line
                          or "ログイン" in line for line in lines)
            if sync_ok or errors or time.time() >= log_deadline:
                break
            time.sleep(2)
        active = bool(runtime.get("ok"))
        return {"active": active, "errors": errors[-5:],
                "heartbeat_before": None, "heartbeat_after": None,
                "heartbeat_ok": True, "sync_ok": sync_ok,
                "ok": active and not errors}

    def audit_entries(self, limit: int = 100) -> list[dict[str, Any]]:
        """監査ログ末尾から新しい順に最大 ``limit`` 件を返す。

        秘密値らしきキーはマスクし、壊れた行は飛ばす。
        """
        limit = max(1, min(int(limit), 1000))
        path = Path(str(self.cfg["audit_log"]))
        lines: list[str] = []
        with self._audit_lock:
            try:
                with path.open("rb") as fh:
                    fh.seek(0, os.SEEK_END)
                    size = fh.tell()
                    chunk = 65536
                    data = b""
                    # 📌 末尾から必要な行数が集まるまで遡って読む
                    while size > 0 and data.count(b"\n") <= limit:
                        read_size = min(chunk, size)
                        size -= read_size
                        fh.seek(size)
                        data = fh.read(read_size) + data
                        chunk *= 2
                lines = data.decode("utf-8", "replace").splitlines()
            except OSError:
                return []
        entries: list[dict[str, Any]] = []
        for line in reversed(lines):
            line = line.strip()
            if not line:
                continue
            try:
                record = json.loads(line)
            except ValueError:
                continue
            if isinstance(record, dict):
                entries.append(mask_audit_value(record))
            if len(entries) >= limit:
                break
        return entries

    def update_check(self) -> dict[str, Any]:
        """GitHub の最新リリースと現在版を比べる（6 時間キャッシュ）。

        summary には含めず、この API 経由でのみ取得する。
        取得失敗でも例外にせず error フィールドで返す。
        """
        repo = str(self.cfg.get("update_check_repo", "")).strip()
        if not repo:
            return {"configured": False}
        now = time.monotonic()
        with self._update_lock:
            cached = self._update_cache
            if cached and cached[1] == repo \
                    and now - cached[0] < _UPDATE_CHECK_TTL_SECONDS:
                return dict(cached[2])
            try:
                payload = self.update_fetcher(repo)
                latest = str(payload.get("tag_name", "")).strip() \
                    .lstrip("vV")
                url = str(payload.get("html_url", ""))
                if not url.startswith("https://github.com/"):
                    url = ""
                current_tuple = _version_tuple(__version__)
                latest_tuple = _version_tuple(latest)
                available = bool(
                    current_tuple is not None
                    and latest_tuple is not None
                    and latest_tuple > current_tuple)
                result: dict[str, Any] = {
                    "configured": True,
                    "current": __version__,
                    "latest": latest or None,
                    "available": available,
                    "url": url or None,
                }
            except urllib.error.HTTPError as exc:
                result = {"configured": True,
                          "current": __version__,
                          "error": f"GitHub API が HTTP {exc.code} "
                                   "を返しました"}
            except Exception as exc:
                result = {"configured": True,
                          "current": __version__,
                          "error": "更新確認に失敗しました"
                                   f"（{exc.__class__.__name__}）"}
            self._update_cache = (now, repo, result)
            return dict(result)

    def _docker_info(self) -> dict[str, Any]:
        """概要用 Docker 情報（60 秒キャッシュ、無効時は有無のみ）。"""
        now = time.monotonic()
        with self._docker_info_lock:
            cached = self._docker_info_cache
            if cached and now - cached[0] < 60:
                return cached[1]
        docker_cfg = self.cfg.get("docker", {})
        enabled = bool(docker_cfg.get("enabled"))
        info: dict[str, Any] = {
            "enabled": enabled,
            "present": None,
            "available": None,
            "version": None,
            "containers_total": None,
            "containers_running": None,
        }
        if enabled:
            available = self.docker.available()
            info["present"] = True
            info["available"] = bool(available.get("available"))
            info["version"] = available.get("version") or None
            if info["available"]:
                try:
                    containers = self.docker.containers()
                    info["containers_total"] = len(containers)
                    info["containers_running"] = sum(
                        1 for c in containers
                        if str(c.get("state", "")).lower() == "running")
                except DockerError:
                    info["available"] = False
        else:
            import shutil
            command = str(docker_cfg.get("command", "docker"))
            info["present"] = shutil.which(command) is not None
        with self._docker_info_lock:
            self._docker_info_cache = (now, info)
        return info

    def _guard(self) -> dict[str, Any]:
        guard = guard_summary(str(self.cfg.get("guard_state_dir", "")))
        if guard is None:
            return {"configured": False, "available": False,
                    "checks": {}, "events": []}
        return {"configured": True, **guard}

    def overview(self, metrics: dict[str, Any],
                 guard: dict[str, Any],
                 peers: list[dict[str, Any]] | None) -> dict[str, Any]:
        return self.overview_collector.collect(
            metrics, guard, self.features(), peers,
            len(self.cfg.get("peers", [])), self._docker_info())

    def summary(self, include_peers: bool = True,
                csrf_token: str = "", https: bool = False,
                reauth_until: float | None = None) -> dict[str, Any]:
        guard = self._guard()
        metrics = collect_metrics(self.cpu)
        peers = fetch_peers(
            self.cfg.get("peers", []),
            timeout=float(self.cfg.get("peer_timeout_seconds", 3.0))) \
            if include_peers else []
        return {
            "version": __version__,
            "metrics": metrics,
            "overview": self.overview(
                metrics, guard, peers if include_peers else None),
            "processes": top_processes(),
            "ports": listening_ports(),
            "guard": guard,
            "generated_at": int(time.time()),
            "peers": peers,
            "allow_actions": bool(self.cfg.get("allow_actions")),
            "features": self.features(),
            "csrf_token": csrf_token,
            # 🔐 HTTPS 判定と Cookie Secure・再認証期限
            # 💡 更新確認は summary をブロックしないため含めない
            "security": {
                "https": bool(https),
                "cookie_secure": bool(
                    self.cfg.get("cookie_secure") or https),
                "reauth_until": (int(reauth_until)
                                 if reauth_until else None),
            },
        }


# 🌐 リクエストハンドラー
def make_handler(app: PortalApp) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        server_version = "ServerPortal"
        sys_version = ""
        timeout = 30

        def log_message(self, format: str, *args: Any) -> None:
            return

        # 📌 応答ヘルパー
        def _send(self, status: int, body: bytes,
                  content_type: str,
                  extra_headers: dict[str, str] | None = None) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'self'; style-src 'self' 'unsafe-inline'; "
                "script-src 'self' 'unsafe-inline'; img-src 'self' data:; "
                "base-uri 'none'; form-action 'self'; frame-ancestors 'none'")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Permissions-Policy",
                             "camera=(), microphone=(), geolocation=()")
            self.send_header("Cross-Origin-Opener-Policy", "same-origin")
            for key, value in (extra_headers or {}).items():
                self.send_header(key, value)
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

        def _json(self, status: int, data: Any,
                  extra_headers: dict[str, str] | None = None) -> None:
            body = json.dumps(data, ensure_ascii=False).encode("utf-8")
            self._send(status, body, "application/json; charset=utf-8",
                       extra_headers)

        def _html(self, status: int, text: str,
                  extra_headers: dict[str, str] | None = None) -> None:
            self._send(status, text.encode("utf-8"),
                       "text/html; charset=utf-8", extra_headers)

        def _redirect(self, location: str,
                      extra_headers: dict[str, str] | None = None) -> None:
            headers = {"Location": location}
            headers.update(extra_headers or {})
            self._send(303, b"", "text/plain; charset=utf-8", headers)

        # 🔐 認証ヘルパー
        def _session_token(self) -> str | None:
            raw = self.headers.get("Cookie", "")
            jar = cookies.SimpleCookie()
            try:
                jar.load(raw)
            except cookies.CookieError:
                return None
            morsel = jar.get(SESSION_COOKIE)
            return morsel.value if morsel else None

        def _session(self) -> dict[str, Any] | None:
            return app.sessions.get(self._session_token())

        def _api_token_ok(self) -> bool:
            header = self.headers.get("Authorization", "")
            if not header.startswith("Bearer "):
                return False
            return verify_api_token(header[len("Bearer "):].strip(), app.cfg)

        def _authenticated(self) -> bool:
            if not app.password_required:
                return is_loopback(str(app.cfg["bind"]))
            return self._session() is not None or self._api_token_ok()

        def _require_auth(self) -> bool:
            if self._authenticated():
                return True
            self._json(401, {"error": "unauthorized",
                             "message": "ログインが必要です"})
            return False

        def _csrf_ok(self) -> bool:
            if not app.password_required:
                return True
            session = self._session()
            if session is None:
                return False
            provided = self.headers.get("X-CSRF-Token", "")
            return bool(provided) and hmac.compare_digest(
                provided, str(session.get("csrf", "")))

        def _read_body(self, max_bytes: int = 65536) -> bytes | None:
            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                return None
            if length < 0 or length > max_bytes:
                return None
            return self.rfile.read(length) if length else b""

        def _json_body(self,
                       max_bytes: int = 65536) -> dict[str, Any] | None:
            body = self._read_body(max_bytes)
            if body is None:
                self._json(413, {"error": "too_large",
                                 "message": "リクエストが大きすぎます"})
                return None
            try:
                payload = json.loads(body.decode("utf-8", "replace")
                                     or "{}")
            except ValueError:
                payload = {}
            return payload if isinstance(payload, dict) else {}

        def _client(self) -> str:
            return self.client_address[0] if self.client_address else ""

        def _owner(self) -> str:
            # 🔐 セッショントークン自体は保持せずハッシュで識別
            token = self._session_token() or "local"
            return hashlib.sha256(token.encode()).hexdigest()

        def _require_feature(self, name: str) -> bool:
            """追加機能の前提確認。セッション必須・無効時は 403。"""
            if not self._session():
                self._json(401, {"error": "unauthorized",
                                 "message": "ログインが必要です"})
                return False
            if not app.cfg.get(name, {}).get("enabled"):
                self._json(403, {
                    "error": "feature_disabled",
                    "message": f"{name} 機能は無効です"
                               f"（[{name}] enabled = true が必要です）"})
                return False
            return True

        def _require_csrf(self) -> bool:
            if self._csrf_ok():
                return True
            self._json(403, {"error": "csrf",
                             "message": "CSRF トークンが不正です"})
            return False

        def _is_https(self) -> bool:
            # 🌐 リバースプロキシ経由の HTTPS 判定
            forwarded = self.headers.get("X-Forwarded-Proto", "")
            first = forwarded.split(",", 1)[0].strip().lower()
            return first == "https"

        def _cookie_secure(self) -> bool:
            # 🔐 設定 true、または HTTPS 経由なら Secure を付ける
            return bool(app.cfg.get("cookie_secure")
                        or self._is_https())

        def _reauth_ok(self) -> bool:
            session = self._session()
            if not session:
                return False
            until = session.get("reauth_until")
            return isinstance(until, (int, float)) \
                and until > time.time()

        def _require_reauth(self) -> bool:
            if self._reauth_ok():
                return True
            self._json(403, {
                "error": "reauth_required",
                "message": "再認証が必要です"
                           "（パスワードを再入力してください）"})
            return False

        # 📌 GET
        def do_GET(self) -> None:
            parsed = urlparse(self.path)
            path = parsed.path
            query = parse_qs(parsed.query)
            if path == "/healthz":
                self._json(200, {"status": "ok"})
                return
            if path == "/login":
                if not app.password_required or self._session():
                    self._redirect("/")
                else:
                    self._html(200, LOGIN_HTML.replace("__ERROR__", ""))
                return
            if path == "/":
                if app.password_required and not self._session():
                    self._redirect("/login")
                    return
                self._html(200, INDEX_HTML)
                return
            if path.startswith("/api/v1/"):
                self._handle_api_get(path, query)
                return
            self._json(404, {"error": "not_found"})

        def _handle_api_get(self, path: str,
                            query: dict[str, list[str]]) -> None:
            if not self._require_auth():
                return
            session = self._session() or {}
            csrf = str(session.get("csrf", ""))
            if path == "/api/v1/summary":
                via_token = self._api_token_ok() and not self._session()
                self._json(200, app.summary(
                    include_peers=not via_token,
                    csrf_token="" if via_token else csrf,
                    https=self._is_https(),
                    reauth_until=session.get("reauth_until")
                    if not via_token else None))
                return
            if path == "/api/v1/audit":
                # 🔐 監査ログはセッション必須（API トークン不可）
                if not self._session():
                    self._json(401, {
                        "error": "unauthorized",
                        "message": "ログインが必要です"})
                    return
                try:
                    limit = int(query.get("limit", ["100"])[0])
                except ValueError:
                    limit = 100
                entries = app.audit_entries(limit)
                self._json(200, {"entries": entries,
                                 "count": len(entries)})
                return
            if path == "/api/v1/update-check":
                self._json(200, app.update_check())
                return
            if path == "/api/v1/overview":
                # 🔐 summary と同じ認証（セッション or トークン）
                via_token = self._api_token_ok() and not self._session()
                peers = None if via_token else fetch_peers(
                    app.cfg.get("peers", []),
                    timeout=float(app.cfg.get(
                        "peer_timeout_seconds", 3.0)))
                self._json(200, app.overview(
                    collect_metrics(app.cpu), app._guard(), peers))
                return
            if path == "/api/v1/metrics":
                self._json(200, {"metrics": collect_metrics(app.cpu),
                                 "processes": top_processes(),
                                 "ports": listening_ports()})
                return
            if path == "/api/v1/services":
                services = []
                containers = app.container_map()
                for entry in app.service_settings():
                    status = service_status(entry["unit"])
                    expected = entry.get("expected", "running")
                    container_name = str(entry.get("container", ""))
                    runtime = None
                    if container_name:
                        runtime = container_runtime(
                            containers.get(container_name))
                        status = {**status,
                                  "active_state":
                                  runtime["active_state"],
                                  "sub_state": runtime["sub_state"],
                                  "description":
                                  status.get("description", "")
                                  + f"（Docker: {container_name}）"}
                    if expected == "stopped":
                        # 💡 failed は「止まっているのが正常」とは言えない
                        ok = status["active_state"] == "inactive"
                    else:
                        ok = status["active_state"] == "active"
                    services.append({
                        **status,
                        "expected": expected,
                        "label": entry.get("label") or entry["unit"],
                        "ok": ok,
                        "runtime": ("container" if container_name
                                    else "systemd"),
                        "container": (runtime or {}).get("container"),
                    })
                self._json(200, {
                    "services": services,
                    "failed_units": failed_units(),
                    "failed_units_by_type": failed_units_by_type(),
                    "allow_actions": bool(app.cfg.get("allow_actions")),
                })
                return
            if path.startswith("/api/v1/services/") \
                    and path.endswith("/logs"):
                unit = unquote(path[len("/api/v1/services/"):-len("/logs")])
                entries = {e["unit"]: e
                           for e in app.service_settings()}
                if unit not in entries:
                    self._json(404, {"error": "not_configured",
                                     "message": "設定済みサービスではありません"})
                    return
                try:
                    lines = int(query.get("lines", ["100"])[0])
                except ValueError:
                    lines = 100
                container_name = str(
                    entries[unit].get("container", ""))
                if container_name:
                    try:
                        log_lines = app.docker.logs(
                            container_name,
                            tail=max(1, min(lines, 1000))
                        ).get("lines", [])
                    except DockerError as exc:
                        self._json(exc.status,
                                   {"error": "docker",
                                    "message": str(exc)})
                        return
                    self._json(200, {"unit": unit,
                                     "runtime": "container",
                                     "lines": log_lines})
                    return
                self._json(200, {"unit": unit,
                                 "lines": service_logs(unit, lines)})
                return
            if path == "/api/v1/bots" or path.startswith("/api/v1/bots/"):
                self._handle_bots_get(path, query)
                return
            if path == "/api/v1/guard":
                guard = guard_summary(str(app.cfg.get("guard_state_dir", "")))
                if guard is None:
                    guard = {"configured": False, "available": False,
                             "checks": {}, "events": []}
                else:
                    guard = {"configured": True, **guard}
                self._json(200, guard)
                return
            if path == "/api/v1/history":
                try:
                    hours = float(query.get("hours", ["24"])[0])
                except ValueError:
                    hours = 24.0
                hours = max(0.1, min(hours, 24 * 31))
                try:
                    max_points = int(
                        query.get("max_points", ["240"])[0])
                except ValueError:
                    max_points = 240
                max_points = max(10, min(max_points, 1000))
                samples = app.history.query(
                    hours, max_points=max_points)
                self._json(200, {"samples": samples,
                                 "stats": history_stats(samples)})
                return
            if path.startswith("/api/v1/terminal/"):
                self._handle_terminal_get(path, query)
                return
            if path.startswith("/api/v1/files/"):
                self._handle_files_get(path, query)
                return
            if path.startswith("/api/v1/docker/"):
                self._handle_docker_get(path, query)
                return
            if path.startswith("/api/v1/power/"):
                self._handle_power_get(path)
                return
            self._json(404, {"error": "not_found"})

        # 📌 ターミナル（GET）
        def _handle_terminal_get(self, path: str,
                                 query: dict[str, list[str]]) -> None:
            if not self._require_feature("terminal"):
                return
            if path == "/api/v1/terminal/sessions":
                try:
                    self._json(200, {"sessions":
                                     app.terminal.list_sessions(
                                         self._owner())})
                except TerminalError as exc:
                    self._json(exc.status, {"error": "terminal",
                                            "message": str(exc)})
                return
            parts = path.strip("/").split("/")
            # 🌐 /api/v1/terminal/sessions/<id>/output
            if len(parts) == 6 and parts[3] == "sessions" \
                    and parts[5] == "output":
                try:
                    since = int(query.get("since", ["0"])[0])
                except ValueError:
                    since = 0
                try:
                    self._json(200, app.terminal.output(
                        self._owner(), unquote(parts[4]), max(0, since)))
                except TerminalError as exc:
                    self._json(exc.status, {"error": "terminal",
                                            "message": str(exc)})
                return
            self._json(404, {"error": "not_found"})

        # 📁 ファイル（GET）
        def _handle_files_get(self, path: str,
                              query: dict[str, list[str]]) -> None:
            if not self._require_feature("files"):
                return

            def q(name: str, default: str = "") -> str:
                return query.get(name, [default])[0]

            try:
                root_id = int(q("root", "0"))
            except ValueError:
                self._json(400, {"error": "invalid_root",
                                 "message": "root は整数にしてください"})
                return
            rel = q("path")
            try:
                if path == "/api/v1/files/roots":
                    self._json(200, {"roots": app.files.roots_info(),
                                     "allow_write": bool(
                                         app.cfg["files"]
                                         .get("allow_write"))})
                elif path == "/api/v1/files/list":
                    result = app.files.list(
                        root_id, rel,
                        show_hidden=q("show_hidden") == "1",
                        sort=q("sort", "name"))
                    app.audit({"event": "files_list", "root": root_id,
                               "path": rel, "client": self._client()})
                    self._json(200, result)
                elif path == "/api/v1/files/read":
                    result = app.files.read_text(root_id, rel)
                    app.audit({"event": "files_read", "root": root_id,
                               "path": rel, "client": self._client()})
                    self._json(200, result)
                elif path == "/api/v1/files/search":
                    result = app.files.search(
                        root_id, rel, q("q"),
                        show_hidden=q("show_hidden") == "1")
                    app.audit({"event": "files_search",
                               "root": root_id, "path": rel,
                               "count": len(result["results"]),
                               "client": self._client()})
                    self._json(200, result)
                elif path == "/api/v1/files/tail":
                    try:
                        tail_bytes = int(q("bytes", "65536"))
                    except ValueError:
                        tail_bytes = 65536
                    result = app.files.read_tail(
                        root_id, rel, tail_bytes)
                    app.audit({"event": "files_tail", "root": root_id,
                               "path": rel, "client": self._client()})
                    self._json(200, result)
                elif path == "/api/v1/files/preview":
                    target, filename, size, ctype = \
                        app.files.preview_target(root_id, rel)
                    app.audit({"event": "files_preview",
                               "root": root_id, "path": rel,
                               "size": size, "client": self._client()})
                    self._send_file(target, filename, size,
                                    inline=True, content_type=ctype)
                elif path == "/api/v1/files/download":
                    target, filename, size = app.files.download_target(
                        root_id, rel)
                    app.audit({"event": "files_download",
                               "root": root_id, "path": rel,
                               "size": size, "client": self._client()})
                    self._send_file(target, filename, size)
                else:
                    self._json(404, {"error": "not_found"})
            except FileError as exc:
                self._json(exc.status, {"error": "files",
                                        "message": str(exc)})

        def _send_file(self, target: Path, filename: str,
                       size: int, inline: bool = False,
                       content_type: str = "") -> None:
            content_type = content_type or \
                mimetypes.guess_type(filename)[0] \
                or "application/octet-stream"
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(size))
            disposition = "inline" if inline else "attachment"
            self.send_header(
                "Content-Disposition",
                disposition + "; filename*=UTF-8''" + quote(filename))
            if inline:
                # 🖼️ プレビュー画像からのスクリプト実行を防ぐ
                self.send_header(
                    "Content-Security-Policy",
                    "default-src 'none'; sandbox")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            if self.command == "HEAD":
                return
            with target.open("rb") as fh:
                while True:
                    chunk = fh.read(262144)
                    if not chunk:
                        break
                    self.wfile.write(chunk)

        # 📌 Docker（GET）
        def _handle_docker_get(self, path: str,
                               query: dict[str, list[str]]) -> None:
            # 📌 状態だけは無効時もセッション必須で返す（説明表示用）
            if path == "/api/v1/docker/status":
                if not self._session():
                    self._json(401, {"error": "unauthorized",
                                     "message": "ログインが必要です"})
                    return
                self._json(200, app.docker.status())
                return
            if not self._require_feature("docker"):
                return
            try:
                if path == "/api/v1/docker/containers":
                    self._json(200, {"containers": app.docker.containers(),
                                     "allow_actions": bool(
                                         app.cfg["docker"]
                                         .get("allow_actions"))})
                elif path == "/api/v1/docker/images":
                    self._json(200, {"images": app.docker.images()})
                elif path == "/api/v1/docker/volumes":
                    self._json(200, {"volumes": app.docker.volumes()})
                elif path == "/api/v1/docker/networks":
                    self._json(200, {"networks": app.docker.networks()})
                elif path == "/api/v1/docker/stats":
                    ref = query.get("ref", [""])[0] or None
                    self._json(200, {"stats": app.docker.stats(ref)})
                elif path.startswith("/api/v1/docker/containers/"):
                    rest = path[len("/api/v1/docker/containers/"):]
                    ref, _, sub = rest.partition("/")
                    ref = unquote(ref)
                    if sub == "inspect":
                        self._json(200, app.docker.inspect(ref))
                    elif sub == "logs":
                        try:
                            tail = int(query.get("tail", ["200"])[0])
                        except ValueError:
                            tail = 200
                        self._json(200, app.docker.logs(
                            ref, tail,
                            timestamps=query.get(
                                "timestamps", [""])[0] == "1",
                            since=query.get("since", [""])[0]))
                    else:
                        self._json(404, {"error": "not_found"})
                else:
                    self._json(404, {"error": "not_found"})
            except DockerError as exc:
                self._json(exc.status, {"error": "docker",
                                        "message": str(exc)})


        # 🤖 電源コマンド（GET）
        def _handle_power_get(self, path: str) -> None:
            if not self._require_feature("power"):
                return
            if path == "/api/v1/power/status":
                self._json(200, app.power.status())
                return
            self._json(404, {"error": "not_found"})

        def do_HEAD(self) -> None:
            if urlparse(self.path).path == "/healthz":
                self._json(200, {"status": "ok"})
            else:
                self._json(404, {"error": "not_found"})

        # 📌 POST
        def do_POST(self) -> None:
            path = urlparse(self.path).path
            if path == "/login":
                self._handle_login()
                return
            if path == "/logout":
                if app.password_required and self._session() \
                        and not self._csrf_ok():
                    self._json(403, {"error": "csrf",
                                     "message": "CSRF トークンが不正です"})
                    return
                app.terminal.close_owner(self._owner())
                app.sessions.destroy(self._session_token())
                secure = "; Secure" if self._cookie_secure() else ""
                self._json(200, {"ok": True}, {
                    "Set-Cookie": f"{SESSION_COOKIE}=; Path=/; "
                                  f"HttpOnly; SameSite=Lax{secure}; "
                                  "Max-Age=0"})
                return
            if path == "/api/v1/reauth":
                self._handle_reauth()
                return
            if path.startswith("/api/v1/services/") \
                    and path.endswith("/action"):
                self._handle_action(path)
                return
            if path.startswith("/api/v1/bots/pm2/") \
                    and path.endswith("/action"):
                self._handle_pm2_action(path)
                return
            if path.startswith("/api/v1/bots/") \
                    and path.endswith("/settings"):
                self._handle_bot_settings_post(path)
                return
            if path.startswith("/api/v1/terminal/"):
                self._handle_terminal_post(path)
                return
            if path.startswith("/api/v1/files/"):
                self._handle_files_post(path, parse_qs(
                    urlparse(self.path).query))
                return
            if path.startswith("/api/v1/docker/"):
                self._handle_docker_post(path)
                return
            if path.startswith("/api/v1/power/"):
                self._handle_power_post(path)
                return
            self._json(404, {"error": "not_found"})

        # 🔐 再認証（危険操作の直前確認）
        def _handle_reauth(self) -> None:
            if not self._session():
                self._json(401, {"error": "unauthorized",
                                 "message": "ログインが必要です"})
                return
            if not self._require_csrf():
                return
            client = self._client()
            if app.reauth_limiter.is_blocked(client):
                app.audit({"event": "reauth_failure",
                           "client": client,
                           "reason": "rate_limited"})
                self._json(429, {
                    "error": "too_many_attempts",
                    "message": "試行回数が多すぎます。"
                               "しばらく待ってから再試行してください。"})
                return
            payload = self._json_body()
            if payload is None:
                return
            password = payload.get("password", "")
            if not isinstance(password, str):
                password = ""
            if verify_password(password,
                               str(app.cfg["password_hash"])):
                until = app.sessions.mark_reauth(
                    self._session_token(), REAUTH_TTL_SECONDS)
                if until is None:
                    self._json(401, {"error": "unauthorized",
                                     "message": "ログインが必要です"})
                    return
                app.reauth_limiter.record_success(client)
                app.audit({"event": "reauth_success",
                           "client": client})
                self._json(200, {"ok": True,
                                 "reauth_until": int(until),
                                 "expires_in": REAUTH_TTL_SECONDS})
                return
            app.reauth_limiter.record_failure(client)
            app.audit({"event": "reauth_failure", "client": client})
            self._json(401, {
                "error": "invalid_password",
                "message": "パスワードが正しくありません。"})

        # 📌 ターミナル（POST）
        def _handle_terminal_post(self, path: str) -> None:
            if not self._require_feature("terminal"):
                return
            if not self._require_csrf():
                return
            # 🔐 セッション作成と再接続は再認証必須（入力等は対象外）
            if (path == "/api/v1/terminal/sessions"
                    or path.endswith("/attach")) \
                    and not self._require_reauth():
                return
            payload = self._json_body()
            if payload is None:
                return
            owner = self._owner()
            try:
                if path == "/api/v1/terminal/sessions":
                    result = app.terminal.create(
                        owner, payload.get("cols", 100),
                        payload.get("rows", 30))
                    app.audit({"event": "terminal_start",
                               "session": result["id"][:8],
                               "client": self._client()})
                    self._json(201, result)
                    return
                parts = path.strip("/").split("/")
                if len(parts) == 6 and parts[3] == "sessions":
                    session_id = unquote(parts[4])
                    sub = parts[5]
                    if sub == "attach":
                        result = app.terminal.attach(owner, session_id)
                        app.audit({"event": "terminal_attach",
                                   "session": session_id[:8],
                                   "client": self._client()})
                        self._json(200, result)
                        return
                    if sub == "input":
                        data = str(payload.get("data", ""))
                        app.terminal.write(owner, session_id,
                                           data.encode("utf-8"))
                        self._json(200, {"ok": True})
                        return
                    if sub == "resize":
                        app.terminal.resize(owner, session_id,
                                            payload.get("cols", 100),
                                            payload.get("rows", 30))
                        self._json(200, {"ok": True})
                        return
                    if sub == "close":
                        closed = app.terminal.close(owner, session_id)
                        app.audit({"event": "terminal_close",
                                   "session": session_id[:8],
                                   "closed": closed,
                                   "client": self._client()})
                        self._json(200, {"ok": closed})
                        return
            except TerminalError as exc:
                self._json(exc.status, {"error": "terminal",
                                        "message": str(exc)})
                return
            self._json(404, {"error": "not_found"})

        # 📁 ファイル（POST）
        def _handle_files_post(self, path: str,
                               query: dict[str, list[str]]) -> None:
            if not self._require_feature("files"):
                return
            if not self._require_csrf():
                return
            files_cfg = app.cfg["files"]
            if path == "/api/v1/files/upload":
                self._handle_files_upload(query)
                return
            max_body = int(files_cfg.get("max_edit_bytes", 1_000_000)) \
                + 65536
            payload = self._json_body(max_body)
            if payload is None:
                return
            try:
                root_id = int(payload.get("root", 0))
            except (TypeError, ValueError):
                self._json(400, {"error": "invalid_root",
                                 "message": "root は整数にしてください"})
                return
            rel = str(payload.get("path", ""))
            event = path.rsplit("/", 1)[-1]
            try:
                if path == "/api/v1/files/write":
                    result = app.files.write_text(
                        root_id, rel, str(payload.get("content", "")),
                        overwrite=payload.get("overwrite") is True)
                elif path == "/api/v1/files/mkdir":
                    result = app.files.mkdir(root_id, rel)
                elif path == "/api/v1/files/copy":
                    result = app.files.copy(
                        root_id, rel, str(payload.get("new_path", "")))
                elif path == "/api/v1/files/rename":
                    result = app.files.rename(
                        root_id, rel, str(payload.get("new_path", "")))
                elif path == "/api/v1/files/delete":
                    # 🔐 完全削除だけ再認証必須（ゴミ箱移動は対象外）
                    if payload.get("permanent") is True \
                            and not self._require_reauth():
                        return
                    if payload.get("confirm") is not True:
                        self._json(400, {
                            "error": "confirm_required",
                            "message": "confirm: true が必要です"})
                        return
                    result = app.files.delete(
                        root_id, rel,
                        recursive=payload.get("recursive") is True,
                        permanent=payload.get("permanent") is True)
                else:
                    self._json(404, {"error": "not_found"})
                    return
            except FileError as exc:
                app.audit({"event": f"files_{event}_denied",
                           "root": root_id, "path": rel,
                           "status": exc.status,
                           "client": self._client()})
                self._json(exc.status, {"error": "files",
                                        "message": str(exc)})
                return
            app.audit({"event": f"files_{event}", "root": root_id,
                       "path": rel, "client": self._client()})
            self._json(200, result)

        def _handle_files_upload(self,
                                 query: dict[str, list[str]]) -> None:
            def q(name: str, default: str = "") -> str:
                return query.get(name, [default])[0]

            try:
                root_id = int(q("root", "0"))
            except ValueError:
                self._json(400, {"error": "invalid_root",
                                 "message": "root は整数にしてください"})
                return
            rel, filename = q("path"), q("name")
            max_bytes = int(app.cfg["files"]
                            .get("max_upload_bytes", 50_000_000))
            body = self._read_body(max_bytes)
            if body is None:
                self._json(413, {"error": "too_large",
                                 "message": "アップロード上限を超えています"})
                return
            try:
                result = app.files.upload(
                    root_id, rel, filename, body,
                    overwrite=q("overwrite") == "1")
            except FileError as exc:
                app.audit({"event": "files_upload_denied",
                           "root": root_id, "path": rel,
                           "name": filename, "status": exc.status,
                           "client": self._client()})
                self._json(exc.status, {"error": "files",
                                        "message": str(exc)})
                return
            app.audit({"event": "files_upload", "root": root_id,
                       "path": rel, "name": filename,
                       "size": len(body), "client": self._client()})
            self._json(200, result)

        # 📌 Docker（POST）
        def _handle_docker_post(self, path: str) -> None:
            if not self._require_feature("docker"):
                return
            if not self._require_csrf():
                return
            # 🔐 コンテナ操作は再認証必須
            if not self._require_reauth():
                return
            payload = self._json_body()
            if payload is None:
                return
            prefix = "/api/v1/docker/containers/"
            if not (path.startswith(prefix)
                    and path.endswith("/action")):
                self._json(404, {"error": "not_found"})
                return
            ref = unquote(path[len(prefix):-len("/action")])
            action = str(payload.get("action", ""))
            if payload.get("confirm") is not True:
                self._json(400, {"error": "confirm_required",
                                 "message": "confirm: true が必要です"})
                return
            try:
                result = app.docker.action(ref, action)
            except DockerError as exc:
                app.audit({"event": "docker_action_denied", "ref": ref,
                           "action": action, "status": exc.status,
                           "client": self._client()})
                self._json(exc.status, {"error": "docker",
                                        "message": str(exc)})
                return
            app.audit({"event": "docker_action", "ref": ref,
                       "action": action, "client": self._client()})
            self._json(200, result)


        # 🤖 電源コマンド（POST）
        # 🔐 セッション＋CSRF 必須（API トークン不可）。再起動／
        # シャットダウンはホスト名のタイプ入力を必須とし、
        # シャットダウンは allow_shutdown 時のみ許可する。
        def _handle_power_post(self, path: str) -> None:
            if not self._require_feature("power"):
                return
            if not self._require_csrf():
                return
            # 🔐 再起動／シャットダウン／キャンセルは再認証必須
            if path in ("/api/v1/power/reboot",
                        "/api/v1/power/shutdown",
                        "/api/v1/power/cancel") \
                    and not self._require_reauth():
                return
            payload = self._json_body()
            if payload is None:
                return
            action = path.rsplit("/", 1)[-1]
            if path not in ("/api/v1/power/reboot",
                            "/api/v1/power/shutdown",
                            "/api/v1/power/cancel"):
                self._json(404, {"error": "not_found"})
                return
            try:
                if action == "cancel":
                    if payload.get("confirm") is not True:
                        self._json(400, {
                            "error": "confirm_required",
                            "message": "confirm: true が必要です"})
                        return
                    result = app.power.cancel(payload.get("message", ""))
                else:
                    delay = payload.get(
                        "delay_minutes",
                        app.power.default_delay_minutes)
                    result = app.power.schedule(
                        action, delay, payload.get("message", ""),
                        payload.get("confirm_hostname", ""),
                        replace=payload.get("replace") is True)
            except PowerError as exc:
                app.audit({"event": "power_denied", "action": action,
                           "status": exc.status,
                           "client": self._client()})
                self._json(exc.status, {"error": "power",
                                        "message": str(exc)})
                return
            app.audit({"event": "power", "action": action,
                       "delay_minutes": result.get("delay_minutes"),
                       "message": result.get("message", ""),
                       "hostname": result.get("hostname", ""),
                       "client": self._client()})
            self._json(200, result)

        def _handle_login(self) -> None:
            if not app.password_required:
                self._redirect("/")
                return
            client = self.client_address[0] if self.client_address else ""
            if app.limiter.is_blocked(client):
                self._html(429, LOGIN_HTML.replace(
                    "__ERROR__",
                    '<p class="error">試行回数が多すぎます。'
                    'しばらく待ってから再試行してください。</p>'))
                return
            body = self._read_body()
            if body is None:
                self._html(413, LOGIN_HTML.replace(
                    "__ERROR__",
                    '<p class="error">リクエストが大きすぎます。</p>'))
                return
            form = parse_qs(body.decode("utf-8", "replace"))
            password = form.get("password", [""])[0]
            if verify_password(password, str(app.cfg["password_hash"])):
                app.limiter.record_success(client)
                token, _csrf = app.sessions.create()
                max_age = int(float(app.cfg["session_ttl_seconds"]))
                secure = "; Secure" if self._cookie_secure() else ""
                self._redirect("/", {
                    "Set-Cookie": f"{SESSION_COOKIE}={token}; Path=/; "
                                  f"HttpOnly; SameSite=Lax{secure}; "
                                  f"Max-Age={max_age}"})
                app.audit({"event": "login_success", "client": client})
                return
            app.limiter.record_failure(client)
            app.audit({"event": "login_failure", "client": client})
            self._html(401, LOGIN_HTML.replace(
                "__ERROR__",
                '<p class="error">パスワードが正しくありません。</p>'))


        # 🤖 Bot 管理コンソール（一覧・詳細・ログ）
        def _guard_checks(self) -> dict[str, Any]:
            guard = guard_summary(
                str(app.cfg.get("guard_state_dir", ""))) or {}
            checks = guard.get("checks")
            return checks if isinstance(checks, dict) else {}

        def _handle_bots_get(self, path: str,
                             query: dict[str, list[str]]) -> None:
            entries = {e["unit"]: e for e in app.service_settings()}
            checks = self._guard_checks()
            if path == "/api/v1/bots":
                bots = []
                containers = app.container_map()
                stats = app.container_stats_map()
                icon_targets: list[tuple[str, list[str]]] = []
                for entry in app.service_settings():
                    detail = unit_detail(entry["unit"])
                    icon_targets.append((
                        entry["unit"],
                        [str(f.get("path") or "")
                         for f in detail.get("environment_files", [])
                         if f.get("path")]))
                    expected = entry.get("expected", "running")
                    container_name = str(entry.get("container", ""))
                    runtime = None
                    if container_name:
                        runtime = container_runtime(
                            containers.get(container_name),
                            app.container_inspect(container_name),
                            stats.get(container_name))
                    active_state = (runtime["active_state"]
                                    if runtime else
                                    detail["active_state"])
                    if expected == "stopped":
                        ok = active_state == "inactive"
                        category = "stopped"
                    else:
                        ok = active_state == "active"
                        category = categorize(entry["unit"],
                                              entry.get("label", ""))
                    bots.append({
                        "kind": "unit",
                        "id": entry["unit"],
                        "label": entry.get("label") or entry["unit"],
                        "category": category,
                        "category_label": CATEGORY_LABELS.get(
                            category, category),
                        "expected": expected,
                        "ok": ok,
                        "active_state": active_state,
                        "sub_state": (runtime["sub_state"]
                                      if runtime else
                                      detail["sub_state"]),
                        "main_pid": (runtime["main_pid"]
                                     if runtime else
                                     detail["main_pid"]),
                        "restarts": (runtime["restarts"]
                                     if runtime else
                                     detail["restarts"]),
                        "memory_bytes": (runtime["memory_bytes"]
                                         if runtime else
                                         detail["memory_bytes"]),
                        "cpu_percent": (runtime.get("cpu_percent")
                                        if runtime else None),
                        "uptime_seconds": (runtime["uptime_seconds"]
                                           if runtime else
                                           detail["uptime_seconds"]),
                        "runtime": ("container" if container_name
                                    else "systemd"),
                        "container": (runtime or {}).get("container"),
                        "protected": entry["unit"] in (
                            "serverportal.service",
                            "tailscaled.service"),
                        "icon": app.bot_icons.icon_for(entry["unit"]),
                    })
                # 💡 pm2 配下は 1 プロセス = 1 Bot として並べる
                for proc in pm2_processes():
                    online = proc["status"] == "online"
                    bots.append({
                        "kind": "pm2",
                        "id": proc["name"],
                        "label": proc["name"] + "（pm2）",
                        "category": "pm2",
                        "category_label": CATEGORY_LABELS["pm2"],
                        "expected": "running" if online else "stopped",
                        "ok": True,
                        "active_state": ("active" if online
                                         else "inactive"),
                        "sub_state": proc["status"],
                        "main_pid": proc["pid"],
                        "restarts": proc["restarts"],
                        "memory_bytes": proc["memory_bytes"],
                        "uptime_seconds": proc["uptime_seconds"],
                        "protected": False,
                        "icon": {
                            "url": "/api/v1/bots/pm2/"
                                   + quote(proc["name"], safe="")
                                   + "/icon",
                            "username": "", "builtin": True},
                    })
                # 💡 アイコンは期限切れ分だけ裏で更新する
                app.bot_icons.refresh_async(icon_targets)
                self._json(200, {
                    "bots": bots,
                    "allow_actions": bool(app.cfg.get("allow_actions")),
                    "categories": CATEGORY_LABELS,
                })
                return
            rest = path[len("/api/v1/bots/"):]
            try:
                lines = int(query.get("lines", ["200"])[0])
            except ValueError:
                lines = 200
            lines = max(1, min(lines, 1000))
            search = query.get("q", [""])[0][:100]
            if rest.endswith("/icon"):
                unit = unquote(rest[:-len("/icon")])
                if unit.startswith("pm2/"):
                    image = (builtin_icon_svg(unit[len("pm2/"):]),
                             "image/svg+xml")
                else:
                    image = (app.bot_icons.icon_image(unit)
                             if unit in entries else None)
                if image is None:
                    self._json(404, {"error": "not_found",
                                     "message": "アイコンが"
                                                "ありません"})
                else:
                    self._send(200, image[0], image[1],
                               {"Cache-Control":
                                "private, max-age=3600"})
                return
            if rest.startswith("pm2/"):
                name = unquote(rest[len("pm2/"):])
                is_logs = name.endswith("/logs")
                if is_logs:
                    name = name[:-len("/logs")]
                if name.endswith("/settings"):
                    settings = get_pm2_settings(
                        name[:-len("/settings")])
                    if settings is None:
                        self._json(404, {"error": "not_found",
                                         "message": "設定編集に"
                                                    "対応していません"})
                    else:
                        self._json(200, settings)
                    return
                proc = next((x for x in pm2_processes()
                             if x["name"] == name), None)
                if proc is None:
                    self._json(404, {"error": "not_found",
                                     "message": "pm2 プロセスが"
                                                "ありません"})
                    return
                if is_logs:
                    source = query.get("source", ["out"])[0]
                    log_path = (proc["error_log"]
                                if source == "error"
                                else proc["out_log"])
                    raw = pm2_log_tail(log_path, lines)
                    self._json(200, {
                        "id": name, "source": source,
                        "lines": filter_lines(raw, search),
                        "total": len(raw)})
                    return
                self._json(200, {
                    "kind": "pm2", "id": name, "label": name,
                    "icon": {"url": "/api/v1/bots/pm2/"
                                    + quote(name, safe="") + "/icon",
                             "username": "", "builtin": True},
                    "category": "pm2",
                    "category_label": CATEGORY_LABELS["pm2"],
                    "detail": proc,
                    "guard_checks": related_guard_checks(
                        checks, pm2_name=name),
                    "allow_actions": bool(
                        app.cfg.get("allow_actions")),
                })
                return
            if rest.endswith("/settings"):
                unit = unquote(rest[:-len("/settings")])
                if unit not in entries:
                    self._json(404, {"error": "not_configured",
                                     "message": "設定済みサービスでは"
                                                "ありません"})
                    return
                settings = get_settings(unit)
                if settings is None:
                    self._json(404, {"error": "not_found",
                                     "message": "設定編集に"
                                                "対応していません"})
                else:
                    self._json(200, settings)
                return
            is_logs = rest.endswith("/logs")
            unit = unquote(rest[:-len("/logs")] if is_logs else rest)
            if unit not in entries:
                self._json(404, {"error": "not_configured",
                                 "message": "設定済みサービスでは"
                                            "ありません"})
                return
            entry = entries[unit]
            container_name = str(entry.get("container", ""))
            if is_logs:
                if container_name:
                    try:
                        raw = app.docker.logs(
                            container_name, tail=lines
                        ).get("lines", [])
                    except DockerError as exc:
                        self._json(exc.status,
                                   {"error": "docker",
                                    "message": str(exc)})
                        return
                    source = "docker"
                else:
                    raw = service_logs(unit, min(lines, 500))
                    source = "journal"
                self._json(200, {
                    "id": unit, "source": source,
                    "lines": filter_lines(raw, search),
                    "total": len(raw)})
                return
            detail = unit_detail(unit)
            expected = entry.get("expected", "running")
            category = ("stopped" if expected == "stopped"
                        else categorize(unit, entry.get("label", "")))
            runtime = None
            if container_name:
                containers = app.container_map()
                stats = app.container_stats_map()
                runtime = container_runtime(
                    containers.get(container_name),
                    app.container_inspect(container_name),
                    stats.get(container_name))
                detail = {**detail,
                          "active_state": runtime["active_state"],
                          "sub_state": runtime["sub_state"],
                          "main_pid": runtime["main_pid"],
                          "restarts": runtime["restarts"],
                          "memory_bytes": runtime["memory_bytes"],
                          "uptime_seconds":
                          runtime["uptime_seconds"],
                          "started_at": runtime["started_at"]}
            app.bot_icons.refresh_async([(
                unit,
                [str(f.get("path") or "")
                 for f in detail.get("environment_files", [])
                 if f.get("path")])])
            self._json(200, {
                "kind": "unit", "id": unit,
                "label": entry.get("label") or unit,
                "icon": app.bot_icons.icon_for(unit),
                "category": category,
                "category_label": CATEGORY_LABELS.get(
                    category, category),
                "expected": expected,
                "ok": (detail["active_state"] == "inactive"
                       if expected == "stopped"
                       else detail["active_state"] == "active"),
                "protected": unit in ("serverportal.service",
                                      "tailscaled.service"),
                "runtime": ("container" if container_name
                            else "systemd"),
                "container": (runtime or {}).get("container"),
                "cpu_percent": (runtime.get("cpu_percent")
                                if runtime else None),
                "detail": detail,
                "config_locations": config_locations(detail),
                "guard_checks": related_guard_checks(
                    checks, unit=unit, container=container_name),
                "allow_actions": bool(app.cfg.get("allow_actions")),
            })


        # 🤖 Bot 設定の保存（確認＋再認証＋監査＋自動ロールバック）
        def _handle_bot_settings_post(self, path: str) -> None:
            if not self._require_auth():
                return
            client = self.client_address[0] if self.client_address else ""
            if not self._csrf_ok():
                self._json(403, {"error": "csrf",
                                 "message": "CSRF トークンが不正です"})
                return
            body = self._read_body()
            if body is None:
                self._json(413, {"error": "too_large",
                                 "message": "リクエストが大きすぎます"})
                return
            try:
                payload = json.loads(body.decode("utf-8", "replace")
                                     or "{}")
                if not isinstance(payload, dict):
                    payload = {}
            except ValueError:
                payload = {}
            if payload.get("confirm") is not True:
                self._json(400, {"error": "confirm_required",
                                 "message": "confirm: true が必要です"})
                return
            changes = payload.get("changes")
            if not isinstance(changes, dict) or not changes:
                self._json(400, {"error": "invalid_changes",
                                 "message": "changes が必要です"})
                return
            rest = path[len("/api/v1/bots/"):-len("/settings")]
            is_pm2 = rest.startswith("pm2/")
            target = unquote(rest[len("pm2/"):] if is_pm2 else rest)
            if not is_pm2 and target not in {
                    e["unit"] for e in app.service_settings()}:
                self._json(404, {"error": "not_configured",
                                 "message": "設定済みサービスでは"
                                            "ありません"})
                return
            if target in ("serverportal.service",
                          "tailscaled.service"):
                self._json(403, {"error": "protected_unit",
                                 "message": "操作できません"})
                return
            if not self._require_reauth():
                app.audit({"event": "bot_settings_denied",
                           "target": target, "client": client,
                           "reason": "reauth"})
                return
            try:
                if is_pm2:
                    result = apply_pm2_settings(target, changes)
                else:
                    entry = next(
                        (e for e in app.service_settings()
                         if e["unit"] == target), {})
                    container_name = str(entry.get("container", ""))
                    if container_name:
                        def restart_container(
                                name: str = container_name) -> bool:
                            try:
                                app.docker.action(name, "restart")
                                return True
                            except DockerError:
                                return False

                        result = apply_unit_settings(
                            target, changes,
                            restart=restart_container,
                            verify=lambda store, heartbeat,
                            name=container_name:
                            app.verify_container(
                                name, store, heartbeat))
                    else:
                        result = apply_unit_settings(target, changes)
            except SettingsError as exc:
                app.audit({"event": "bot_settings_denied",
                           "target": target, "client": client,
                           "reason": str(exc)[:200]})
                self._json(400, {"error": "settings_error",
                                 "message": str(exc)})
                return
            app.audit({"event": "bot_settings", "target": target,
                       "client": client,
                       "changed": result.get("changed", []),
                       "ok": result.get("ok"),
                       "rolled_back": result.get("rolled_back")})
            self._json(200, result)

        # 🤖 pm2 プロセス操作（確認＋再認証＋監査必須）
        def _handle_pm2_action(self, path: str) -> None:
            if not self._require_auth():
                return
            name = unquote(path[len("/api/v1/bots/pm2/"):-len("/action")])
            client = self.client_address[0] if self.client_address else ""
            if not app.cfg.get("allow_actions"):
                app.audit({"event": "pm2_action_denied", "name": name,
                           "client": client, "reason": "disabled"})
                self._json(403, {"error": "actions_disabled",
                                 "message": "サービス操作は無効です"})
                return
            if not self._csrf_ok():
                app.audit({"event": "pm2_action_denied", "name": name,
                           "client": client, "reason": "csrf"})
                self._json(403, {"error": "csrf",
                                 "message": "CSRF トークンが不正です"})
                return
            body = self._read_body()
            if body is None:
                self._json(413, {"error": "too_large",
                                 "message": "リクエストが大きすぎます"})
                return
            try:
                payload = json.loads(body.decode("utf-8", "replace")
                                     or "{}")
                if not isinstance(payload, dict):
                    payload = {}
            except ValueError:
                payload = {}
            action = str(payload.get("action", ""))
            if payload.get("confirm") is not True:
                self._json(400, {"error": "confirm_required",
                                 "message": "confirm: true が必要です"})
                return
            if action not in ("start", "stop", "restart"):
                self._json(400, {"error": "invalid_action",
                                 "message": "操作は start/stop/restart"
                                            " のみです"})
                return
            if not self._require_reauth():
                app.audit({"event": "pm2_action_denied", "name": name,
                           "client": client, "reason": "reauth"})
                return
            success, message = pm2_action(name, action)
            app.audit({"event": "pm2_action", "name": name,
                       "action": action, "client": client,
                       "success": success})
            self._json(200 if success else 502,
                       {"ok": success, "message": message})

        def _handle_action(self, path: str) -> None:
            if not self._require_auth():
                return
            unit = unquote(path[len("/api/v1/services/"):-len("/action")])
            client = self.client_address[0] if self.client_address else ""
            if not app.cfg.get("allow_actions"):
                app.audit({"event": "action_denied", "unit": unit,
                           "client": client, "reason": "disabled"})
                self._json(403, {
                    "error": "actions_disabled",
                    "message": "サービス操作は無効です"
                               "（allow_actions = true が必要です）"})
                return
            entries = {e["unit"]: e for e in app.service_settings()}
            if unit not in entries:
                app.audit({"event": "action_denied", "unit": unit,
                           "client": client, "reason": "not_configured"})
                self._json(404, {"error": "not_configured",
                                 "message": "設定済みサービスではありません"})
                return
            if not self._csrf_ok():
                app.audit({"event": "action_denied", "unit": unit,
                           "client": client, "reason": "csrf"})
                self._json(403, {"error": "csrf",
                                 "message": "CSRF トークンが不正です"})
                return
            body = self._read_body()
            if body is None:
                self._json(413, {"error": "too_large",
                                 "message": "リクエストが大きすぎます"})
                return
            try:
                payload = json.loads(body.decode("utf-8", "replace") or "{}")
                if not isinstance(payload, dict):
                    payload = {}
            except ValueError:
                payload = {}
            action = str(payload.get("action", ""))
            if payload.get("confirm") is not True:
                self._json(400, {"error": "confirm_required",
                                 "message": "confirm: true が必要です"})
                return
            if action not in ("start", "stop", "restart"):
                self._json(400, {"error": "invalid_action",
                                 "message": "操作は start/stop/restart のみです"})
                return
            # 🔐 Bot 操作はパスワード再認証必須（5 分有効）
            if not self._require_reauth():
                app.audit({"event": "action_denied", "unit": unit,
                           "client": client, "reason": "reauth"})
                return
            # 🔐 意図的停止サービスは起動させず、自滅操作も塞ぐ
            if entries[unit].get("expected") == "stopped" \
                    and action != "stop":
                app.audit({"event": "action_denied", "unit": unit,
                           "client": client,
                           "reason": "expected_stopped"})
                self._json(403, {
                    "error": "expected_stopped",
                    "message": "意図的停止として設定された"
                               "サービスは起動できません"})
                return
            if unit == "serverportal.service" or (
                    unit == "tailscaled.service" and action == "stop"):
                app.audit({"event": "action_denied", "unit": unit,
                           "client": client, "reason": "protected"})
                self._json(403, {
                    "error": "protected_unit",
                    "message": "管理経路を失う操作のため"
                               "Portal からは実行できません"})
                return
            container_name = str(
                entries[unit].get("container", ""))
            if container_name:
                try:
                    result = app.docker.action(
                        container_name, action)
                    success = bool(result.get("ok"))
                    message = str(result.get("message", ""))
                except DockerError as exc:
                    app.audit({"event": "action_denied",
                               "unit": unit,
                               "container": container_name,
                               "action": action, "client": client,
                               "reason": str(exc)[:200]})
                    self._json(exc.status,
                               {"error": "docker",
                                "message": str(exc)})
                    return
            else:
                success, message = service_action(unit, action)
            app.audit({"event": "action", "unit": unit,
                       "container": container_name or None,
                       "action": action,
                       "client": client, "success": success})
            self._json(200 if success else 502,
                       {"ok": success, "message": message})

    return Handler


# 🚀 サーバー起動
def serve(cfg: dict[str, Any]) -> int:
    app = PortalApp(cfg)
    for warning in cfg.get("warnings", []):
        print(f"設定の警告: {warning}", flush=True)
    ThreadingHTTPServer.daemon_threads = True
    httpd = ThreadingHTTPServer((str(cfg["bind"]), int(cfg["port"])),
                                make_handler(app))
    app.sampler.start()
    print(f"ServerPortal {__version__} を "
          f"http://{cfg['bind']}:{cfg['port']} で起動しました"
          "（Ctrl+C で終了）", flush=True)
    if not app.password_required:
        print("警告: パスワード未設定のためループバック専用モードです。"
              "外部公開しないでください。", flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("終了します。")
    finally:
        app.terminal.shutdown()
        app.sampler.stop()
        httpd.server_close()
    return 0
