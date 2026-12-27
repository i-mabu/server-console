# 📌 運用診断（doctor）
"""設定・権限・依存コマンド・状態の鮮度を読み取り専用で診断する。
チェック実行・対処・通知は一切行わない。秘密値は表示しない。"""

from __future__ import annotations

import glob as glob_mod
import os
import shutil
import stat
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any

from . import checks as checks_mod
from . import state as state_mod


def _check(results: list[dict[str, str]], level: str,
           name: str, detail: str) -> None:
    results.append({"level": level, "name": name, "detail": detail})


def run_doctor(cfg: dict[str, Any],
               config_path: str) -> list[dict[str, str]]:
    results: list[dict[str, str]] = []
    version = sys.version_info
    _check(results, "ok" if version >= (3, 11) else "error",
           "Python", f"{version.major}.{version.minor}.{version.micro}"
           + ("" if version >= (3, 11) else "（3.11 以上が必要です）"))
    for warning in cfg.get("warnings", []):
        _check(results, "warn", "設定", str(warning))
    config_file = Path(config_path)
    if config_file.is_file():
        mode = stat.S_IMODE(config_file.stat().st_mode)
        has_inline_url = any(
            note.get("url") for note in cfg.get("notifications", []))
        if mode & 0o077:
            _check(results, "warn", "設定ファイル権限",
                   f"{config_path} が {mode:03o} です。"
                   + ("通知 URL を含むため 600 を推奨します"
                      if has_inline_url else "600 を推奨します"))
        else:
            _check(results, "ok", "設定ファイル権限", f"{mode:03o}")
    state_dir = Path(str(cfg["state_dir"]))
    probe = state_dir
    while not probe.exists() and probe.parent != probe:
        probe = probe.parent
    writable = probe.is_dir() and os.access(probe, os.W_OK)
    _check(results, "ok" if writable else "error", "状態ディレクトリ",
           str(state_dir) + ("" if writable else "（書けません）"))
    state = state_mod.load_state(state_dir)
    updated_at = state.get("updated_at")
    if updated_at:
        stale = False
        try:
            age = time.time() - datetime.fromisoformat(
                str(updated_at)).timestamp()
            stale = age > 300
        except ValueError:
            stale = True
        _check(results, "warn" if stale else "ok", "最終実行",
               f"{updated_at}"
               + ("（5 分以上前です。timer / cron を確認）"
                  if stale else ""))
    else:
        _check(results, "warn", "最終実行",
               "まだ実行されていません（run --dry-run で確認）")
    events_file = state_mod.events_path(state_dir)
    if events_file.is_file():
        size = events_file.stat().st_size
        max_bytes = int(cfg.get("events_max_bytes", 0))
        _check(results, "ok", "イベント履歴",
               f"{size} バイト"
               + (f"（上限 {max_bytes} でローテーション）"
                  if max_bytes else "（ローテーション無効）"))
    # 🤖 チェック種別ごとの依存コマンド
    types = {c["type"] for c in cfg["checks"]}
    if "systemd" in types:
        found = shutil.which("systemctl")
        _check(results, "ok" if found else "error",
               "依存コマンド systemctl",
               found or "見つかりません（systemd チェックが失敗します）")
    if "apt_updates" in types:
        if checks_mod._UPDATES_AVAILABLE_PATH.is_file():
            _check(results, "ok", "apt 更新件数の取得元",
                   f"{checks_mod._UPDATES_AVAILABLE_PATH} があります")
        elif shutil.which("apt"):
            _check(results, "ok", "apt 更新件数の取得元",
                   "updates-available が無いため apt list --upgradable"
                   "（キャッシュ付き）で数えます")
        else:
            _check(results, "error", "apt 更新件数の取得元",
                   "updates-available も apt コマンドもありません"
                   "（apt_updates チェックが失敗します）")
    if "public_ports" in types:
        readable = (checks_mod._PROC_NET_DIR / "tcp").is_file()
        _check(results, "ok" if readable else "error",
               "公開ポート列挙",
               f"{checks_mod._PROC_NET_DIR} を読み取れます" if readable
               else f"{checks_mod._PROC_NET_DIR}/tcp が読めません")
    # 📁 ファイル系チェックの対象存在（http / apt_updates 等は対象外）
    for check in cfg["checks"]:
        if check["type"] in ("file_age", "file_size") \
                and isinstance(check.get("path"), str):
            exists = Path(check["path"]).exists()
            _check(results, "ok" if exists else "warn",
                   f"対象ファイル {check['name']}",
                   check["path"] + ("" if exists else "（存在しません）"))
        elif check["type"] == "file_size" \
                and isinstance(check.get("path_glob"), str):
            matched = glob_mod.glob(check["path_glob"], recursive=True)
            _check(results, "ok" if matched else "warn",
                   f"対象ファイル {check['name']}",
                   f"{check['path_glob']} 一致 {len(matched)} 件")
    for check in cfg["checks"]:
        action = check.get("action") or {}
        if action.get("enabled") is True:
            _check(results, "warn", f"対処 {check['name']}",
                   f"{action.get('type')} が有効です"
                   f"（最大 {action.get('max_actions', 3)} 回）")
            if action.get("type") == "pm2_restart" and not shutil.which("pm2"):
                _check(results, "error", "依存コマンド pm2",
                       "見つかりません（対処が失敗します）")
    if not cfg.get("notifications"):
        _check(results, "ok", "通知", "未設定です（観測のみ）")
    for i, note in enumerate(cfg.get("notifications", [])):
        env_name = note.get("url_env")
        if env_name:
            present = bool(os.environ.get(str(env_name)))
            _check(results, "ok" if present else "warn",
                   f"通知[{i}] {note.get('type')}",
                   f"環境変数 {env_name} は"
                   + ("設定済み" if present else "未設定（通知されません）"))
        else:
            _check(results, "warn", f"通知[{i}] {note.get('type')}",
                   "URL が設定ファイルに直書きされています"
                   "（url_env 推奨）")
    return results
