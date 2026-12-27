# 📌 Docker コンテナ情報の取得と操作
"""docker CLI を argv 実行（shell 不使用）して、コンテナ・イメージ・
ボリューム・ネットワーク・統計の取得と、start/stop/restart の操作を
行う。inspect では環境変数やラベル等の秘密を含みうる項目を返さず、
表示に必要な要約だけを返す。"""

from __future__ import annotations

import json
import math
import os
import re
import subprocess
from typing import Any, Callable

# 🧪 runner の型（テストでは差し替え可能）
# 🧹 runner(argv, timeout) -> (終了コード, stdout, stderr) を返す
# 呼び出し可能オブジェクト。既定は subprocess.run による実行。
Runner = Callable[[list[str], float], tuple[int, str, str]]

# 🧩 定数
_FORMAT_JSON = "{{json .}}"
_CONTAINER_REF_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.\-]{0,127}$")
_ALLOWED_ACTIONS = ("start", "stop", "restart")
_DEFAULT_TIMEOUT_SECONDS = 30.0
_LOG_MAX_LINES = 2000
_LOG_MAX_BYTES = 256 * 1024
_LOG_MAX_LINE_CHARS = 4000
_STDERR_SUMMARY_CHARS = 300
# 🔐 stderr 要約に秘密を混ぜないためのマスク
_SECRET_TEXT_RE = re.compile(
    r"(?i)((?:--?)?[\w\-]*(?:password|passwd|token|secret"
    r"|api[-_]?key|auth)[\w\-]*(?:=|\s+))\S+")
_URL_CREDENTIAL_RE = re.compile(r"(://[^:/@\s]+:)[^@\s]+@")


# ⚠️ エラー型
class DockerError(Exception):
    """Docker 操作のエラー。status は HTTP ステータス相当の整数。"""

    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = int(status)
        self.message = message


# 🧪 コンテナ参照の検証
def validate_container_ref(ref: str) -> bool:
    """コンテナ名・ID として安全な参照かどうかを返す。

    英数字で始まり、英数字と ``_ . -`` のみ、最大 128 文字。
    先頭の ``-``（オプション注入）、空白、``;``、``/`` 等は拒否する。
    """
    return isinstance(ref, str) \
        and _CONTAINER_REF_RE.fullmatch(ref) is not None


# 📌 JSON Lines の解析
def parse_json_lines(text: str) -> list[dict[str, Any]]:
    """1 行 1 JSON のテキストを辞書のリストにする。壊れた行は無視。"""
    rows: list[dict[str, Any]] = []
    if not isinstance(text, str):
        return rows
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            item = json.loads(line)
        except ValueError:
            continue
        if isinstance(item, dict):
            rows.append(item)
    return rows


# 📌 フィールド正規化ヘルパー
def _text(value: Any) -> str:
    """値を表示用文字列にする。欠落・複合型は空文字。"""
    if value is None or isinstance(value, (dict, list)):
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value).strip()


def _int(value: Any) -> int:
    """値を整数にする。変換できない場合は 0。"""
    if isinstance(value, bool):
        return int(value)
    try:
        # 📌 文字列の数値も受ける
        return int(value)
    except (TypeError, ValueError):
        return 0


def _name(value: Any) -> str:
    """コンテナ名を正規化する（先頭の / と複数名の 2 件目以降を除く）。"""
    name = _text(value).split(",", 1)[0].strip()
    return name[1:] if name.startswith("/") else name


# 📌 一覧系の解析
def parse_containers(text: str) -> list[dict[str, Any]]:
    """``docker ps -a --format '{{json .}}'`` の出力を正規化する。"""
    return [{
        "id": _text(row.get("ID")),
        "name": _name(row.get("Names")),
        "image": _text(row.get("Image")),
        "state": _text(row.get("State")),
        "status": _text(row.get("Status")),
        "ports": _text(row.get("Ports")),
        "created_at": _text(row.get("CreatedAt")),
        "running_for": _text(row.get("RunningFor")),
        "networks": _text(row.get("Networks")),
        "size": _text(row.get("Size")),
        "health": _health_from_status(_text(row.get("Status"))),
    } for row in parse_json_lines(text)]


# 📌 Status 文字列からヘルス状態を取り出す
def _health_from_status(status: str) -> str:
    lowered = status.casefold()
    if "(healthy)" in lowered:
        return "healthy"
    if "(unhealthy)" in lowered:
        return "unhealthy"
    if "(health: starting)" in lowered:
        return "starting"
    return ""


def parse_images(text: str) -> list[dict[str, Any]]:
    """``docker images --format '{{json .}}'`` の出力を正規化する。

    dangling イメージ（repository / tag が ``<none>``）もそのまま含める。
    """
    return [{
        "id": _text(row.get("ID")),
        "repository": _text(row.get("Repository")),
        "tag": _text(row.get("Tag")),
        "size": _text(row.get("Size")),
        "created_at": _text(row.get("CreatedAt")),
    } for row in parse_json_lines(text)]


def parse_volumes(text: str) -> list[dict[str, Any]]:
    """``docker volume ls --format '{{json .}}'`` の出力を正規化する。"""
    return [{
        "name": _text(row.get("Name")),
        "driver": _text(row.get("Driver")),
    } for row in parse_json_lines(text)]


def parse_networks(text: str) -> list[dict[str, Any]]:
    """``docker network ls --format '{{json .}}'`` の出力を正規化する。"""
    return [{
        "id": _text(row.get("ID")),
        "name": _text(row.get("Name")),
        "driver": _text(row.get("Driver")),
        "scope": _text(row.get("Scope")),
    } for row in parse_json_lines(text)]


def parse_stats(text: str) -> list[dict[str, Any]]:
    """``docker stats --no-stream --format '{{json .}}'`` を正規化する。"""
    return [{
        "id": _text(row.get("ID")),
        "name": _name(row.get("Name")),
        "cpu_percent": _text(row.get("CPUPerc")),
        "memory_usage": _text(row.get("MemUsage")),
        "mem_percent": _text(row.get("MemPerc")),
        "net_io": _text(row.get("NetIO")),
        "block_io": _text(row.get("BlockIO")),
        "pids": _int(row.get("PIDs")),
    } for row in parse_json_lines(text)]


# 🔐 stderr 要約（切り詰め＋秘密マスク）
def _stderr_summary(stderr: str) -> str:
    text = _SECRET_TEXT_RE.sub(r"\1***", stderr or "")
    text = _URL_CREDENTIAL_RE.sub(r"\1***@", text)
    # 📌 制御文字を除き、空白を畳んで 1 行にする
    text = re.sub(r"[\x00-\x1f\x7f]+", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) > _STDERR_SUMMARY_CHARS:
        text = text[:_STDERR_SUMMARY_CHARS].rstrip() + "…"
    return text


# 📌 既定 runner（subprocess、shell 不使用）
def _docker_env() -> dict[str, str]:
    """🔐 接続先をローカルソケットに固定する環境を返す。

    DOCKER_HOST 等が Portal の環境に混入していても、認証なし
    TCP のリモートデーモンへ繋がないよう取り除く。
    """
    env = dict(os.environ)
    for name in ("DOCKER_HOST", "DOCKER_CONTEXT", "DOCKER_TLS",
                 "DOCKER_TLS_VERIFY", "DOCKER_CERT_PATH"):
        env.pop(name, None)
    return env


def _default_runner(argv: list[str],
                    timeout: float) -> tuple[int, str, str]:
    proc = subprocess.run(argv, capture_output=True, text=True,
                          encoding="utf-8", errors="replace",
                          timeout=timeout, check=False,
                          env=_docker_env())
    return proc.returncode, proc.stdout or "", proc.stderr or ""


# ⚙️ 設定値の正規化
def _timeout_seconds(value: Any) -> float:
    if isinstance(value, bool):
        return _DEFAULT_TIMEOUT_SECONDS
    try:
        seconds = float(value)
    except (TypeError, ValueError):
        return _DEFAULT_TIMEOUT_SECONDS
    if not math.isfinite(seconds) or seconds <= 0:
        return _DEFAULT_TIMEOUT_SECONDS
    return min(seconds, 300.0)


# 📌 Docker クライアント
class DockerClient:
    """docker CLI の薄いラッパー。

    cfg キー: ``enabled`` / ``allow_actions``（真偽値、既定は無効）、
    ``command``（既定 ``"docker"``、絶対パス可）、
    ``timeout_seconds``（既定 30 秒）。
    ``enabled`` が無効な間、取得・操作系は DockerError(403) になる。
    ただし ``available()`` は doctor 用に有効・無効によらず確認する。
    """

    def __init__(self, cfg: dict[str, Any] | None = None,
                 runner: Runner | None = None) -> None:
        cfg = cfg if isinstance(cfg, dict) else {}
        self.enabled = bool(cfg.get("enabled", False))
        self.allow_actions = bool(cfg.get("allow_actions", False))
        command = cfg.get("command", "docker")
        command = command.strip() if isinstance(command, str) else ""
        if any(ch in command for ch in ";|&<>$`\n\r"):
            raise ValueError(
                "docker.command にシェル記号は使えません")
        self.command = command or "docker"
        self.timeout_seconds = _timeout_seconds(
            cfg.get("timeout_seconds", _DEFAULT_TIMEOUT_SECONDS))
        self._runner = runner if runner is not None else _default_runner

    # ⚠️ 共通実行（エラー変換）
    def _run(self, argv: list[str],
             check_enabled: bool = True) -> tuple[str, str]:
        if check_enabled and not self.enabled:
            raise DockerError(
                403, "Docker 機能は無効です"
                     "（設定で docker.enabled = true が必要です）")
        try:
            code, stdout, stderr = self._runner(
                argv, self.timeout_seconds)
        except FileNotFoundError:
            raise DockerError(
                503, "Docker コマンドが見つかりません"
                     "（未導入か、docker.command の設定を確認してください）"
            ) from None
        except subprocess.TimeoutExpired:
            raise DockerError(
                504, "Docker コマンドがタイムアウトしました"
                     f"（{self.timeout_seconds:g} 秒）") from None
        except PermissionError:
            raise DockerError(
                503, "Docker コマンドを実行できません"
                     "（実行権限を確認してください）") from None
        except OSError:
            raise DockerError(
                503, "Docker コマンドを実行できませんでした") from None
        if code != 0:
            summary = _stderr_summary(stderr)
            message = "Docker コマンドが失敗しました" \
                "（Docker デーモンが起動しているか確認してください）"
            if summary:
                message = f"{message}: {summary}"
            raise DockerError(502, message)
        return stdout or "", stderr or ""

    # 🧪 参照検証（不正なら 400）
    @staticmethod
    def _require_ref(ref: str) -> str:
        if not validate_container_ref(ref):
            raise DockerError(400, "コンテナ名または ID が不正です")
        return ref

    # 📌 一覧取得
    def containers(self) -> list[dict[str, Any]]:
        stdout, _stderr = self._run(
            [self.command, "ps", "-a", "--format", _FORMAT_JSON])
        return parse_containers(stdout)

    def images(self) -> list[dict[str, Any]]:
        stdout, _stderr = self._run(
            [self.command, "images", "--format", _FORMAT_JSON])
        return parse_images(stdout)

    def volumes(self) -> list[dict[str, Any]]:
        stdout, _stderr = self._run(
            [self.command, "volume", "ls", "--format", _FORMAT_JSON])
        return parse_volumes(stdout)

    def networks(self) -> list[dict[str, Any]]:
        stdout, _stderr = self._run(
            [self.command, "network", "ls", "--format", _FORMAT_JSON])
        return parse_networks(stdout)

    def stats(self, ref: str | None = None) -> list[dict[str, Any]]:
        argv = [self.command, "stats", "--no-stream",
                "--format", _FORMAT_JSON]
        if ref is not None:
            # 🧪 stats は -- の受理が不明なため検証済み参照を直接置く
            argv.append(self._require_ref(ref))
        stdout, _stderr = self._run(argv)
        return parse_stats(stdout)

    # 📌 inspect 要約（env・labels は返さない）
    def inspect(self, ref: str) -> dict[str, Any]:
        stdout, _stderr = self._run(
            [self.command, "inspect", "--", self._require_ref(ref)])
        try:
            data = json.loads(stdout)
        except ValueError:
            data = None
        if not isinstance(data, list) or not data \
                or not isinstance(data[0], dict):
            raise DockerError(
                502, "Docker inspect の応答を解析できませんでした")
        return _inspect_summary(data[0])

    # 📝 ログ取得
    def logs(self, ref: str, tail: int = 200,
             timestamps: bool = False,
             since: str = "") -> dict[str, Any]:
        if isinstance(tail, bool):
            tail = 200
        try:
            tail = int(tail)
        except (TypeError, ValueError):
            tail = 200
        tail = max(1, min(tail, _LOG_MAX_LINES))
        argv = [self.command, "logs", "--tail", str(tail)]
        if timestamps:
            argv.append("--timestamps")
        if since:
            # 🧪 相対期間（10m / 1h 等）だけを受け付ける
            if not re.fullmatch(r"[0-9]{1,6}[smhd]", str(since)):
                raise DockerError(
                    400, "since は 10m / 1h のような相対期間にしてください")
            argv.extend(["--since", str(since)])
        argv.extend(["--", self._require_ref(ref)])
        stdout, stderr = self._run(argv)
        # ⚠️ コンテナの標準エラー出力もログとして結合する
        combined = stdout
        if stderr:
            if combined and not combined.endswith("\n"):
                combined += "\n"
            combined += stderr
        return {"lines": _truncate_log_lines(combined, tail)}

    # 📌 start / stop / restart
    def action(self, ref: str, action: str) -> dict[str, Any]:
        if not self.allow_actions:
            raise DockerError(
                403, "Docker コンテナの操作は無効です"
                     "（設定で docker.allow_actions = true が必要です）")
        if action not in _ALLOWED_ACTIONS:
            raise DockerError(
                400, "許可されていない操作です"
                     "（start / stop / restart のみ）")
        ref = self._require_ref(ref)
        # ⚙️ -- でオプション解釈を止める（参照も検証済み）
        self._run([self.command, action, "--", ref])
        return {"ok": True, "message": f"{ref} を {action} しました"}

    # 📌 状態まとめ（未稼働理由と件数を UI へ返す）
    def status(self) -> dict[str, Any]:
        info = self.available()
        result: dict[str, Any] = {
            "enabled": self.enabled,
            "allow_actions": self.allow_actions,
            "available": info["available"],
            "version": info["version"],
            "error": info["error"],
            "containers": None,
            "running": None,
        }
        if self.enabled and info["available"]:
            try:
                rows = self.containers()
                result["containers"] = len(rows)
                result["running"] = sum(
                    1 for r in rows
                    if r["state"].casefold() == "running")
            except DockerError as exc:
                result["available"] = False
                result["error"] = str(exc)
        return result

    # 🧪 利用可否確認（doctor 用、例外を投げない）
    def available(self) -> dict[str, Any]:
        try:
            stdout, _stderr = self._run(
                [self.command, "version", "--format",
                 "{{.Server.Version}}"],
                check_enabled=False)
        except DockerError as exc:
            return {"available": False, "version": "",
                    "error": str(exc)}
        # 📌 doctor を落とさない
        except Exception as exc:
            return {"available": False, "version": "",
                    "error": "Docker の状態を確認できませんでした"
                             f"（{exc.__class__.__name__}）"}
        version = stdout.strip().splitlines()[0].strip() \
            if stdout.strip() else ""
        if not version:
            return {"available": False, "version": "",
                    "error": "Docker サーバーへ接続できません"
                             "（デーモンが起動しているか確認してください）"}
        return {"available": True, "version": version[:100], "error": ""}


# 📝 ログの行数・バイト上限での切り詰め
def _truncate_log_lines(text: str, max_lines: int) -> list[str]:
    encoded = text.encode("utf-8", "replace")
    if len(encoded) > _LOG_MAX_BYTES:
        # 📝 直近のログを残すため末尾だけを保持する
        text = encoded[-_LOG_MAX_BYTES:].decode("utf-8", "replace")
        # 📌 途中から始まる先頭行は捨てる
        _partial, _sep, text = text.partition("\n")
    lines = text.splitlines()
    lines = [line[:_LOG_MAX_LINE_CHARS] for line in lines]
    return lines[-max_lines:]


# 📌 inspect 要約の組み立て
def _inspect_summary(item: dict[str, Any]) -> dict[str, Any]:
    config = item.get("Config") if isinstance(item.get("Config"), dict) \
        else {}
    state = item.get("State") if isinstance(item.get("State"), dict) \
        else {}
    network = item.get("NetworkSettings") \
        if isinstance(item.get("NetworkSettings"), dict) else {}
    host_config = item.get("HostConfig") \
        if isinstance(item.get("HostConfig"), dict) else {}
    # 🧹 停止中は Ports が空のことがあるため PortBindings を使う
    ports_source = network.get("Ports")
    if not isinstance(ports_source, dict) or not ports_source:
        ports_source = host_config.get("PortBindings")
    networks = network.get("Networks")
    return {
        "id": _text(item.get("Id")),
        "name": _name(item.get("Name")),
        "image": _text(config.get("Image")) or _text(item.get("Image")),
        "created": _text(item.get("Created")),
        "state": {
            "status": _text(state.get("Status")),
            "running": bool(state.get("Running")),
            "exit_code": _int(state.get("ExitCode")),
            "started_at": _text(state.get("StartedAt")),
            "finished_at": _text(state.get("FinishedAt")),
        },
        "restart_count": _int(item.get("RestartCount")),
        "health": _text((state.get("Health") or {}).get("Status"))
        if isinstance(state.get("Health"), dict) else "",
        "restart_policy": _text(
            (host_config.get("RestartPolicy") or {}).get("Name"))
        if isinstance(host_config.get("RestartPolicy"), dict) else "",
        "memory_limit_bytes": _int(host_config.get("Memory")),
        "cpu_limit": _int(host_config.get("NanoCpus")),
        "user": _text(config.get("User")),
        "working_dir": _text(config.get("WorkingDir")),
        "platform": _text(item.get("Platform")),
        "ports": _inspect_ports(ports_source),
        "mounts": _inspect_mounts(item.get("Mounts")),
        "networks": sorted(networks) if isinstance(networks, dict)
        else [],
    }


def _inspect_ports(source: Any) -> list[dict[str, Any]]:
    ports: list[dict[str, Any]] = []
    if not isinstance(source, dict):
        return ports
    for container_port, bindings in source.items():
        port_text = _text(container_port)
        protocol = port_text.rsplit("/", 1)[1] \
            if "/" in port_text else "tcp"
        if not isinstance(bindings, list) or not bindings:
            ports.append({
                "container_port": port_text,
                "host_ip": "",
                "host_port": "",
                "protocol": protocol or "tcp",
            })
            continue
        for binding in bindings:
            if not isinstance(binding, dict):
                continue
            ports.append({
                "container_port": port_text,
                "host_ip": _text(binding.get("HostIp")),
                "host_port": _text(binding.get("HostPort")),
                "protocol": protocol or "tcp",
            })
    # 🎨 表示順を安定させる（ポート番号順）
    def sort_key(entry: dict[str, Any]) -> tuple[int, str, str]:
        number = entry["container_port"].split("/", 1)[0]
        return (_int(number), entry["protocol"], entry["host_port"])

    return sorted(ports, key=sort_key)


def _inspect_mounts(source: Any) -> list[dict[str, Any]]:
    mounts: list[dict[str, Any]] = []
    if not isinstance(source, list):
        return mounts
    for mount in source:
        if not isinstance(mount, dict):
            continue
        mode = _text(mount.get("Mode"))
        if not mode and isinstance(mount.get("RW"), bool):
            mode = "rw" if mount["RW"] else "ro"
        mounts.append({
            "type": _text(mount.get("Type")),
            "source": _text(mount.get("Source")),
            "destination": _text(mount.get("Destination")),
            "mode": mode,
        })
    return mounts
