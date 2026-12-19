# ------------------
# 運用診断（doctor）
# ------------------
"""設定・権限・依存コマンド・到達性を読み取り専用で診断する。
設定変更やサービス操作は一切行わない。秘密値は表示しない。"""

from __future__ import annotations

import os
import shutil
import socket
import stat
import sys
from pathlib import Path
from typing import Any

from .config import is_loopback
from .docker import DockerClient
from .metrics import guard_summary
from .power import PowerManager


def _check(results: list[dict[str, str]], level: str,
           name: str, detail: str) -> None:
    results.append({"level": level, "name": name, "detail": detail})


def _writable_dir(path: Path) -> bool:
    probe = path
    while not probe.exists() and probe.parent != probe:
        probe = probe.parent
    return probe.is_dir() and os.access(probe, os.W_OK)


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
        if mode & 0o077:
            _check(results, "warn", "設定ファイル権限",
                   f"{config_path} が {mode:03o} です。"
                   "ハッシュを含むため 600 を推奨します")
        else:
            _check(results, "ok", "設定ファイル権限", f"{mode:03o}")
    bind, port = str(cfg["bind"]), int(cfg["port"])
    if is_loopback(bind):
        _check(results, "ok", "待ち受け", f"{bind}:{port}（ループバック）")
    else:
        _check(results, "warn", "待ち受け",
               f"{bind}:{port}（ループバック以外）。"
               "信頼できるネットワーク内に限定し、"
               "可能ならリバースプロキシで TLS を終端してください")
        if not cfg.get("cookie_secure"):
            _check(results, "warn", "Cookie",
                   "cookie_secure = false です。"
                   "HTTPS 経由で使う場合は true にしてください")
    # ------------------
    # ポートの使用状況（起動中なら使用中が正常）
    # ------------------
    probe = socket.socket()
    try:
        probe.settimeout(1)
        in_use = probe.connect_ex(
            ("127.0.0.1" if bind in ("0.0.0.0", "::") else bind,
             port)) == 0
    except OSError:
        in_use = False
    finally:
        probe.close()
    _check(results, "ok", "ポート",
           f"{port} は使用中です（Portal 起動中なら正常）" if in_use
           else f"{port} は空いています（Portal 未起動）")
    if cfg.get("password_hash"):
        _check(results, "ok", "パスワード", "設定済み")
    else:
        _check(results, "warn", "パスワード",
               "未設定です（ループバック専用モード）。"
               "set-password で設定できます")
    _check(results, "warn" if cfg.get("allow_actions") else "ok",
           "サービス操作",
           "有効です（設定済みサービスのみ）" if cfg.get("allow_actions")
           else "無効です")
    for label, key in (("履歴 DB", "history_db"),
                       ("監査ログ", "audit_log")):
        parent = Path(str(cfg[key])).parent
        ok = _writable_dir(parent)
        _check(results, "ok" if ok else "error", label,
               f"{cfg[key]}" + ("" if ok else "（親ディレクトリに書けません）"))
    for command in ("systemctl", "journalctl"):
        found = shutil.which(command)
        _check(results, "ok" if found else "warn", f"依存コマンド {command}",
               found or "見つかりません（サービス表示・ログが使えません）")
    env_name = str(cfg.get("api_token_env", ""))
    if env_name:
        present = bool(os.environ.get(env_name))
        _check(results, "ok" if present else "warn", "API トークン",
               f"環境変数 {env_name} は"
               + ("設定済み" if present else "未設定（ピア参照を受け付けません）"))
    for peer in cfg.get("peers", []):
        token_env = peer.get("token_env", "")
        if token_env and not os.environ.get(str(token_env)):
            _check(results, "warn", f"ピア {peer.get('name')}",
                   f"環境変数 {token_env} が未設定です")
    # ------------------
    # 追加機能（ターミナル/ファイル/Docker）
    # ------------------
    terminal_cfg = cfg.get("terminal", {})
    if terminal_cfg.get("enabled"):
        shell = str(terminal_cfg.get("shell", ""))
        ok = os.path.isfile(shell) and os.access(shell, os.X_OK)
        _check(results, "warn", "ターミナル",
               f"有効です（shell={shell}）。"
               "ログインした人に実行ユーザーと同等のシェルを渡します"
               + ("" if ok else "。shell が実行できません"))
    else:
        _check(results, "ok", "ターミナル", "無効です")
    files_cfg = cfg.get("files", {})
    if files_cfg.get("enabled"):
        missing = [r for r in files_cfg.get("roots", [])
                   if not Path(str(r)).is_dir()]
        _check(results, "error" if missing else "warn",
               "ファイルマネージャー",
               f"有効です（roots {len(files_cfg.get('roots', []))} 件、"
               f"書込{'可' if files_cfg.get('allow_write') else '不可'}）"
               + (f"。存在しない root: {', '.join(missing)}"
                  if missing else ""))
    else:
        _check(results, "ok", "ファイルマネージャー", "無効です")
    docker_cfg = cfg.get("docker", {})
    if docker_cfg.get("enabled"):
        info = DockerClient(dict(docker_cfg)).available()
        if info.get("available"):
            _check(results, "warn" if docker_cfg.get("allow_actions")
                   else "ok", "Docker",
                   f"利用可能です（Server {info.get('version') or '?'}、"
                   f"操作{'可' if docker_cfg.get('allow_actions') else '不可'}）")
        else:
            _check(results, "error", "Docker",
                   f"有効ですが利用できません: {info.get('error') or '不明'}"
                   "（コマンド導入・デーモン起動・権限を確認）")
    else:
        _check(results, "ok", "Docker", "無効です")
    # ------------------
    # 電源コマンド（再起動・シャットダウン）
    # ------------------
    power_cfg = cfg.get("power", {})
    if power_cfg.get("enabled"):
        manager = PowerManager(dict(power_cfg))
        present = manager.command_present()
        scheduled = manager.status()
        detail = ("有効です（再起動"
                  + ("＋シャットダウン" if power_cfg.get("allow_shutdown")
                     else "のみ、シャットダウンは無効")
                  + f"、既定遅延 {manager.default_delay_minutes} 分 / "
                  f"最大 {manager.max_delay_minutes} 分）")
        if not present:
            detail += f"。{manager.command} コマンドが見つかりません"
        if scheduled.get("scheduled"):
            detail += (f"。現在 {scheduled.get('action')} が "
                       f"{scheduled.get('at')} に予約されています")
        _check(results, "error" if not present else "warn",
               "電源コマンド", detail)
    else:
        _check(results, "ok", "電源コマンド", "無効です")
    guard_dir = str(cfg.get("guard_state_dir", ""))
    if guard_dir:
        guard = guard_summary(guard_dir)
        if guard and guard.get("available"):
            level = "warn" if guard.get("stale") else "ok"
            _check(results, level, "ServerGuard 連携",
                   f"最終更新 {guard.get('updated_at')}"
                   + ("（古い可能性があります。timer を確認）"
                      if guard.get("stale") else ""))
        else:
            _check(results, "warn", "ServerGuard 連携",
                   f"{guard_dir} に状態ファイルがありません")
    return results
