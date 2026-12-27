# ⚙️ 設定の読み込みと検証
"""TOML 設定の読み込みと検証。fail-closed を原則とし、パスワード未設定
のままループバック以外へバインドする設定はエラーにする。"""

from __future__ import annotations

import base64
import ipaddress
import re
import tomllib
from pathlib import Path
from typing import Any


class ConfigError(Exception):
    """設定エラー。"""


# 🧪 検証ヘルパー
_UNIT_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.@:\\-]*$")
_ENV_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
# 🌐 GitHub の "owner/repo" 形式
_REPO_RE = re.compile(
    r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?"
    r"/[A-Za-z0-9._-]{1,100}$")
_KNOWN_PORTAL_KEYS = {
    "bind", "port", "password_hash", "api_token_env",
    "session_ttl_seconds", "allow_actions", "services",
    "guard_state_dir", "history_db", "audit_log",
    "sample_interval_seconds", "history_retention_days",
    "cookie_secure", "peer_timeout_seconds", "audit_max_bytes",
    "update_check_repo",
}
_KNOWN_PEER_KEYS = {"name", "url", "token_env"}
_KNOWN_TERMINAL_KEYS = {
    "enabled", "shell", "shell_args", "cwd", "max_sessions",
    "idle_timeout_seconds", "max_lifetime_seconds", "scrollback_bytes",
}
_KNOWN_FILES_KEYS = {
    "enabled", "roots", "allow_write", "max_upload_bytes",
    "max_edit_bytes", "trash",
}
_KNOWN_DOCKER_KEYS = {
    "enabled", "allow_actions", "command", "timeout_seconds",
}
_KNOWN_POWER_KEYS = {
    "enabled", "allow_shutdown", "default_delay_minutes",
    "max_delay_minutes", "command", "timeout_seconds",
    "scheduled_path",
}


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


# 🔐 bool 項目の型検証（文字列 "false" 等の真値化を防ぐ）
def _bool_field(table: dict[str, Any], key: str, default: bool,
                label: str) -> bool:
    value = table.get(key, default)
    if not isinstance(value, bool):
        raise ConfigError(
            f"{label} は true/false（引用符なし）で書いてください")
    return value


def password_hash_problem(stored: str) -> str | None:
    """ハッシュ形式の問題を返す。正常なら None。"""
    try:
        scheme, iter_text, salt_b64, digest_b64 = stored.split("$", 3)
        iterations = int(iter_text)
        salt = base64.b64decode(salt_b64, validate=True)
        digest = base64.b64decode(digest_b64, validate=True)
    except (ValueError, TypeError):
        return "password_hash の形式が不正です（set-password で設定し直してください）"
    if scheme != "pbkdf2_sha256":
        return "password_hash の方式が不正です（set-password で設定し直してください）"
    if not 1 <= iterations <= 2_000_000:
        return "password_hash の反復回数が範囲外です（set-password で設定し直してください）"
    if len(salt) < 8 or len(digest) < 16:
        return "password_hash が短すぎます（set-password で設定し直してください）"
    return None


def is_loopback(bind: str) -> bool:
    if bind in ("localhost",):
        return True
    try:
        return ipaddress.ip_address(bind).is_loopback
    except ValueError:
        return False


# ⚙️ 設定読み込み
def load_config(path: str | Path) -> dict[str, Any]:
    p = Path(path)
    if not p.is_file():
        raise ConfigError(f"設定ファイルが見つかりません: {p}")
    try:
        with p.open("rb") as fh:
            raw = tomllib.load(fh)
    except tomllib.TOMLDecodeError as exc:
        raise ConfigError(f"TOML の解析に失敗しました: {exc}") from exc
    return validate_config(raw)


# 🧪 追加機能（ターミナル/ファイル/Docker）の検証
# 📌 3 機能とも既定無効の明示 opt-in。有効化には password_hash が
# 必須（validate_config の末尾で確認する）。
def _section_table(raw: Any, name: str) -> dict[str, Any]:
    if raw is None:
        return {}
    if not isinstance(raw, dict):
        raise ConfigError(f"[{name}] はテーブルである必要があります")
    return raw


def _validate_terminal(raw: Any) -> dict[str, Any]:
    table = _section_table(raw, "terminal")
    cfg = {
        "enabled": _bool_field(table, "enabled", False,
                               "terminal.enabled"),
        "shell": str(table.get("shell", "/bin/bash")),
        "shell_args": table.get("shell_args", ["-l"]),
        "cwd": str(table.get("cwd", "")),
        "max_sessions": table.get("max_sessions", 3),
        "idle_timeout_seconds": table.get("idle_timeout_seconds", 900),
        "max_lifetime_seconds": table.get("max_lifetime_seconds", 14400),
        "scrollback_bytes": table.get("scrollback_bytes", 262144),
    }
    if not cfg["shell"].startswith("/") or "\x00" in cfg["shell"]:
        raise ConfigError(
            "terminal.shell は絶対パスにしてください（例: /bin/bash）")
    if not isinstance(cfg["shell_args"], list) or not all(
            isinstance(x, str) and "\x00" not in x
            for x in cfg["shell_args"]):
        raise ConfigError("terminal.shell_args は文字列の配列にしてください")
    if cfg["cwd"] and not cfg["cwd"].startswith("/"):
        raise ConfigError("terminal.cwd は絶対パスにしてください")
    if isinstance(cfg["max_sessions"], bool) \
            or not isinstance(cfg["max_sessions"], int) \
            or not 1 <= cfg["max_sessions"] <= 20:
        raise ConfigError("terminal.max_sessions は 1〜20 の整数にしてください")
    for key, lo, hi in (("idle_timeout_seconds", 30, 86400),
                        ("max_lifetime_seconds", 60, 7 * 86400)):
        if not _is_number(cfg[key]) or not lo <= cfg[key] <= hi:
            raise ConfigError(
                f"terminal.{key} は {lo}〜{hi} にしてください")
    if isinstance(cfg["scrollback_bytes"], bool) \
            or not isinstance(cfg["scrollback_bytes"], int) \
            or not 4096 <= cfg["scrollback_bytes"] <= 16_000_000:
        raise ConfigError(
            "terminal.scrollback_bytes は 4096〜16000000 の整数にしてください")
    return cfg


def _validate_files(raw: Any) -> dict[str, Any]:
    table = _section_table(raw, "files")
    cfg = {
        "enabled": _bool_field(table, "enabled", False,
                               "files.enabled"),
        "roots": table.get("roots", []),
        "allow_write": _bool_field(table, "allow_write", False,
                                   "files.allow_write"),
        "max_upload_bytes": table.get("max_upload_bytes", 50_000_000),
        "max_edit_bytes": table.get("max_edit_bytes", 1_000_000),
        "trash": _bool_field(table, "trash", True, "files.trash"),
    }
    if not isinstance(cfg["roots"], list) or not all(
            isinstance(x, str) and x.startswith("/") and "\x00" not in x
            for x in cfg["roots"]):
        raise ConfigError(
            "files.roots は絶対パスの配列にしてください"
            "（例: roots = [\"/srv\"]）")
    if len(cfg["roots"]) > 20:
        raise ConfigError("files.roots は 20 件以下にしてください")
    for key, hi in (("max_upload_bytes", 2_000_000_000),
                    ("max_edit_bytes", 100_000_000)):
        if isinstance(cfg[key], bool) or not isinstance(cfg[key], int) \
                or not 1024 <= cfg[key] <= hi:
            raise ConfigError(
                f"files.{key} は 1024〜{hi} の整数にしてください")
    if cfg["enabled"] and not cfg["roots"]:
        raise ConfigError(
            "files.enabled = true には files.roots が必要です"
            "（見せてよいディレクトリだけを列挙してください）")
    if cfg["allow_write"] and not cfg["enabled"]:
        raise ConfigError(
            "files.allow_write = true には files.enabled = true が必要です")
    return cfg


def _validate_docker(raw: Any) -> dict[str, Any]:
    table = _section_table(raw, "docker")
    cfg = {
        "enabled": _bool_field(table, "enabled", False,
                               "docker.enabled"),
        "allow_actions": _bool_field(table, "allow_actions", False,
                                     "docker.allow_actions"),
        "command": str(table.get("command", "docker")),
        "timeout_seconds": table.get("timeout_seconds", 15),
    }
    if not cfg["command"] or any(c.isspace() for c in cfg["command"]) \
            or "\x00" in cfg["command"]:
        raise ConfigError(
            "docker.command は空白を含まないコマンド名か絶対パスにしてください")
    if "/" in cfg["command"] and not cfg["command"].startswith("/"):
        raise ConfigError("docker.command のパスは絶対パスにしてください")
    if not _is_number(cfg["timeout_seconds"]) \
            or not 1 <= cfg["timeout_seconds"] <= 300:
        raise ConfigError("docker.timeout_seconds は 1〜300 にしてください")
    if cfg["allow_actions"] and not cfg["enabled"]:
        raise ConfigError(
            "docker.allow_actions = true には docker.enabled = true が必要です")
    return cfg


# 🧪 電源コマンドの検証
# 🚀 既定無効の明示 opt-in。シャットダウンは再起動よりさらに分離し、
# allow_shutdown が無い限り API でも拒否する。
def _validate_power(raw: Any) -> dict[str, Any]:
    table = _section_table(raw, "power")
    cfg = {
        "enabled": _bool_field(table, "enabled", False,
                               "power.enabled"),
        "allow_shutdown": _bool_field(table, "allow_shutdown", False,
                                      "power.allow_shutdown"),
        "default_delay_minutes": table.get("default_delay_minutes", 1),
        "max_delay_minutes": table.get("max_delay_minutes", 1440),
        "command": str(table.get("command", "shutdown")),
        "timeout_seconds": table.get("timeout_seconds", 15),
        "scheduled_path": str(table.get(
            "scheduled_path", "/run/systemd/shutdown/scheduled")),
    }
    for key in ("default_delay_minutes", "max_delay_minutes"):
        if isinstance(cfg[key], bool) \
                or not isinstance(cfg[key], int) \
                or not 0 <= cfg[key] <= 10080:
            raise ConfigError(
                f"power.{key} は 0〜10080 の整数（分）にしてください")
    if cfg["default_delay_minutes"] > cfg["max_delay_minutes"]:
        raise ConfigError(
            "power.default_delay_minutes は "
            "power.max_delay_minutes 以下にしてください")
    if not cfg["command"] or any(c.isspace() for c in cfg["command"]) \
            or "\x00" in cfg["command"]:
        raise ConfigError(
            "power.command は空白を含まないコマンド名か絶対パスにしてください")
    if "/" in cfg["command"] and not cfg["command"].startswith("/"):
        raise ConfigError("power.command のパスは絶対パスにしてください")
    if not _is_number(cfg["timeout_seconds"]) \
            or not 1 <= cfg["timeout_seconds"] <= 300:
        raise ConfigError("power.timeout_seconds は 1〜300 にしてください")
    if not cfg["scheduled_path"].startswith("/") \
            or "\x00" in cfg["scheduled_path"]:
        raise ConfigError(
            "power.scheduled_path は絶対パスにしてください")
    if cfg["allow_shutdown"] and not cfg["enabled"]:
        raise ConfigError(
            "power.allow_shutdown = true には "
            "power.enabled = true が必要です")
    return cfg


# ⚙️ services 設定の正規化（文字列形式とテーブル形式の両対応）
def normalize_service_entries(raw: Any) -> list[dict[str, Any]]:
    """services を [{unit, expected, label, container}] にそろえる。

    文字列要素は従来形式（expected="running"、label=ユニット名）。
    テーブル要素は {unit, expected, label, container} で、container は
    Docker 移行済み Bot のコンテナ名（状態・ログ・操作・設定保存の
    再起動先を Docker へ分岐し、旧 systemd 版との二重稼働を防ぐ）。
    不正な expected 等は ConfigError。
    """
    if not isinstance(raw, list):
        raise ConfigError(
            "portal.services は systemd ユニット名の配列にしてください"
            "（英数字と _ . @ : - のみ、先頭は英数字）")
    entries: list[dict[str, Any]] = []
    for item in raw:
        container = ""
        if isinstance(item, str):
            unit, expected, label = item, "running", item
        elif isinstance(item, dict):
            unknown = set(item) - {"unit", "expected", "label",
                                   "container"}
            if unknown:
                raise ConfigError(
                    "portal.services のテーブルに未知のキーがあります: "
                    + ", ".join(sorted(str(k) for k in unknown)))
            unit = item.get("unit", "")
            expected = item.get("expected", "running")
            label = item.get("label", "")
            if not isinstance(label, str) or len(label) > 100 \
                    or any(ord(c) < 0x20 for c in label):
                raise ConfigError(
                    "portal.services の label は 100 文字以内の"
                    "文字列にしてください")
            label = label.strip() or (unit if isinstance(unit, str)
                                      else "")
            container = item.get("container", "")
            if not isinstance(container, str) or (
                    container and not re.fullmatch(
                        r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}",
                        container)):
                raise ConfigError(
                    "portal.services の container はコンテナ名に"
                    "してください（英数字と _ . - のみ）")
        else:
            raise ConfigError(
                "portal.services の要素は文字列か"
                "{unit, expected, label, container} テーブルに"
                "してください")
        if not isinstance(unit, str) or not _UNIT_RE.match(unit):
            raise ConfigError(
                "portal.services は systemd ユニット名の配列にしてください"
                "（英数字と _ . @ : - のみ、先頭は英数字）")
        if expected not in ("running", "stopped"):
            raise ConfigError(
                "portal.services の expected は "
                '"running" か "stopped" にしてください')
        entries.append({"unit": unit, "expected": expected,
                        "label": label or unit,
                        "container": container})
    return entries


def validate_config(raw: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise ConfigError("設定の最上位はテーブルである必要があります")
    portal = raw.get("portal", {})
    if not isinstance(portal, dict):
        raise ConfigError("[portal] はテーブルである必要があります")
    cfg: dict[str, Any] = {
        "bind": str(portal.get("bind", "127.0.0.1")),
        "port": portal.get("port", 8801),
        "password_hash": str(portal.get("password_hash", "")),
        "api_token_env": str(portal.get("api_token_env", "")),
        "session_ttl_seconds": portal.get("session_ttl_seconds", 28800),
        "allow_actions": _bool_field(portal, "allow_actions", False,
                                     "portal.allow_actions"),
        "services": portal.get("services", []),
        "guard_state_dir": str(portal.get("guard_state_dir", "")),
        "history_db": str(portal.get("history_db",
                                     "./serverportal-history.sqlite3")),
        "audit_log": str(portal.get("audit_log",
                                    "./serverportal-audit.jsonl")),
        "sample_interval_seconds": portal.get("sample_interval_seconds", 60),
        "history_retention_days": portal.get("history_retention_days", 30),
        "cookie_secure": _bool_field(portal, "cookie_secure", False,
                                     "portal.cookie_secure"),
        "peer_timeout_seconds": portal.get("peer_timeout_seconds", 3.0),
        "audit_max_bytes": portal.get("audit_max_bytes", 5_000_000),
        "update_check_repo": portal.get("update_check_repo", ""),
        # 💡 services の正規化結果（検証時に埋める）
        "service_settings": [],
        "peers": raw.get("peers", []),
        "terminal": _validate_terminal(raw.get("terminal", {})),
        "files": _validate_files(raw.get("files", {})),
        "docker": _validate_docker(raw.get("docker", {})),
        "power": _validate_power(raw.get("power", {})),
        "warnings": [],
    }
    for section, known in (("terminal", _KNOWN_TERMINAL_KEYS),
                           ("files", _KNOWN_FILES_KEYS),
                           ("docker", _KNOWN_DOCKER_KEYS),
                           ("power", _KNOWN_POWER_KEYS)):
        table = raw.get(section, {})
        if isinstance(table, dict):
            for key in sorted(set(table) - known):
                cfg["warnings"].append(
                    f"未知の {section} キーです: {key}（タイプミス確認）")
    for key in sorted(set(raw) - {"portal", "peers", "terminal",
                                   "files", "docker", "power"}):
        cfg["warnings"].append(f"未知のトップレベルキーです: {key}（タイプミス確認）")
    for key in sorted(set(portal) - _KNOWN_PORTAL_KEYS):
        cfg["warnings"].append(f"未知の portal キーです: {key}（タイプミス確認）")
    if isinstance(cfg["port"], bool) or not isinstance(cfg["port"], int) \
            or not 1 <= cfg["port"] <= 65535:
        raise ConfigError("portal.port は 1〜65535 の整数にしてください")
    if not cfg["bind"] or any(c.isspace() for c in cfg["bind"]):
        raise ConfigError("portal.bind は空白を含まないアドレスにしてください")
    if cfg["password_hash"]:
        problem = password_hash_problem(cfg["password_hash"])
        if problem:
            raise ConfigError(problem)
        iterations = int(cfg["password_hash"].split("$")[1])
        if iterations < 100_000:
            cfg["warnings"].append(
                "password_hash の反復回数が少なめです。"
                "set-password で設定し直すことを推奨します")
    if cfg["api_token_env"] and not _ENV_RE.match(cfg["api_token_env"]):
        raise ConfigError("portal.api_token_env は環境変数名にしてください")
    if not _is_number(cfg["session_ttl_seconds"]) \
            or not 60 <= cfg["session_ttl_seconds"] <= 7 * 86400:
        raise ConfigError(
            "portal.session_ttl_seconds は 60〜604800 にしてください")
    # ⚙️ services は文字列形式／テーブル形式を正規化し、
    # 従来互換のため cfg["services"] はユニット名一覧のまま保つ
    service_entries = normalize_service_entries(cfg["services"])
    deduped: list[dict[str, Any]] = []
    seen_units: set[str] = set()
    for entry in service_entries:
        if entry["unit"] in seen_units:
            continue
        seen_units.add(entry["unit"])
        deduped.append(entry)
    if len(deduped) != len(service_entries):
        cfg["warnings"].append("portal.services に重複があります")
    cfg["service_settings"] = deduped
    cfg["services"] = [entry["unit"] for entry in deduped]
    if not isinstance(cfg["update_check_repo"], str):
        raise ConfigError(
            'portal.update_check_repo は "owner/repo" 形式の'
            "文字列にしてください（未設定は空文字列）")
    cfg["update_check_repo"] = cfg["update_check_repo"].strip()
    if cfg["update_check_repo"] and (
            not _REPO_RE.match(cfg["update_check_repo"])
            or cfg["update_check_repo"].split("/", 1)[1]
            in (".", "..")):
        raise ConfigError(
            'portal.update_check_repo は "owner/repo" 形式に'
            "してください（例: owner/repository）")
    if not _is_number(cfg["sample_interval_seconds"]) \
            or cfg["sample_interval_seconds"] < 5:
        raise ConfigError(
            "portal.sample_interval_seconds は 5 以上にしてください")
    if not _is_number(cfg["history_retention_days"]) \
            or not 0 < cfg["history_retention_days"] <= 3650:
        raise ConfigError(
            "portal.history_retention_days は 0 より大きく 3650 以下にしてください")
    if not _is_number(cfg["peer_timeout_seconds"]) \
            or not 0 < cfg["peer_timeout_seconds"] <= 60:
        raise ConfigError(
            "portal.peer_timeout_seconds は 0 より大きく 60 以下にしてください")
    if isinstance(cfg["audit_max_bytes"], bool) \
            or not isinstance(cfg["audit_max_bytes"], int) \
            or cfg["audit_max_bytes"] < 0:
        raise ConfigError("portal.audit_max_bytes は 0 以上の整数にしてください")
    if not isinstance(cfg["peers"], list):
        raise ConfigError("[[peers]] は配列テーブルにしてください")
    peer_names: set[str] = set()
    for i, peer in enumerate(cfg["peers"]):
        if not isinstance(peer, dict):
            raise ConfigError(f"peers[{i}] はテーブルである必要があります")
        for key in sorted(set(peer) - _KNOWN_PEER_KEYS):
            cfg["warnings"].append(
                f"未知の peers[{i}] キーです: {key}（タイプミス確認）")
        url = peer.get("url", "")
        if not isinstance(peer.get("name"), str) or not peer["name"]:
            raise ConfigError(f"peers[{i}].name が必要です")
        if peer["name"] in peer_names:
            raise ConfigError(f"peers の name が重複しています: {peer['name']}")
        peer_names.add(peer["name"])
        if not isinstance(url, str) or not (
                url.startswith("http://") or url.startswith("https://")):
            raise ConfigError(
                f"peers[{i}].url は http:// または https:// で始めてください")
        if "@" in url.split("://", 1)[1].split("/", 1)[0]:
            raise ConfigError(
                f"peers[{i}].url に認証情報を埋め込まないでください"
                "（token_env を使ってください）")
        token_env = peer.get("token_env", "")
        if token_env and (not isinstance(token_env, str)
                          or not _ENV_RE.match(token_env)):
            raise ConfigError(f"peers[{i}].token_env は環境変数名にしてください")
    if not is_loopback(cfg["bind"]) and not cfg["password_hash"]:
        raise ConfigError(
            "パスワード未設定のままループバック以外へバインドできません。"
            "set-password で password_hash を設定するか、"
            "bind を 127.0.0.1 にして SSH トンネル等で接続してください")
    if cfg["allow_actions"] and not cfg["password_hash"]:
        raise ConfigError(
            "allow_actions = true には password_hash の設定が必要です")
    if cfg["allow_actions"] and not cfg["services"]:
        raise ConfigError(
            "allow_actions = true には操作対象 portal.services が必要です")
    # 🔐 追加機能はパスワード必須（fail-closed）
    enabled_features = [name for name in
                        ("terminal", "files", "docker", "power")
                        if cfg[name].get("enabled")]
    if enabled_features and not cfg["password_hash"]:
        raise ConfigError(
            "追加機能（" + ", ".join(enabled_features) + "）の有効化には "
            "password_hash の設定が必要です（set-password で設定）")
    if cfg["terminal"]["enabled"]:
        shell = Path(cfg["terminal"]["shell"])
        if not shell.is_file() or not shell.stat().st_mode & 0o111:
            cfg["warnings"].append(
                f"terminal.shell が実行できません: {cfg['terminal']['shell']}")
        cwd = cfg["terminal"]["cwd"]
        if cwd and not Path(cwd).is_dir():
            cfg["warnings"].append(f"terminal.cwd がありません: {cwd}")
    if cfg["files"]["enabled"]:
        for root in cfg["files"]["roots"]:
            if not Path(root).is_dir():
                cfg["warnings"].append(
                    f"files.roots のディレクトリがありません: {root}")
    return cfg


# ⚙️ 既定設定テンプレート
EXAMPLE_CONFIG = '''# ⚙️ ServerPortal 設定例
# 🔐 このファイルをコピーして編集してください。パスワードは
# set-password コマンドで設定します（手で貼る場合は
# hash-password の出力だけを書きます）。

[portal]
# 📌 待ち受けアドレス（既定はループバックのみ）
bind = "127.0.0.1"
port = 8801
# 🔐 パスワードハッシュ（未設定時はループバック専用）
password_hash = ""
# 🔐 ピア参照用 API トークンを読む環境変数名
api_token_env = "SERVERPORTAL_API_TOKEN"
# 📌 セッション有効期間（秒）
session_ttl_seconds = 28800
# 📌 サービス操作（start/stop/restart）の許可。既定は無効
allow_actions = false
# 🎨 表示・操作対象の systemd サービス
# 💡 テーブル形式も可:
# services = [{ unit = "example.service", expected = "running", label = "例" }]
# expected は "running"（既定）か "stopped"（止まっているのが正常）
services = []
# 📁 ServerGuard の状態ディレクトリ（空なら連携表示なし）
guard_state_dir = ""
# 🗄️ 履歴 DB と監査ログの置き場所
history_db = "./serverportal-history.sqlite3"
audit_log = "./serverportal-audit.jsonl"
# 📝 履歴サンプリング間隔（秒）と保持日数
sample_interval_seconds = 60
history_retention_days = 30
# 🌐 HTTPS（リバースプロキシ）経由なら true 推奨
cookie_secure = false
# 📝 ピア取得タイムアウト（秒）と監査ログ上限バイト数
peer_timeout_seconds = 3.0
audit_max_bytes = 5000000
# 🌐 更新確認先 GitHub リポジトリ（"owner/repo"、空なら無効）
update_check_repo = ""

# 📌 追加機能（すべて既定無効の opt-in）
# 📝 有効化には password_hash が必須です。ターミナルはログインした人に
# Portal 実行ユーザーと同等のシェルを渡します。ファイルは roots に
# 列挙した範囲だけ、Docker 操作は start/stop/restart だけです。
# 詳細と危険性は README / SECURITY.md を読んでから有効化してください。
[terminal]
enabled = false
shell = "/bin/bash"
shell_args = ["-l"]
# 💡 cwd = "/root"
max_sessions = 3
idle_timeout_seconds = 900
max_lifetime_seconds = 14400
scrollback_bytes = 262144

[files]
enabled = false
roots = []
allow_write = false
max_upload_bytes = 50000000
max_edit_bytes = 1000000
trash = true

[docker]
enabled = false
allow_actions = false
command = "docker"
timeout_seconds = 15

# 🤖 電源コマンド（既定無効、シャットダウンはさらに分離）
# 🧪 再起動・シャットダウンの予約とキャンセル。確認モーダルで
# ホスト名の入力が必須です。サスペンド／ハイバネートはありません。
[power]
enabled = false
allow_shutdown = false
default_delay_minutes = 1
max_delay_minutes = 1440
command = "shutdown"
timeout_seconds = 15

# 📌 ピア Portal の書き方
# ⚙️ 具体例は docs/config.md と config/serverportal.example.toml を
# 参照してください。トークンは環境変数から読むことを推奨します。
'''
