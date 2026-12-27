# 📌 Bot 管理コンソールの情報収集
"""systemd ユニットと pm2 プロセスの状態・設定所在・ログを集める。

秘密情報は出さない: env ファイルはキー名のみ、pm2 は
ホワイトリスト項目のみ、ExecStart は実行ファイルのパスだけを返す。
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import time
from datetime import datetime
from pathlib import Path
from typing import Any

# 📌 定数
PM2_LOG_DIR = "/root/.pm2/logs"
MAX_LOG_LINES = 1000
MAX_LOG_BYTES = 512 * 1024
_ENV_KEY_RE = re.compile(r"^(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=")
_PM2_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")


# 📌 共通ヘルパー
def _run(argv: list[str], timeout: float = 10.0) -> tuple[int, str]:
    try:
        proc = subprocess.run(argv, capture_output=True, text=True,
                              timeout=timeout, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return 1, ""
    return proc.returncode, proc.stdout


def _int_or_none(value: str) -> int | None:
    try:
        number = int(value)
    except (TypeError, ValueError):
        return None
    # 💡 MemoryCurrent の「未設定」は 2^64-1 で返る
    if number < 0 or number >= 2**63:
        return None
    return number


def parse_timestamp(value: str) -> int | None:
    """systemctl の時刻文字列を epoch 秒へ（失敗時は None）。"""
    text = (value or "").strip()
    if not text or text in ("n/a", "[not set]"):
        return None
    parts = text.split()
    # 💡 末尾のタイムゾーン略称を落としてローカル時刻として読む
    if len(parts) >= 4:
        text = " ".join(parts[:3])
    for fmt in ("%a %Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M:%S"):
        try:
            return int(datetime.strptime(text, fmt).timestamp())
        except ValueError:
            continue
    return None


# 📌 カテゴリ分類
def categorize(unit: str, label: str = "") -> str:
    name = unit.lower()
    if name.startswith("nightcalm-sabalang@"):
        return "nightcalm"
    if name in ("mafu-bot.service", "himitsu-bot.service"):
        return "inner"
    if name in ("mabusaba-bot.service", "strelitzia-bot.service",
                "ryuseigun-bot.service", "shumi-bot.service"):
        return "public"
    if name == "sabanpu.service":
        return "sabanpu"
    if name in ("invite-tracker-bot.service", "logbot.service",
                "suzushiro.service", "lolbot.service"):
        return "standalone"
    if name.startswith("atlas"):
        return "atlas"
    if "whisper" in name or "voicevox" in name:
        return "voice"
    if name == "pm2-root.service":
        return "pm2"
    if name in ("serverportal.service", "tailscaled.service",
                "fail2ban.service"):
        return "infra"
    return "other"


CATEGORY_LABELS = {
    "nightcalm": "nightcalm",
    "inner": "身内鯖Bot",
    "public": "公開鯖Bot",
    "sabanpu": "鯖ばんぷ",
    "standalone": "その他Bot",
    "atlas": "ATLAS",
    "voice": "音声（VOICEVOX / whisper）",
    "pm2": "pm2配下",
    "infra": "インフラ",
    "other": "その他",
    "stopped": "意図的停止",
}


# 📌 systemd 詳細
_SHOW_PROPS = (
    "ActiveState,SubState,Description,MainPID,NRestarts,"
    "MemoryCurrent,CPUUsageNSec,ActiveEnterTimestamp,"
    "ExecMainStartTimestamp,WorkingDirectory,User,FragmentPath,"
    "DropInPaths,EnvironmentFiles,ExecStart,Restart,LoadState,"
    "UnitFileState,Result,ExecMainStatus,ControlGroup"
)


def _exec_path(exec_start: str) -> str:
    """ExecStart 文字列から実行ファイルのパスだけを取り出す。"""
    match = re.search(r"path=([^ ;}]+)", exec_start or "")
    if match:
        return match.group(1)
    first = (exec_start or "").strip().split()
    return first[0] if first else ""


def env_keys(path: str) -> list[str]:
    """env ファイルのキー名だけを返す（値は読まない・出さない）。"""
    keys: list[str] = []
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            for line in fh:
                match = _ENV_KEY_RE.match(line.strip())
                if match and match.group(1) not in keys:
                    keys.append(match.group(1))
                if len(keys) >= 200:
                    break
    except OSError:
        return []
    return keys


def unit_detail(unit: str) -> dict[str, Any]:
    code, out = _run(["systemctl", "show", "--no-pager",
                      f"--property={_SHOW_PROPS}", "--", unit])
    props: dict[str, str] = {}
    for line in out.splitlines():
        if "=" in line:
            key, value = line.split("=", 1)
            props[key] = value
    started = parse_timestamp(props.get("ExecMainStartTimestamp", "")) \
        or parse_timestamp(props.get("ActiveEnterTimestamp", ""))
    active = props.get("ActiveState", "unknown")
    env_files = []
    for token in (props.get("EnvironmentFiles") or "").split():
        # 💡 「/path (ignore_errors=no)」形式のパス部分だけ拾う
        if token.startswith("/"):
            env_files.append({"path": token, "keys": env_keys(token)})
    cpu_nsec = _int_or_none(props.get("CPUUsageNSec", ""))
    return {
        "unit": unit,
        "available": code == 0,
        "active_state": active,
        "sub_state": props.get("SubState", ""),
        "description": props.get("Description", ""),
        "main_pid": _int_or_none(props.get("MainPID", "")) or None,
        "restarts": _int_or_none(props.get("NRestarts", "")),
        "memory_bytes": _int_or_none(props.get("MemoryCurrent", "")),
        "cpu_seconds": (cpu_nsec / 1e9) if cpu_nsec is not None else None,
        "started_at": started,
        "uptime_seconds": (max(0, int(time.time()) - started)
                           if started and active == "active" else None),
        "working_directory": props.get("WorkingDirectory", ""),
        "user": props.get("User", "") or "root",
        "fragment_path": props.get("FragmentPath", ""),
        "drop_in_paths": [p for p in
                          (props.get("DropInPaths") or "").split()
                          if p.startswith("/")],
        "environment_files": env_files,
        "exec_path": _exec_path(props.get("ExecStart", "")),
        "restart_policy": props.get("Restart", ""),
        "load_state": props.get("LoadState", ""),
        "unit_file_state": props.get("UnitFileState", ""),
        "result": props.get("Result", ""),
        "exec_main_status": props.get("ExecMainStatus", ""),
    }


# 📌 pm2 プロセス
def parse_pm2_jlist(text: str) -> list[dict[str, Any]]:
    """pm2 jlist をホワイトリスト項目だけに絞る（env は絶対に含めない）。"""
    try:
        data = json.loads(text)
    except ValueError:
        return []
    if not isinstance(data, list):
        return []
    result = []
    for proc in data:
        if not isinstance(proc, dict):
            continue
        env = proc.get("pm2_env") or {}
        monit = proc.get("monit") or {}
        status = str(env.get("status", "unknown"))
        uptime_ms = env.get("pm_uptime")
        result.append({
            "name": str(proc.get("name", "")),
            "status": status,
            "pid": proc.get("pid") or None,
            "restarts": env.get("restart_time"),
            "unstable_restarts": env.get("unstable_restarts"),
            "memory_bytes": monit.get("memory"),
            "cpu_percent": monit.get("cpu"),
            "started_at": (int(uptime_ms / 1000)
                           if isinstance(uptime_ms, (int, float))
                           and status == "online" else None),
            "uptime_seconds": (max(0, int(time.time() - uptime_ms / 1000))
                               if isinstance(uptime_ms, (int, float))
                               and status == "online" else None),
            "cwd": str(env.get("pm_cwd", "")),
            "script": str(env.get("pm_exec_path", "")),
            "out_log": str(env.get("pm_out_log_path", "")),
            "error_log": str(env.get("pm_err_log_path", "")),
            "exec_mode": str(env.get("exec_mode", "")),
            "node_version": str(env.get("node_version", "")),
        })
    return result


def pm2_processes(command: str = "pm2") -> list[dict[str, Any]]:
    if not shutil.which(command) and not os.path.isabs(command):
        return []
    code, out = _run([command, "jlist"], timeout=15.0)
    if code != 0:
        return []
    return parse_pm2_jlist(out)


def pm2_action(name: str, action: str,
               command: str = "pm2") -> tuple[bool, str]:
    if action not in ("start", "stop", "restart"):
        return False, "操作は start/stop/restart のみです"
    if not _PM2_NAME_RE.match(name or ""):
        return False, "プロセス名が不正です"
    # 💡 実在するプロセス名だけを対象にする
    if name not in {p["name"] for p in pm2_processes(command)}:
        return False, "pm2 プロセスが見つかりません"
    code, out = _run([command, action, name], timeout=60.0)
    if code == 0:
        return True, f"pm2 {action} {name} を実行しました"
    tail = (out or "").strip().splitlines()
    return False, tail[-1][:200] if tail else "pm2 操作に失敗しました"


def pm2_log_tail(path: str, lines: int) -> list[str]:
    """pm2 ログ末尾を読む。ログ置き場の外は読まない。"""
    real = os.path.realpath(path or "")
    base = os.path.realpath(PM2_LOG_DIR)
    if not real.startswith(base + os.sep):
        return []
    try:
        size = os.path.getsize(real)
        with open(real, "rb") as fh:
            fh.seek(max(0, size - MAX_LOG_BYTES))
            data = fh.read(MAX_LOG_BYTES)
    except OSError:
        return []
    text = data.decode("utf-8", "replace")
    return text.splitlines()[-max(1, min(lines, MAX_LOG_LINES)):]


# 📌 ログ絞り込み
def filter_lines(lines: list[str], query: str) -> list[str]:
    needle = (query or "").strip().lower()
    if not needle:
        return lines
    return [line for line in lines if needle in line.lower()]


# 📌 ServerGuard 関連チェック
def related_guard_checks(checks: dict[str, Any], unit: str = "",
                         pm2_name: str = "",
                         container: str = "") -> list[dict[str, Any]]:
    """ユニット／pm2 名に対応する Guard チェックを拾う。"""
    wanted: set[str] = set()
    if unit:
        base = unit.removesuffix(".service").replace("@", "-")
        wanted.add(f"unit-{base}")
        if base.startswith("atlas"):
            wanted.add("atlas-http")
        if base == "nightcalm-whisper":
            wanted.add("unit-whisper")
        # 💡 Guard 側の短縮名（unit-nightcalm-<名前> 等）にも合わせる
        if base.startswith("nightcalm-sabalang-"):
            wanted.add("unit-nightcalm-"
                       + base.removeprefix("nightcalm-sabalang-"))
        if base == "voicevox-engine":
            wanted.add("listen-voicevox")
        if base == "llama-server":
            wanted.add("listen-llama")
        if base == "lolbot":
            wanted.add("listen-lolbot")
    if container:
        wanted.add(f"docker-{container}")
        wanted.add(f"container-{container}")
        wanted.add(f"unit-{container}")
    if pm2_name:
        wanted.add(f"proc-{pm2_name}")
        wanted.add(f"log-{pm2_name}-out")
        wanted.add(f"log-{pm2_name}-error")
        wanted.add(f"listen-{pm2_name}")
    result = []
    for name in sorted(wanted):
        check = checks.get(name)
        if isinstance(check, dict):
            result.append({"name": name,
                           "status": check.get("status", "unknown"),
                           "detail": str(check.get("detail", ""))[:300]})
    return result


# 📌 配置パス推定（設定ファイルの所在案内）
def config_locations(detail: dict[str, Any]) -> list[dict[str, Any]]:
    """ユニット・env・作業ディレクトリ等の所在一覧（値は含めない）。"""
    locations: list[dict[str, Any]] = []
    if detail.get("fragment_path"):
        locations.append({"kind": "unit",
                          "path": detail["fragment_path"]})
    for path in detail.get("drop_in_paths") or []:
        locations.append({"kind": "drop-in", "path": path})
    for env_file in detail.get("environment_files") or []:
        locations.append({"kind": "env", "path": env_file["path"],
                          "keys": env_file.get("keys", [])})
    workdir = detail.get("working_directory") or ""
    if workdir:
        locations.append({"kind": "working-directory", "path": workdir})
        # 💡 よくある設定ファイルは存在だけ知らせる（中身は読まない）
        for name in (".env", "config.toml", "config.json",
                     "package.json"):
            candidate = str(Path(workdir) / name)
            if os.path.isfile(candidate):
                entry: dict[str, Any] = {"kind": "config",
                                         "path": candidate}
                if name == ".env":
                    entry["keys"] = env_keys(candidate)
                locations.append(entry)
    return locations
