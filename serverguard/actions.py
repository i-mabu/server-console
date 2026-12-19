# ------------------
# 対処アクション
# ------------------
"""障害確定時の対処。すべて opt-in（enabled = true が必要）で、
dry-run では実行しない。外部コマンドは argv 配列で shell を使わない。"""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any


def describe_action(action: dict[str, Any]) -> str:
    atype = action["type"]
    if atype == "systemd_restart":
        return f"systemctl restart {action['unit']}"
    if atype == "pm2_restart":
        return f"pm2 restart {action['name']}"
    if atype == "truncate_file":
        return f"ファイル truncate: {action['path']}"
    argv = action.get("argv", [])
    return f"コマンド実行: {argv[0] if argv else ''}"


def execute_action(action: dict[str, Any]) -> tuple[bool, str]:
    atype = action["type"]
    timeout = float(action.get("timeout_seconds", 60))
    if atype == "truncate_file":
        path = Path(action["path"])
        try:
            with path.open("r+b") as fh:
                fh.truncate(0)
            return True, f"{path} を truncate しました"
        except OSError as exc:
            return False, f"truncate に失敗しました: {exc.__class__.__name__}"
    if atype == "systemd_restart":
        argv = ["systemctl", "restart", "--", str(action["unit"])]
    elif atype == "pm2_restart":
        argv = ["pm2", "restart", "--", str(action["name"])]
    elif atype == "command":
        argv = [str(a) for a in action["argv"]]
    else:
        return False, f"未知の対処種別です: {atype}"
    try:
        proc = subprocess.run(argv, capture_output=True, text=True,
                              timeout=timeout, check=False)
    except FileNotFoundError:
        return False, f"コマンドが見つかりません: {argv[0]}"
    except subprocess.TimeoutExpired:
        return False, f"対処がタイムアウトしました: {argv[0]}"
    except OSError as exc:
        return False, f"対処を実行できませんでした: {exc.__class__.__name__}"
    if proc.returncode == 0:
        return True, f"{describe_action(action)} が成功しました"
    return False, (f"{describe_action(action)} が失敗しました"
                   f"（終了コード {proc.returncode}）")
