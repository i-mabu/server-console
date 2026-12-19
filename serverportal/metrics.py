# ------------------
# システム情報の収集
# ------------------
"""CPU・メモリ・disk・ネットワーク・プロセス・待ち受けポート・
systemd サービス状態を標準ライブラリと /proc から収集する。
取得できない項目は None / 空で返し、画面全体を落とさない。"""

from __future__ import annotations

import json
import os
import re
import shutil
import socket
import subprocess
import time
from pathlib import Path
from typing import Any


# ------------------
# 基本ヘルパー
# ------------------
def _read_text(path: str) -> str:
    try:
        return Path(path).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def _meminfo() -> dict[str, int]:
    info: dict[str, int] = {}
    for line in _read_text("/proc/meminfo").splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[0].endswith(":"):
            try:
                info[parts[0][:-1]] = int(parts[1]) * 1024
            except ValueError:
                continue
    return info


def _cpu_times() -> tuple[int, int] | None:
    lines = _read_text("/proc/stat").splitlines()
    if not lines:
        return None
    try:
        values = [int(v) for v in lines[0].split()[1:]]
    except ValueError:
        return None
    idle = values[3] + (values[4] if len(values) > 4 else 0)
    return sum(values), idle


class CpuSampler:
    """前回計測との差分で CPU 使用率を出す。"""

    def __init__(self) -> None:
        self._previous = _cpu_times()

    def percent(self) -> float | None:
        current = _cpu_times()
        previous, self._previous = self._previous, current
        if current is None or previous is None:
            return None
        total_delta = current[0] - previous[0]
        if total_delta <= 0:
            return None
        idle_delta = current[1] - previous[1]
        return round((1 - idle_delta / total_delta) * 100, 1)


# ------------------
# メトリクス本体
# ------------------
def collect_metrics(cpu: CpuSampler) -> dict[str, Any]:
    info = _meminfo()
    mem_total = info.get("MemTotal", 0)
    mem_available = info.get("MemAvailable", info.get("MemFree", 0))
    swap_total = info.get("SwapTotal", 0)
    swap_free = info.get("SwapFree", 0)
    try:
        load = list(os.getloadavg())
    except OSError:
        load = [None, None, None]
    uptime = None
    uptime_text = _read_text("/proc/uptime").split()
    if uptime_text:
        try:
            uptime = float(uptime_text[0])
        except ValueError:
            uptime = None
    disk = None
    inode = None
    try:
        usage = shutil.disk_usage("/")
        disk = {
            "path": "/",
            "total": usage.total,
            "used": usage.used,
            "free": usage.free,
            "percent": round(usage.used / usage.total * 100, 1)
            if usage.total else None,
        }
        st = os.statvfs("/")
        inode = {
            "total": st.f_files,
            "free": st.f_ffree,
            "percent": round((st.f_files - st.f_ffree) / st.f_files * 100, 1)
            if st.f_files else None,
        }
    except OSError:
        pass
    return {
        "hostname": socket.gethostname(),
        "cpu_percent": cpu.percent(),
        "cpu_count": os.cpu_count(),
        "load": load,
        "uptime_seconds": uptime,
        "memory": {
            "total": mem_total,
            "available": mem_available,
            "used": mem_total - mem_available if mem_total else None,
            "percent": round((mem_total - mem_available) / mem_total * 100, 1)
            if mem_total else None,
        },
        "swap": {
            "total": swap_total,
            "used": swap_total - swap_free if swap_total else 0,
            "percent": round((swap_total - swap_free) / swap_total * 100, 1)
            if swap_total else None,
        },
        "disk": disk,
        "inode": inode,
        "network": _network(),
        "time": int(time.time()),
    }


# ------------------
# 仮想インターフェース判定
# ------------------
_VIRTUAL_PREFIXES = ("veth", "br-", "docker", "virbr", "vnet", "tap",
                     "kube", "cni", "flannel", "cali")


def is_virtual_interface(name: str) -> bool:
    return name.startswith(_VIRTUAL_PREFIXES)


def parse_network_dev(text: str) -> list[dict[str, Any]]:
    interfaces: list[dict[str, Any]] = []
    for line in text.splitlines()[2:]:
        if ":" not in line:
            continue
        name, rest = line.split(":", 1)
        parts = rest.split()
        if len(parts) < 16:
            continue
        try:
            interfaces.append({
                "name": name.strip(),
                "rx_bytes": int(parts[0]),
                "tx_bytes": int(parts[8]),
                "virtual": is_virtual_interface(name.strip()),
            })
        except ValueError:
            continue
    # ------------------
    # 主要IFを先に、次に通信量の多い順
    # ------------------
    interfaces.sort(key=lambda n: (n["virtual"],
                                   -(n["rx_bytes"] + n["tx_bytes"])))
    return interfaces


def _network() -> list[dict[str, Any]]:
    return parse_network_dev(_read_text("/proc/net/dev"))


# ------------------
# コマンドラインの秘密値マスク
# ------------------
_SECRET_ARG_RE = re.compile(
    r"(?i)(--?(?:password|passwd|token|secret|api[-_]?key|auth)"
    r"(?:=|\s+))\S+")


def redact_command(command: str) -> str:
    masked = _SECRET_ARG_RE.sub(r"\1***", command)
    masked = re.sub(r"(://[^:/@\s]+:)[^@\s]+@", r"\1***@", masked)
    return masked


# ------------------
# プロセス上位
# ------------------
def parse_proc_stat(text: str) -> tuple[int, int]:
    """stat から (RSSページ数, CPUティック) を返す。

    comm は括弧で囲まれ空白や括弧を含みうるため、最後の閉じ括弧
    より後ろを分割する。単純な split ではフィールドがずれ、
    vsize（バイト）を RSS と誤読して巨大な値になる。
    閉じ括弧の後ろは field 3（state）から始まるので、
    utime=field14 は [11]、stime=field15 は [12]、
    rss=field24 は [21] になる。
    """
    close = text.rfind(")")
    if close < 0:
        raise ValueError("stat の形式が不正です")
    fields = text[close + 1:].split()
    if len(fields) <= 21:
        raise ValueError("stat のフィールドが不足しています")
    rss_pages = max(0, int(fields[21]))
    cpu_ticks = int(fields[11]) + int(fields[12])
    return rss_pages, cpu_ticks


def process_display_name(comm: str, cmdline: str) -> str:
    """表示用の短いプロセス名を返す。

    comm はタイトル書き換えで「node /opt/bots/」のように
    切れることがあるため、空白やパスを含む場合は先頭の
    実行ファイル名だけを使う。
    """
    name = comm.strip()
    if name and " " not in name and "/" not in name:
        return name
    argv0 = cmdline.split(" ", 1)[0].strip() if cmdline else ""
    if argv0 and "/" in argv0:
        return argv0.rsplit("/", 1)[-1] or name
    if name:
        return name.split(" ", 1)[0].rsplit("/", 1)[-1]
    return argv0 or "—"


def top_processes(limit: int = 15,
                  proc_root: str = "/proc") -> list[dict[str, Any]]:
    processes: list[dict[str, Any]] = []
    page_size = os.sysconf("SC_PAGE_SIZE") \
        if hasattr(os, "sysconf") else 4096
    for entry in Path(proc_root).iterdir():
        if not entry.name.isdigit():
            continue
        try:
            rss_pages, cpu_ticks = parse_proc_stat(
                (entry / "stat").read_text())
            comm = (entry / "comm").read_text().strip()
            cmdline = (entry / "cmdline").read_bytes() \
                .replace(b"\x00", b" ").decode("utf-8", "replace").strip()
        except (OSError, ValueError, IndexError):
            continue
        processes.append({
            "pid": int(entry.name),
            "name": process_display_name(comm, cmdline),
            "command": redact_command(cmdline or comm)[:500],
            "rss_bytes": rss_pages * page_size,
            "cpu_ticks": cpu_ticks,
        })
    processes.sort(key=lambda p: p["rss_bytes"], reverse=True)
    return processes[:limit]


# ------------------
# 待ち受けポート
# ------------------
def listening_ports() -> list[dict[str, Any]]:
    ports: dict[tuple[str, int], dict[str, Any]] = {}
    for proto, filename in (("tcp", "tcp"), ("tcp6", "tcp6"),
                            ("udp", "udp"), ("udp6", "udp6")):
        for line in _read_text(f"/proc/net/{filename}").splitlines()[1:]:
            parts = line.split()
            if len(parts) < 4:
                continue
            if proto.startswith("tcp") and parts[3] != "0A":
                continue
            try:
                port = int(parts[1].split(":")[1], 16)
            except (ValueError, IndexError):
                continue
            ports[(proto, port)] = {"protocol": proto, "port": port}
    return sorted(ports.values(), key=lambda p: (p["port"], p["protocol"]))


# ------------------
# systemd サービス
# ------------------
def _run_argv(argv: list[str], timeout: float = 10) -> tuple[int, str]:
    try:
        proc = subprocess.run(argv, capture_output=True, text=True,
                              timeout=timeout, check=False)
        return proc.returncode, proc.stdout or ""
    except (OSError, subprocess.TimeoutExpired):
        return 127, ""


def service_status(unit: str) -> dict[str, Any]:
    code, out = _run_argv(
        ["systemctl", "show", "--no-pager",
         "--property=ActiveState,SubState,Description,MainPID",
         "--", unit])
    props: dict[str, str] = {}
    for line in out.splitlines():
        if "=" in line:
            key, value = line.split("=", 1)
            props[key] = value
    return {
        "unit": unit,
        "active_state": props.get("ActiveState", "unknown"),
        "sub_state": props.get("SubState", ""),
        "description": props.get("Description", ""),
        "main_pid": props.get("MainPID", ""),
        "available": code == 0,
    }


def failed_units() -> list[str]:
    code, out = _run_argv(
        ["systemctl", "--failed", "--no-pager", "--plain",
         "--no-legend", "--type=service"])
    if code != 0:
        return []
    units = []
    for line in out.splitlines():
        parts = line.split()
        if parts:
            units.append(parts[0])
    return units[:50]


def service_logs(unit: str, lines: int = 100) -> list[str]:
    lines = max(1, min(lines, 500))
    _code, out = _run_argv(
        ["journalctl", f"--unit={unit}", "-n", str(lines),
         "--no-pager", "--output=short-iso"], timeout=15)
    return out.splitlines()[-lines:]


def service_action(unit: str, action: str) -> tuple[bool, str]:
    if action not in ("start", "stop", "restart"):
        return False, "許可されていない操作です"
    try:
        proc = subprocess.run(["systemctl", action, "--", unit],
                              capture_output=True, text=True,
                              timeout=60, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return False, f"操作を実行できませんでした: {exc.__class__.__name__}"
    if proc.returncode == 0:
        return True, f"{unit} を {action} しました"
    return False, f"{unit} の {action} に失敗しました（終了コード {proc.returncode}）"


# ------------------
# Guard 状態の読み取り（任意連携）
# ------------------
def guard_summary(state_dir: str) -> dict[str, Any] | None:
    if not state_dir:
        return None
    base = Path(state_dir)
    state_file = base / "state.json"
    if not state_file.is_file():
        return {"available": False, "checks": {}, "events": []}
    try:
        state = json.loads(state_file.read_text(encoding="utf-8"))
        if not isinstance(state, dict) \
                or not isinstance(state.get("checks"), dict):
            raise ValueError("unexpected state shape")
    except (OSError, ValueError):
        return {"available": False, "checks": {}, "events": [],
                "error": "状態ファイルを読めません（破損の可能性）"}
    events: list[dict[str, Any]] = []
    events_file = base / "events.jsonl"
    if events_file.is_file():
        try:
            # ------------------
            # 末尾だけ読む（肥大化しても重くならない）
            # ------------------
            with events_file.open("rb") as fh:
                fh.seek(0, os.SEEK_END)
                size = fh.tell()
                fh.seek(max(0, size - 262144))
                tail = fh.read().decode("utf-8", "replace")
            for line in tail.splitlines()[-50:]:
                try:
                    item = json.loads(line)
                except ValueError:
                    continue
                if isinstance(item, dict):
                    events.append(item)
        except OSError:
            pass
    updated_at = state.get("updated_at")
    stale = False
    age_seconds = None
    if isinstance(updated_at, str):
        try:
            from datetime import datetime
            parsed = datetime.fromisoformat(updated_at)
            age_seconds = int(time.time() - parsed.timestamp())
            stale = age_seconds > 180
        except ValueError:
            stale = True
    checks = {str(k): v for k, v in state["checks"].items()
              if isinstance(v, dict)}
    return {
        "available": True,
        "guard_version": state.get("guard_version")
        if isinstance(state.get("guard_version"), str) else None,
        "updated_at": updated_at,
        "age_seconds": age_seconds,
        "stale": stale,
        "checks": checks,
        "events": events,
    }
