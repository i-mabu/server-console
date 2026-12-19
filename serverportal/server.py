# ------------------
# HTTP サーバーと API
# ------------------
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
import threading
import time
from datetime import datetime, timezone
from http import cookies
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, quote, unquote, urlparse

from . import __version__
from .auth import LoginLimiter, SessionStore, verify_api_token, verify_password
from .config import is_loopback
from .docker import DockerClient, DockerError
from .files import FileError, FileManager
from .terminal import TerminalError, TerminalManager
from .history import HistoryStore, Sampler
from .overview import OverviewCollector
from .power import PowerError, PowerManager
from .metrics import (CpuSampler, collect_metrics, failed_units,
                      guard_summary, listening_ports, service_action,
                      service_logs, service_status, top_processes)
from .peers import fetch_peers
from .web import INDEX_HTML, LOGIN_HTML

SESSION_COOKIE = "serverportal_session"


# ------------------
# アプリケーション状態
# ------------------
class PortalApp:
    def __init__(self, cfg: dict[str, Any]) -> None:
        self.cfg = cfg
        self.cpu = CpuSampler()
        self.sessions = SessionStore(float(cfg["session_ttl_seconds"]))
        self.limiter = LoginLimiter()
        self.history = HistoryStore(str(cfg["history_db"]))
        self.sampler = Sampler(
            self.history, self.cpu,
            float(cfg["sample_interval_seconds"]),
            float(cfg["history_retention_days"]))
        self._audit_lock = threading.Lock()
        # ------------------
        # 追加機能（既定無効の opt-in）
        # ------------------
        terminal_cfg = dict(cfg.get("terminal", {}))
        # ------------------
        # Portal の秘密値をシェルへ継承させない
        # ------------------
        exclude = [str(cfg.get("api_token_env", ""))]
        exclude += [str(p.get("token_env", ""))
                    for p in cfg.get("peers", [])]
        terminal_cfg["env_exclude"] = [x for x in exclude if x]
        self.terminal = TerminalManager(terminal_cfg)
        self.files = FileManager(dict(cfg.get("files", {})))
        self.docker = DockerClient(dict(cfg.get("docker", {})))
        self.power = PowerManager(dict(cfg.get("power", {})))
        self.overview_collector = OverviewCollector()
        self._docker_info_cache: tuple[float, dict[str, Any]] | None = None
        self._docker_info_lock = threading.Lock()

    def features(self) -> dict[str, Any]:
        """追加機能の有効状態（実パス等の詳細は含めない）。"""
        files_cfg = self.cfg.get("files", {})
        return {
            "terminal": {
                "enabled": bool(self.cfg.get("terminal", {})
                                .get("enabled")),
            },
            "files": {
                "enabled": bool(files_cfg.get("enabled")),
                "allow_write": bool(files_cfg.get("allow_write")),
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
            # ------------------
            # 上限超過時は 1 世代だけ退避
            # ------------------
            max_bytes = int(self.cfg.get("audit_max_bytes", 5_000_000))
            try:
                if max_bytes > 0 and path.is_file() \
                        and path.stat().st_size >= max_bytes:
                    os.replace(path, path.with_name(path.name + ".1"))
            except OSError:
                pass
            with path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(entry, ensure_ascii=False) + "\n")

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
                csrf_token: str = "") -> dict[str, Any]:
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
        }


# ------------------
# リクエストハンドラー
# ------------------
def make_handler(app: PortalApp) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        server_version = "ServerPortal"
        sys_version = ""
        timeout = 30

        def log_message(self, format: str, *args: Any) -> None:
            return

        # ------------------
        # 応答ヘルパー
        # ------------------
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

        # ------------------
        # 認証ヘルパー
        # ------------------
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
            # ------------------
            # セッショントークン自体は保持せずハッシュで識別
            # ------------------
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

        # ------------------
        # GET
        # ------------------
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
                    csrf_token="" if via_token else csrf))
                return
            if path == "/api/v1/overview":
                # ------------------
                # summary と同じ認証（セッション or トークン）
                # ------------------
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
                services = [service_status(u)
                            for u in app.cfg.get("services", [])]
                self._json(200, {
                    "services": services,
                    "failed_units": failed_units(),
                    "allow_actions": bool(app.cfg.get("allow_actions")),
                })
                return
            if path.startswith("/api/v1/services/") \
                    and path.endswith("/logs"):
                unit = unquote(path[len("/api/v1/services/"):-len("/logs")])
                if unit not in app.cfg.get("services", []):
                    self._json(404, {"error": "not_configured",
                                     "message": "設定済みサービスではありません"})
                    return
                try:
                    lines = int(query.get("lines", ["100"])[0])
                except ValueError:
                    lines = 100
                self._json(200, {"unit": unit,
                                 "lines": service_logs(unit, lines)})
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
                self._json(200, {"samples": app.history.query(hours)})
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

        # ------------------
        # ターミナル（GET）
        # ------------------
        def _handle_terminal_get(self, path: str,
                                 query: dict[str, list[str]]) -> None:
            if not self._require_feature("terminal"):
                return
            parts = path.strip("/").split("/")
            # ------------------
            # /api/v1/terminal/sessions/<id>/output
            # ------------------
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

        # ------------------
        # ファイル（GET）
        # ------------------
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
                       size: int) -> None:
            content_type = mimetypes.guess_type(filename)[0] \
                or "application/octet-stream"
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(size))
            self.send_header(
                "Content-Disposition",
                "attachment; filename*=UTF-8''" + quote(filename))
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

        # ------------------
        # Docker（GET）
        # ------------------
        def _handle_docker_get(self, path: str,
                               query: dict[str, list[str]]) -> None:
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
                        self._json(200, app.docker.logs(ref, tail))
                    else:
                        self._json(404, {"error": "not_found"})
                else:
                    self._json(404, {"error": "not_found"})
            except DockerError as exc:
                self._json(exc.status, {"error": "docker",
                                        "message": str(exc)})


        # ------------------
        # 電源コマンド（GET）
        # ------------------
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

        # ------------------
        # POST
        # ------------------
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
                self._json(200, {"ok": True}, {
                    "Set-Cookie": f"{SESSION_COOKIE}=; Path=/; "
                                  "HttpOnly; SameSite=Lax; Max-Age=0"})
                return
            if path.startswith("/api/v1/services/") \
                    and path.endswith("/action"):
                self._handle_action(path)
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

        # ------------------
        # ターミナル（POST）
        # ------------------
        def _handle_terminal_post(self, path: str) -> None:
            if not self._require_feature("terminal"):
                return
            if not self._require_csrf():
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

        # ------------------
        # ファイル（POST）
        # ------------------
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
                elif path == "/api/v1/files/rename":
                    result = app.files.rename(
                        root_id, rel, str(payload.get("new_path", "")))
                elif path == "/api/v1/files/delete":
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

        # ------------------
        # Docker（POST）
        # ------------------
        def _handle_docker_post(self, path: str) -> None:
            if not self._require_feature("docker"):
                return
            if not self._require_csrf():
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


        # ------------------
        # 電源コマンド（POST）
        # ------------------
        # ------------------
        # セッション＋CSRF 必須（API トークン不可）。再起動／
        # シャットダウンはホスト名のタイプ入力を必須とし、
        # シャットダウンは allow_shutdown 時のみ許可する。
        # ------------------
        def _handle_power_post(self, path: str) -> None:
            if not self._require_feature("power"):
                return
            if not self._require_csrf():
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
                secure = "; Secure" if app.cfg.get("cookie_secure") else ""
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
            if unit not in app.cfg.get("services", []):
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
            success, message = service_action(unit, action)
            app.audit({"event": "action", "unit": unit, "action": action,
                       "client": client, "success": success})
            self._json(200 if success else 502,
                       {"ok": success, "message": message})

    return Handler


# ------------------
# サーバー起動
# ------------------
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
