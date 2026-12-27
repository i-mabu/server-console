# 📌 システム情報の収集
"""CPU・メモリ・disk・ネットワーク・プロセス・待ち受けポート・
systemd サービス状態を標準ライブラリと /proc から収集する。
取得できない項目は None / 空で返し、画面全体を落とさない。"""

from __future__ import annotations

import ipaddress
import json
import os
import re
import shutil
import socket
import subprocess
import threading
import time
from pathlib import Path
from typing import Any


# 📌 基本ヘルパー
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


# 📌 メトリクス本体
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


# 📌 仮想インターフェース判定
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
                # 💡 速度は前回計測との差分で後段が埋める（初回は None）
                "rx_bps": None,
                "tx_bps": None,
                "virtual": is_virtual_interface(name.strip()),
                "loopback": name.strip() == "lo",
            })
        except ValueError:
            continue
    # 🌐 主要IFを先に、次に通信量の多い順
    interfaces.sort(key=lambda n: (n["virtual"],
                                   -(n["rx_bytes"] + n["tx_bytes"])))
    return interfaces


# ⚡ ネットワーク速度の前回計測（スレッド安全に保持）
_network_lock = threading.Lock()
_network_previous: dict[str, tuple[float, int, int]] = {}


def apply_network_rates(
        interfaces: list[dict[str, Any]],
        now: float | None = None) -> list[dict[str, Any]]:
    """前回計測との差分で rx_bps / tx_bps（bytes/秒）を埋める。

    初回計測・カウンタ巻き戻り（再起動等）・経過時間ゼロの場合は
    None のままにする。状態はモジュール内でロック付きで保持する。
    """
    moment = time.monotonic() if now is None else now
    with _network_lock:
        current: dict[str, tuple[float, int, int]] = {}
        for iface in interfaces:
            name = str(iface.get("name", ""))
            rx = int(iface.get("rx_bytes", 0))
            tx = int(iface.get("tx_bytes", 0))
            previous = _network_previous.get(name)
            if previous is not None:
                elapsed = moment - previous[0]
                if elapsed > 0 and rx >= previous[1] \
                        and tx >= previous[2]:
                    iface["rx_bps"] = round(
                        (rx - previous[1]) / elapsed, 1)
                    iface["tx_bps"] = round(
                        (tx - previous[2]) / elapsed, 1)
            current[name] = (moment, rx, tx)
        # 🧹 消えたインターフェースの状態は残さない
        _network_previous.clear()
        _network_previous.update(current)
    return interfaces


def _network() -> list[dict[str, Any]]:
    return apply_network_rates(
        parse_network_dev(_read_text("/proc/net/dev")))


# 🔐 コマンドラインの秘密値マスク
_SECRET_ARG_RE = re.compile(
    r"(?i)(--?(?:password|passwd|token|secret|api[-_]?key|auth)"
    r"(?:=|\s+))\S+")


def redact_command(command: str) -> str:
    masked = _SECRET_ARG_RE.sub(r"\1***", command)
    masked = re.sub(r"(://[^:/@\s]+:)[^@\s]+@", r"\1***@", masked)
    return masked


# 📌 プロセス上位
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


# 📌 cgroup パスから systemd ユニット名を抽出
def parse_cgroup_unit(text: str) -> str | None:
    """cgroup 内容から最も内側の *.service / *.scope を返す。

    cgroup v2（``0::/system.slice/sshd.service``）と v1 の複数行
    形式の両方に対応する。見つからなければ None。
    """
    unit: str | None = None
    for line in text.splitlines():
        # 💡 "階層ID:コントローラー:パス" のパス部分だけを見る
        path = line.rsplit(":", 1)[-1] if ":" in line else line
        for component in path.split("/"):
            component = component.strip()
            if component.endswith((".service", ".scope")) \
                    and len(component) > len(".scope"):
                unit = component
    return unit


def _process_unit(entry: Path) -> str | None:
    try:
        return parse_cgroup_unit(
            (entry / "cgroup").read_text(
                encoding="utf-8", errors="replace"))
    except OSError:
        return None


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
            "unit": _process_unit(entry),
        })
    processes.sort(key=lambda p: p["rss_bytes"], reverse=True)
    return processes[:limit]


# 📌 待ち受けポート
# 🌐 アドレス範囲の定義（scope 判定用）
_TAILNET_V4 = ipaddress.ip_network("100.64.0.0/10")
_TAILNET_V6 = ipaddress.ip_network("fd7a:115c:a1e0::/48")
_PRIVATE_NETWORKS = tuple(ipaddress.ip_network(cidr) for cidr in (
    "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16",
    "169.254.0.0/16", "192.0.0.0/24", "198.18.0.0/15",
    "240.0.0.0/4", "fc00::/7", "fe80::/10", "ff00::/8",
))


def address_scope(address: str) -> str:
    """待ち受けアドレスの到達範囲を分類する。

    public（全インターフェース／グローバル）・tailnet（Tailscale の
    CGNAT／ULA 範囲）・localhost・private（RFC1918 等）のいずれか。
    """
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return "private"
    # 💡 IPv4 射影 IPv6 は射影先で判定する
    mapped = getattr(ip, "ipv4_mapped", None)
    if mapped is not None:
        ip = mapped
    if ip.is_unspecified:
        return "public"
    if ip.is_loopback:
        return "localhost"
    if isinstance(ip, ipaddress.IPv4Address) and ip in _TAILNET_V4:
        return "tailnet"
    if isinstance(ip, ipaddress.IPv6Address) and ip in _TAILNET_V6:
        return "tailnet"
    if any(ip.version == net.version and ip in net
           for net in _PRIVATE_NETWORKS):
        return "private"
    return "public"


def _decode_proc_address(hex_address: str, ipv6: bool) -> str | None:
    """``/proc/net/*`` の 16 進ローカルアドレスを文字列に戻す。

    IPv4 はリトルエンディアン 4 バイト、IPv6 は 4 バイト語ごとに
    バイト順が反転している。
    """
    try:
        raw = bytes.fromhex(hex_address)
    except ValueError:
        return None
    if ipv6:
        if len(raw) != 16:
            return None
        raw = b"".join(raw[i:i + 4][::-1] for i in range(0, 16, 4))
    else:
        if len(raw) != 4:
            return None
        raw = raw[::-1]
    return str(ipaddress.ip_address(raw))


def _socket_owners(
        inodes: set[str],
        proc_root: str) -> dict[str, dict[str, Any]]:
    """socket inode から所有プロセス（pid・名前・unit）を引く。

    ``/proc/*/fd`` のシンボリックリンクを走査する。権限不足等で
    読めないプロセスは黙って飛ばす（取得不可は呼び出し側で None）。
    """
    owners: dict[str, dict[str, Any]] = {}
    remaining = {inode for inode in inodes if inode and inode != "0"}
    if not remaining:
        return owners
    try:
        entries = sorted(
            (e for e in Path(proc_root).iterdir() if e.name.isdigit()),
            key=lambda e: int(e.name))
    except OSError:
        return owners
    for entry in entries:
        if not remaining:
            break
        try:
            fds = list((entry / "fd").iterdir())
        except OSError:
            continue
        found: list[str] = []
        for fd in fds:
            try:
                target = os.readlink(fd)
            except OSError:
                continue
            if target.startswith("socket:[") \
                    and target.endswith("]"):
                inode = target[len("socket:["):-1]
                if inode in remaining:
                    found.append(inode)
        if not found:
            continue
        try:
            comm = (entry / "comm").read_text(
                encoding="utf-8", errors="replace").strip()
        except OSError:
            comm = ""
        try:
            cmdline = (entry / "cmdline").read_bytes() \
                .replace(b"\x00", b" ") \
                .decode("utf-8", "replace").strip()
        except OSError:
            cmdline = ""
        info = {
            "pid": int(entry.name),
            "process": process_display_name(comm, cmdline)
            if (comm or cmdline) else None,
            "unit": _process_unit(entry),
        }
        for inode in found:
            owners[inode] = info
            remaining.discard(inode)
    return owners


def listening_ports(proc_root: str = "/proc") -> list[dict[str, Any]]:
    """待ち受けソケット一覧（アドレス・範囲・所有プロセス付き）。

    TCP は LISTEN 状態のみ。所有プロセスが引けない場合は
    process / unit / pid が None になる。
    """
    ports: dict[tuple[str, str, int], dict[str, Any]] = {}
    inodes: dict[tuple[str, str, int], str] = {}
    for proto, filename in (("tcp", "tcp"), ("tcp6", "tcp6"),
                            ("udp", "udp"), ("udp6", "udp6")):
        text = _read_text(str(Path(proc_root) / "net" / filename))
        for line in text.splitlines()[1:]:
            parts = line.split()
            if len(parts) < 4:
                continue
            if proto.startswith("tcp") and parts[3] != "0A":
                continue
            local = parts[1].rsplit(":", 1)
            if len(local) != 2:
                continue
            try:
                port = int(local[1], 16)
            except ValueError:
                continue
            address = _decode_proc_address(
                local[0], ipv6=proto.endswith("6"))
            if address is None:
                continue
            key = (proto, address, port)
            if key in ports:
                continue
            ports[key] = {
                "protocol": proto,
                "port": port,
                "address": address,
                "scope": address_scope(address),
                "process": None,
                "unit": None,
                "pid": None,
            }
            # 💡 inode は 10 番目のフィールド
            inodes[key] = parts[9] if len(parts) > 9 else ""
    owners = _socket_owners(set(inodes.values()), proc_root)
    for key, entry in ports.items():
        owner = owners.get(inodes.get(key, ""))
        if owner:
            entry.update(owner)
    # 💡 同じ範囲・所有者の重複（ntp の多数アドレス等）は1行に集約
    deduped: dict[tuple[Any, ...], dict[str, Any]] = {}
    for entry in ports.values():
        dkey = (entry["protocol"], entry["port"], entry["scope"],
                entry["process"], entry["unit"])
        if dkey not in deduped:
            deduped[dkey] = entry
    return sorted(deduped.values(),
                  key=lambda p: (p["port"], p["protocol"],
                                 p["address"]))


# 📌 systemd サービス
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


# 💡 systemd-run の一時ユニット（run-u123.service 等）は作業の残骸で
# 常駐サービスの障害ではないため、failed 警告の対象から外す
_TRANSIENT_UNIT = re.compile(r"^run-[a-z]?\d+\.(service|scope)$")


def is_transient_unit(unit: str) -> bool:
    """systemd-run 由来の一時ユニット名かどうかを返す。"""
    return bool(_TRANSIENT_UNIT.match(unit))


def failed_units() -> list[str]:
    code, out = _run_argv(
        ["systemctl", "--failed", "--no-pager", "--plain",
         "--no-legend", "--type=service"])
    if code != 0:
        return []
    units = []
    for line in out.splitlines():
        parts = line.split()
        if parts and not is_transient_unit(parts[0]):
            units.append(parts[0])
    return units[:50]


def unit_type(unit: str) -> str:
    """ユニット名の接尾辞（service / timer / socket 等）を返す。"""
    suffix = unit.rsplit(".", 1)[-1] if "." in unit else ""
    return suffix if suffix.isalpha() else "other"


def parse_failed_units_by_type(text: str) -> dict[str, list[str]]:
    """``systemctl --failed`` 出力を種別ごとの一覧に分ける。"""
    by_type: dict[str, list[str]] = {}
    for line in text.splitlines():
        parts = line.split()
        if parts and parts[0] == "●":
            parts = parts[1:]
        if not parts or "." not in parts[0]:
            continue
        if is_transient_unit(parts[0]):
            continue
        bucket = by_type.setdefault(unit_type(parts[0]), [])
        if parts[0] not in bucket and len(bucket) < 50:
            bucket.append(parts[0])
    return by_type


def failed_units_by_type() -> dict[str, list[str]]:
    """種別（service/timer/socket/scope/mount 等）ごとの failed 一覧。"""
    code, out = _run_argv(
        ["systemctl", "--failed", "--no-pager", "--plain",
         "--no-legend"])
    if code != 0:
        return {}
    return parse_failed_units_by_type(out)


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


# 🔄 Guard 状態の読み取り（任意連携）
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
            # 📌 末尾だけ読む（肥大化しても重くならない）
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
