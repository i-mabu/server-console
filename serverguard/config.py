# ⚙️ 設定の読み込みと検証
"""TOML 設定の読み込みと検証を行う。秘密値は設定ファイルに直書きせず
環境変数参照（url_env）を推奨する。検証エラーに秘密値を含めない。"""

from __future__ import annotations

import re
import tomllib
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

CHECK_TYPES = {
    "systemd", "process", "tcp_connect", "tcp_listen", "http",
    "disk", "inode", "memory", "swap", "load", "cpu",
    "file_size", "file_age", "command", "apt_updates", "public_ports",
}
ACTION_TYPES = {"systemd_restart", "pm2_restart", "truncate_file", "command"}
NOTIFY_TYPES = {"generic", "discord", "slack"}


_UNIT_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.@:\\-]*$")
_ENV_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_KNOWN_GUARD_KEYS = {"state_dir", "failure_threshold",
                     "cooldown_seconds", "events_max_bytes",
                     "events_keep"}
_KNOWN_CHECK_KEYS = {
    "name", "type", "unit", "pattern", "host", "port", "url",
    "expect_status", "keyword", "cert_warn_days", "path",
    "threshold_percent", "threshold_per_cpu", "sample_seconds",
    "max_bytes", "max_age_seconds", "max_age_hours", "status_prefix",
    "path_glob", "max_file_bytes", "threshold_count",
    "fail_on_reboot_required", "cache_seconds", "allowed_ports",
    "argv", "expect_exit_code",
    "timeout_seconds", "failure_threshold", "cooldown_seconds",
    "action",
}
_KNOWN_ACTION_KEYS = {"type", "unit", "name", "path", "argv",
                      "enabled", "max_actions", "timeout_seconds"}
_KNOWN_NOTIFY_KEYS = {"type", "url", "url_env", "events",
                      "timeout_seconds"}
_KNOWN_MAINTENANCE_KEYS = {"start", "end", "checks", "reason"}


class ConfigError(Exception):
    """設定エラー。"""


# 📌 基本ヘルパー
def _require(cond: bool, message: str) -> None:
    if not cond:
        raise ConfigError(message)


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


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


def validate_config(raw: dict[str, Any]) -> dict[str, Any]:
    _require(isinstance(raw, dict), "設定の最上位はテーブルである必要があります")
    guard = raw.get("guard", {})
    _require(isinstance(guard, dict), "[guard] はテーブルである必要があります")
    cfg: dict[str, Any] = {
        "state_dir": str(guard.get("state_dir", "./serverguard-state")),
        "failure_threshold": guard.get("failure_threshold", 3),
        "cooldown_seconds": guard.get("cooldown_seconds", 300),
        "events_max_bytes": guard.get("events_max_bytes", 5_000_000),
        "events_keep": guard.get("events_keep", 3),
        "checks": raw.get("checks", []),
        "notifications": raw.get("notifications", []),
        "maintenance": raw.get("maintenance", []),
        "warnings": [],
    }
    for key in sorted(set(raw) - {"guard", "checks", "notifications", "maintenance"}):
        cfg["warnings"].append(
            f"未知のトップレベルキーです: {key}（タイプミス確認）")
    for key in sorted(set(guard) - _KNOWN_GUARD_KEYS):
        cfg["warnings"].append(
            f"未知の guard キーです: {key}（タイプミス確認）")
    # 🔐 文字列 "false" や真偽値を黙って文字列化・真値化しない
    _require(isinstance(guard.get("state_dir", "./serverguard-state"), str)
             and guard.get("state_dir", "./serverguard-state"),
             "guard.state_dir は空でない文字列にしてください")
    _require(isinstance(cfg["events_max_bytes"], int)
             and not isinstance(cfg["events_max_bytes"], bool)
             and cfg["events_max_bytes"] >= 0,
             "guard.events_max_bytes は 0 以上の整数にしてください")
    _require(isinstance(cfg["events_keep"], int)
             and not isinstance(cfg["events_keep"], bool)
             and 0 <= cfg["events_keep"] <= 30,
             "guard.events_keep は 0〜30 の整数にしてください")
    _require(isinstance(cfg["failure_threshold"], int)
             and not isinstance(cfg["failure_threshold"], bool)
             and cfg["failure_threshold"] >= 1,
             "guard.failure_threshold は 1 以上の整数にしてください")
    _require(_is_number(cfg["cooldown_seconds"])
             and cfg["cooldown_seconds"] >= 0,
             "guard.cooldown_seconds は 0 以上の数値にしてください")
    _require(isinstance(cfg["checks"], list) and len(cfg["checks"]) > 0,
             "[[checks]] を 1 件以上定義してください")
    _require(isinstance(cfg["notifications"], list),
             "[[notifications]] は配列テーブルにしてください")
    _require(isinstance(cfg["maintenance"], list),
             "[[maintenance]] は配列テーブルにしてください")

    names: set[str] = set()
    for i, check in enumerate(cfg["checks"]):
        _validate_check(i, check, cfg["warnings"])
        _require(check["name"] not in names,
                 f"checks の name が重複しています: {check['name']}")
        names.add(check["name"])
    for i, note in enumerate(cfg["notifications"]):
        _validate_notification(i, note, cfg["warnings"])
    cfg["maintenance"] = [
        _validate_maintenance(i, window, names, cfg["warnings"])
        for i, window in enumerate(cfg["maintenance"])]
    return cfg


# 🛠️ 計画メンテナンス時間帯の検証と正規化
def _parse_maintenance_time(value: Any, where: str) -> datetime:
    if isinstance(value, datetime):
        parsed = value
    elif isinstance(value, str) and value:
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            raise ConfigError(
                f"{where} は ISO 8601 日時"
                "（例 2026-12-26T02:00:00+09:00）にしてください") from None
    else:
        raise ConfigError(
            f"{where} は ISO 8601 日時"
            "（例 2026-12-26T02:00:00+09:00）にしてください")
    # 💡 タイムゾーンなしはサーバーのローカル時刻として扱う
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=datetime.now().astimezone().tzinfo)
    return parsed.astimezone(timezone.utc)


def _validate_maintenance(index: int, window: Any, check_names: set[str],
                          warnings: list[str]) -> dict[str, Any]:
    where = f"maintenance[{index}]"
    _require(isinstance(window, dict),
             f"{where} はテーブルである必要があります")
    for key in sorted(set(window) - _KNOWN_MAINTENANCE_KEYS):
        warnings.append(
            f"未知の {where} キーです: {key}（タイプミス確認）")
    start = _parse_maintenance_time(window.get("start"), f"{where}.start")
    end = _parse_maintenance_time(window.get("end"), f"{where}.end")
    _require(end > start, f"{where}.end は start より後にしてください")
    checks = window.get("checks", [])
    _require(isinstance(checks, list)
             and all(isinstance(c, str) and c for c in checks),
             f"{where}.checks はチェック名の配列にしてください")
    unknown = [c for c in checks if c not in check_names]
    _require(not unknown,
             f"{where}.checks に未知のチェックがあります: {unknown}")
    reason = window.get("reason", "")
    _require(isinstance(reason, str) and len(reason) <= 200,
             f"{where}.reason は 200 文字以内の文字列にしてください")
    return {
        "start": start.isoformat(),
        "end": end.isoformat(),
        "start_epoch": start.timestamp(),
        "end_epoch": end.timestamp(),
        "checks": list(checks),
        "reason": reason,
    }


def _validate_check(index: int, check: Any,
                    warnings: list[str]) -> None:
    where = f"checks[{index}]"
    _require(isinstance(check, dict), f"{where} はテーブルである必要があります")
    _require(isinstance(check.get("name"), str) and check["name"],
             f"{where}.name（文字列）が必要です")
    _require(check.get("type") in CHECK_TYPES,
             f"{where}.type は {sorted(CHECK_TYPES)} のいずれかにしてください")
    for key in sorted(set(check) - _KNOWN_CHECK_KEYS):
        warnings.append(
            f"未知の {where} キーです: {key}（タイプミス確認）")
    ctype = check["type"]
    if ctype == "systemd":
        _require(isinstance(check.get("unit"), str)
                 and _UNIT_RE.match(check["unit"]),
                 f"{where}.unit は systemd ユニット名にしてください")
    elif ctype == "process":
        _require(isinstance(check.get("pattern"), str) and check["pattern"],
                 f"{where}.pattern が必要です")
    elif ctype in ("tcp_connect", "tcp_listen"):
        _require(isinstance(check.get("port"), int)
                 and not isinstance(check.get("port"), bool)
                 and 1 <= check["port"] <= 65535,
                 f"{where}.port は 1〜65535 の整数にしてください")
        if ctype == "tcp_connect":
            _require(isinstance(check.get("host", "127.0.0.1"), str),
                     f"{where}.host は文字列にしてください")
    elif ctype == "http":
        url = check.get("url", "")
        _require(isinstance(url, str)
                 and (url.startswith("http://") or url.startswith("https://")),
                 f"{where}.url は http:// または https:// で始めてください")
        expect = check.get("expect_status", 200)
        _require(isinstance(expect, int)
                 and not isinstance(expect, bool)
                 and 100 <= expect <= 599,
                 f"{where}.expect_status は 100〜599 の整数にしてください")
    elif ctype in ("disk", "inode", "memory", "swap", "cpu"):
        _require(_is_number(check.get("threshold_percent", 90))
                 and 0 < check.get("threshold_percent", 90) <= 100,
                 f"{where}.threshold_percent は 0 より大きく 100 以下にしてください")
    elif ctype == "load":
        _require(_is_number(check.get("threshold_per_cpu", 2.0))
                 and check.get("threshold_per_cpu", 2.0) > 0,
                 f"{where}.threshold_per_cpu は正の数値にしてください")
    elif ctype == "file_size":
        has_path = isinstance(check.get("path"), str) and bool(check["path"])
        has_glob = isinstance(check.get("path_glob"), str) \
            and bool(check["path_glob"])
        _require(has_path != has_glob,
                 f"{where} には path か path_glob のどちらか一方を指定してください")
        _require(_is_number(check.get("max_bytes"))
                 and check["max_bytes"] >= 0,
                 f"{where}.max_bytes（0 以上）が必要です"
                 "（path_glob 時は合計上限）")
        if "max_file_bytes" in check:
            _require(has_glob and _is_number(check["max_file_bytes"])
                     and check["max_file_bytes"] >= 0,
                     f"{where}.max_file_bytes は path_glob 時のみ"
                     "使える 0 以上の数値にしてください")
    elif ctype == "file_age":
        _require(isinstance(check.get("path"), str) and check["path"],
                 f"{where}.path が必要です")
        _require("max_age_hours" in check or "max_age_seconds" in check,
                 f"{where}.max_age_hours（または max_age_seconds）が必要です")
        for key in ("max_age_hours", "max_age_seconds"):
            if key in check:
                _require(_is_number(check[key]) and check[key] >= 0,
                         f"{where}.{key} は 0 以上の数値にしてください")
        if "status_prefix" in check:
            _require(isinstance(check["status_prefix"], str)
                     and 0 < len(check["status_prefix"]) <= 100,
                     f"{where}.status_prefix は 1〜100 文字の文字列にしてください")
    elif ctype == "apt_updates":
        threshold = check.get("threshold_count", 0)
        _require(isinstance(threshold, int)
                 and not isinstance(threshold, bool) and threshold >= 0,
                 f"{where}.threshold_count は 0 以上の整数にしてください")
        # 🔐 文字列 "false" 等の非 bool を真値として扱わない
        if "fail_on_reboot_required" in check:
            _require(isinstance(check["fail_on_reboot_required"], bool),
                     f"{where}.fail_on_reboot_required は"
                     "true/false にしてください")
        if "cache_seconds" in check:
            _require(_is_number(check["cache_seconds"])
                     and 0 <= check["cache_seconds"] <= 86400,
                     f"{where}.cache_seconds は 0〜86400 の数値にしてください")
    elif ctype == "public_ports":
        allowed = check.get("allowed_ports")
        _require(isinstance(allowed, list)
                 and all(isinstance(p, int) and not isinstance(p, bool)
                         and 1 <= p <= 65535 for p in allowed),
                 f"{where}.allowed_ports は 1〜65535 の整数配列にしてください")
    elif ctype == "command":
        argv = check.get("argv")
        _require(isinstance(argv, list) and len(argv) > 0
                 and all(isinstance(a, str) for a in argv),
                 f"{where}.argv は文字列の配列にしてください（shell は使いません）")
    if "path" in check:
        _require(isinstance(check["path"], str) and check["path"],
                 f"{where}.path は空でない文字列にしてください")
    if "timeout_seconds" in check:
        _require(_is_number(check["timeout_seconds"])
                 and check["timeout_seconds"] > 0,
                 f"{where}.timeout_seconds は正の数値にしてください")
    if "failure_threshold" in check:
        _require(isinstance(check["failure_threshold"], int)
                 and not isinstance(check["failure_threshold"], bool)
                 and check["failure_threshold"] >= 1,
                 f"{where}.failure_threshold は 1 以上の整数にしてください")
    if "cooldown_seconds" in check:
        _require(_is_number(check["cooldown_seconds"])
                 and check["cooldown_seconds"] >= 0,
                 f"{where}.cooldown_seconds は 0 以上の数値にしてください")
    if "sample_seconds" in check:
        _require(_is_number(check["sample_seconds"])
                 and 0 < check["sample_seconds"] <= 30,
                 f"{where}.sample_seconds は 0 より大きく 30 以下にしてください")
    if "cert_warn_days" in check:
        _require(_is_number(check["cert_warn_days"])
                 and check["cert_warn_days"] >= 0,
                 f"{where}.cert_warn_days は 0 以上の数値にしてください")
    if "keyword" in check:
        _require(isinstance(check["keyword"], str),
                 f"{where}.keyword は文字列にしてください")
    if "expect_exit_code" in check:
        _require(isinstance(check["expect_exit_code"], int)
                 and not isinstance(check["expect_exit_code"], bool),
                 f"{where}.expect_exit_code は整数にしてください")
    action = check.get("action")
    if action is not None:
        _validate_action(where, action, warnings)


def _validate_action(where: str, action: Any,
                     warnings: list[str]) -> None:
    _require(isinstance(action, dict),
             f"{where}.action はテーブルである必要があります")
    _require(action.get("type") in ACTION_TYPES,
             f"{where}.action.type は {sorted(ACTION_TYPES)} のいずれかにしてください")
    for key in sorted(set(action) - _KNOWN_ACTION_KEYS):
        warnings.append(
            f"未知の {where}.action キーです: {key}（タイプミス確認）")
    atype = action["type"]
    if atype == "systemd_restart":
        _require(isinstance(action.get("unit"), str)
                 and _UNIT_RE.match(action["unit"]),
                 f"{where}.action.unit は systemd ユニット名にしてください")
    elif atype == "pm2_restart":
        _require(isinstance(action.get("name"), str)
                 and action["name"]
                 and not action["name"].startswith("-"),
                 f"{where}.action.name が必要です（先頭 - は不可）")
    elif atype == "truncate_file":
        _require(isinstance(action.get("path"), str) and action["path"],
                 f"{where}.action.path が必要です")
    elif atype == "command":
        argv = action.get("argv")
        _require(isinstance(argv, list) and len(argv) > 0
                 and all(isinstance(a, str) for a in argv),
                 f"{where}.action.argv は文字列の配列にしてください")
    if "enabled" in action:
        _require(isinstance(action["enabled"], bool),
                 f"{where}.action.enabled は true/false にしてください")
    if "timeout_seconds" in action:
        _require(_is_number(action["timeout_seconds"])
                 and action["timeout_seconds"] > 0,
                 f"{where}.action.timeout_seconds は正の数値にしてください")
    max_actions = action.get("max_actions", 3)
    _require(isinstance(max_actions, int)
             and not isinstance(max_actions, bool) and max_actions >= 0,
             f"{where}.action.max_actions は 0 以上の整数にしてください")


def _validate_notification(index: int, note: Any,
                           warnings: list[str]) -> None:
    where = f"notifications[{index}]"
    _require(isinstance(note, dict), f"{where} はテーブルである必要があります")
    _require(note.get("type") in NOTIFY_TYPES,
             f"{where}.type は {sorted(NOTIFY_TYPES)} のいずれかにしてください")
    for key in sorted(set(note) - _KNOWN_NOTIFY_KEYS):
        warnings.append(
            f"未知の {where} キーです: {key}（タイプミス確認）")
    has_url = isinstance(note.get("url"), str) and bool(note["url"])
    has_env = isinstance(note.get("url_env"), str) and bool(note["url_env"])
    _require(has_url or has_env,
             f"{where} には url または url_env のどちらかが必要です")
    if has_url:
        _require(note["url"].startswith("https://")
                 or note["url"].startswith("http://127.0.0.1")
                 or note["url"].startswith("http://localhost"),
                 f"{where}.url は https://（ローカル検証時のみ http://127.0.0.1 可）"
                 "にしてください")
    if has_env:
        _require(_ENV_RE.match(note["url_env"]),
                 f"{where}.url_env は環境変数名にしてください")
    if has_url and has_env:
        warnings.append(f"{where} は url と url_env の両方があります"
                        "（url_env が優先されます）")
    events = note.get("events", ["failure", "recovery", "action"])
    _require(isinstance(events, list)
             and all(e in ("failure", "recovery", "action", "test")
                     for e in events),
             f"{where}.events は failure/recovery/action/test の配列にしてください")
    if "timeout_seconds" in note:
        _require(_is_number(note["timeout_seconds"])
                 and note["timeout_seconds"] > 0,
                 f"{where}.timeout_seconds は正の数値にしてください")


# ⚙️ 既定設定テンプレート
EXAMPLE_CONFIG = '''# ⚙️ ServerGuard 設定例
# 🔐 このファイルをコピーして編集してください。秘密値は url_env で
# 環境変数から読むことを推奨します（ファイルに直書きしない）。

[guard]
# 📁 状態ファイルの置き場所（state.json / events.jsonl）
state_dir = "./serverguard-state"
# ⚠️ 何回連続で失敗したら障害とみなすか
failure_threshold = 3
# 📨 対処・通知の最短間隔（秒）
cooldown_seconds = 300
# 📝 イベント履歴のローテーション上限（0 で無効）
events_max_bytes = 5000000
events_keep = 3

# 📌 ディスク使用率チェック
[[checks]]
name = "disk-root"
type = "disk"
path = "/"
threshold_percent = 90

# ⚡ メモリ使用率チェック
[[checks]]
name = "memory"
type = "memory"
threshold_percent = 95

# 📨 追加チェック・対処・通知の書き方
# 🌐 HTTP チェック、systemd チェック＋対処、Webhook 通知などの
# 具体例は docs/config.md と config/serverguard.example.toml を
# 参照してください。対処は enabled = true を明示したときだけ動きます。
'''
