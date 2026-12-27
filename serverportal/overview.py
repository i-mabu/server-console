# 📌 サーバー概要の収集
"""ホストの素性（OS・カーネル・CPU・IP・仮想化・更新要否等）を
標準ライブラリと /proc・/etc の読み取り、argv 実行の外部コマンドで
収集する。取得できない項目は None / 空で返し、画面を落とさない。
重い取得（systemd 一覧・Docker・パッケージ更新）はキャッシュする。
MAC アドレスや秘密値は含めない。"""

from __future__ import annotations

import json
import os
import platform
import re
import shutil
import socket
import subprocess
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from . import __version__
from .metrics import is_virtual_interface, unit_type

# 🧪 runner の型（テストでは差し替え可能）
# 🧹 runner(argv, timeout) -> (終了コード, stdout) を返す
# 呼び出し可能オブジェクト。既定は subprocess.run による実行。
Runner = Callable[[list[str], float], tuple[int, str]]

# ⚡ キャッシュ期間（秒）
_STATIC_TTL_SECONDS = 300.0
_DYNAMIC_TTL_SECONDS = 60.0
_UPDATES_TTL_SECONDS = 600.0

# 📁 再起動要否の目印ファイル
_REBOOT_REQUIRED_PATHS = (
    "/var/run/reboot-required",
    "/run/reboot-required",
)
_REBOOT_PACKAGES_PATHS = (
    "/var/run/reboot-required.pkgs",
    "/run/reboot-required.pkgs",
)


# 📁 既定のファイル読み取り・コマンド実行
def _read_text(path: str) -> str:
    try:
        return Path(path).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def _default_runner(argv: list[str], timeout: float) -> tuple[int, str]:
    try:
        proc = subprocess.run(argv, capture_output=True, text=True,
                              timeout=timeout, check=False)
        return proc.returncode, proc.stdout or ""
    except (OSError, subprocess.TimeoutExpired):
        return 127, ""


# 📌 /etc/os-release の解析
def parse_os_release(text: str) -> dict[str, str]:
    """os-release 形式（KEY=value、引用符付き可）を辞書にする。"""
    values: dict[str, str] = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] \
                and value[0] in ("'", '"'):
            value = value[1:-1]
        values[key.strip()] = value
    return {
        "id": values.get("ID", ""),
        "name": values.get("NAME", ""),
        "version_id": values.get("VERSION_ID", ""),
        "pretty_name": values.get("PRETTY_NAME", ""),
    }


# 🎨 /proc/cpuinfo の解析
def parse_cpuinfo(text: str) -> dict[str, Any]:
    """CPU モデル名と論理プロセッサ数を返す。"""
    model = ""
    processors = 0
    for line in text.splitlines():
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        key, value = key.strip().lower(), value.strip()
        if key == "processor":
            processors += 1
        elif key in ("model name", "cpu model", "hardware") \
                and value and not model:
            model = value
    return {"model": model, "processors": processors or None}


# 🚀 /proc/stat の起動時刻
def parse_boot_time(text: str) -> int | None:
    for line in text.splitlines():
        if line.startswith("btime "):
            try:
                return int(line.split()[1])
            except (ValueError, IndexError):
                return None
    return None


# 📌 ip -j addr の解析
def parse_ip_addr_json(text: str) -> list[dict[str, Any]]:
    """``ip -j addr show`` の JSON から IF とアドレスを取り出す。

    MAC アドレス（address フィールド）は意図的に含めない。
    """
    try:
        data = json.loads(text)
    except ValueError:
        return []
    if not isinstance(data, list):
        return []
    interfaces: list[dict[str, Any]] = []
    for item in data:
        if not isinstance(item, dict):
            continue
        name = str(item.get("ifname", "")).strip()
        if not name:
            continue
        addresses: list[str] = []
        for addr in item.get("addr_info") or []:
            if not isinstance(addr, dict):
                continue
            local = str(addr.get("local", "")).strip()
            if not local:
                continue
            # 📌 リンクローカルは概要の主情報ではないため除く
            if local.lower().startswith(("fe80:", "fe9", "fea", "feb")):
                continue
            prefix = addr.get("prefixlen")
            addresses.append(
                f"{local}/{prefix}" if isinstance(prefix, int) else local)
        interfaces.append({
            "name": name,
            "addresses": addresses,
            "virtual": is_virtual_interface(name),
            "loopback": name == "lo",
        })
    interfaces.sort(key=lambda n: (n["virtual"], n["loopback"],
                                   n["name"]))
    return interfaces


# 📌 systemd ユニット一覧の解析
def _systemd_unit_rows(
        text: str) -> list[tuple[str, str, str]]:
    """list-units 出力から (ユニット名, ACTIVE, SUB) を取り出す。"""
    rows: list[tuple[str, str, str]] = []
    for line in text.splitlines():
        parts = line.split()
        if parts and parts[0] == "●":
            parts = parts[1:]
        # 📌 UNIT LOAD ACTIVE SUB DESCRIPTION...
        if len(parts) < 4 or "." not in parts[0]:
            continue
        rows.append((parts[0], parts[2], parts[3]))
    return rows


def parse_systemd_units(text: str) -> dict[str, Any]:
    """``systemctl list-units`` の平文出力から件数を数える。

    従来フィールドの意味（service のみの件数）を保つため、
    service 以外の種別はここでは数えない（種別別は
    :func:`parse_systemd_units_by_type`）。
    """
    total = 0
    running = 0
    failed = 0
    for unit, active, sub in _systemd_unit_rows(text):
        if unit_type(unit) != "service":
            continue
        total += 1
        if active == "active" and sub == "running":
            running += 1
        if active == "failed" or sub == "failed":
            failed += 1
    return {"total_units": total, "running_units": running,
            "failed_units": failed}


def parse_systemd_units_by_type(text: str) -> dict[str, Any]:
    """種別ごとの total/running/failed と failed ユニット一覧。

    running は従来定義どおり ACTIVE=active かつ SUB=running。
    """
    by_type: dict[str, dict[str, int]] = {}
    failed_by_type: dict[str, list[str]] = {}
    for unit, active, sub in _systemd_unit_rows(text):
        kind = unit_type(unit)
        bucket = by_type.setdefault(
            kind, {"total": 0, "active": 0, "running": 0,
                   "failed": 0})
        bucket["total"] += 1
        if active == "active":
            bucket["active"] += 1
        if active == "active" and sub == "running":
            bucket["running"] += 1
        if active == "failed" or sub == "failed":
            bucket["failed"] += 1
            names = failed_by_type.setdefault(kind, [])
            if unit not in names and len(names) < 50:
                names.append(unit)
    return {"by_type": by_type,
            "failed_units_by_type": failed_by_type}


# 📌 パッケージ更新件数の解析
def parse_apt_upgradable(text: str) -> int:
    """``apt list --upgradable`` の件数（見出し行を除く）。"""
    count = 0
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("Listing"):
            continue
        if "/" in line.split()[0]:
            count += 1
    return count


def parse_dnf_check_update(text: str) -> int:
    """``dnf check-update`` の件数（空行と見出しを除く）。"""
    count = 0
    for line in text.splitlines():
        parts = line.split()
        if len(parts) >= 3 and "." in parts[0] \
                and not line.startswith(("Last metadata", "Obsoleting")):
            count += 1
    return count


def parse_apt_packages(
        text: str, limit: int = 50) -> list[dict[str, Any]]:
    """``apt list --upgradable`` から名前と新バージョンを取り出す。"""
    packages: list[dict[str, Any]] = []
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("Listing"):
            continue
        parts = line.split()
        if len(parts) < 2 or "/" not in parts[0]:
            continue
        packages.append({"name": parts[0].split("/", 1)[0],
                         "version": parts[1]})
        if len(packages) >= limit:
            break
    return packages


def parse_dnf_packages(
        text: str, limit: int = 50) -> list[dict[str, Any]]:
    """``dnf check-update`` から名前（とバージョン）を取り出す。"""
    packages: list[dict[str, Any]] = []
    for line in text.splitlines():
        if line.startswith("Obsoleting"):
            break
        parts = line.split()
        if len(parts) >= 3 and "." in parts[0] \
                and not line.startswith("Last metadata"):
            # 💡 "pkg.x86_64" のアーキテクチャ接尾辞は落とす
            name = parts[0].rsplit(".", 1)[0]
            packages.append({"name": name, "version": parts[1]})
            if len(packages) >= limit:
                break
    return packages


def parse_reboot_packages(text: str) -> list[str]:
    """reboot-required.pkgs（1 行 1 パッケージ名）を一覧にする。"""
    names: list[str] = []
    for line in text.splitlines():
        name = line.strip()
        if name and name not in names:
            names.append(name)
        if len(names) >= 200:
            break
    return names


# 📌 タイムゾーン名の取得
def _timezone_name() -> str:
    try:
        target = os.readlink("/etc/localtime")
    except OSError:
        target = ""
    marker = "zoneinfo/"
    if marker in target:
        return target.split(marker, 1)[1]
    local = datetime.now().astimezone()
    key = getattr(local.tzinfo, "key", "")
    if key:
        return str(key)
    return time.tzname[0] if time.tzname else ""


# ⚡ 概要コレクタ（キャッシュ付き）
class OverviewCollector:
    """静的情報・準動的情報・更新情報を別々にキャッシュする。"""

    def __init__(self, runner: Runner | None = None,
                 read_text: Callable[[str], str] | None = None,
                 which: Callable[[str], str | None] | None = None,
                 exists: Callable[[str], bool] | None = None) -> None:
        self._runner = runner or _default_runner
        self._read_text = read_text or _read_text
        self._which = which or shutil.which
        self._exists = exists or (lambda p: Path(p).exists())
        self._lock = threading.Lock()
        self._cache: dict[str, tuple[float, Any]] = {}

    # ⚡ キャッシュ経由の取得
    def _cached(self, key: str, ttl: float,
                producer: Callable[[], Any]) -> Any:
        now = time.monotonic()
        with self._lock:
            hit = self._cache.get(key)
            if hit and now - hit[0] < ttl:
                return hit[1]
        value = producer()
        with self._lock:
            self._cache[key] = (now, value)
        return value

    # 📌 静的情報（OS・CPU・仮想化・IP）
    def _static(self) -> dict[str, Any]:
        os_info = parse_os_release(self._read_text("/etc/os-release"))
        cpu = parse_cpuinfo(self._read_text("/proc/cpuinfo"))
        interfaces: list[dict[str, Any]] = []
        if self._which("ip"):
            _code, out = self._runner(["ip", "-j", "addr", "show"], 3)
            interfaces = parse_ip_addr_json(out)
        virtualization: str | None = None
        if self._which("systemd-detect-virt"):
            code, out = self._runner(["systemd-detect-virt"], 3)
            detected = out.strip().splitlines()[0].strip() \
                if out.strip() else ""
            if detected:
                virtualization = detected
            elif code == 1:
                virtualization = "none"
        return {
            "hostname": socket.gethostname(),
            "os": os_info,
            "kernel": platform.release(),
            "arch": platform.machine(),
            "cpu_model": cpu["model"],
            "cpu_cores": os.cpu_count() or cpu["processors"],
            "interfaces": interfaces,
            "virtualization": virtualization,
            "timezone": _timezone_name(),
        }

    # 📌 準動的情報（systemd 件数）
    def _systemd(self) -> dict[str, Any]:
        unavailable = {"available": False, "total_units": None,
                       "running_units": None, "failed_units": None,
                       "by_type": {}, "failed_units_by_type": {}}
        if not self._which("systemctl"):
            return unavailable
        # 💡 種別別集計のため全種別を取得する（従来件数は service のみ）
        code, out = self._runner(
            ["systemctl", "list-units", "--all", "--no-pager",
             "--plain", "--no-legend"], 5)
        if code != 0:
            return unavailable
        return {"available": True, **parse_systemd_units(out),
                **parse_systemd_units_by_type(out)}

    # ⚡ パッケージ更新（キャッシュ参照のみ）
    def _updates(self) -> dict[str, Any]:
        reboot_required = any(self._exists(p)
                              for p in _REBOOT_REQUIRED_PATHS)
        reboot_packages: list[str] = []
        if reboot_required:
            for path in _REBOOT_PACKAGES_PATHS:
                reboot_packages = parse_reboot_packages(
                    self._read_text(path))
                if reboot_packages:
                    break
        count: int | None = None
        source = ""
        packages: list[dict[str, Any]] = []
        if self._which("apt"):
            code, out = self._runner(
                ["apt", "list", "--upgradable"], 10)
            if code == 0:
                count = parse_apt_upgradable(out)
                packages = parse_apt_packages(out)
                source = "apt"
        elif self._which("dnf"):
            code, out = self._runner(
                ["dnf", "--cacheonly", "check-update"], 10)
            if code in (0, 100):
                count = parse_dnf_check_update(out)
                packages = parse_dnf_packages(out)
                source = "dnf"
        return {"available_count": count, "source": source,
                "reboot_required": reboot_required,
                "packages": packages,
                "reboot_packages": reboot_packages}

    # 📌 概要の組み立て
    def collect(self, metrics: dict[str, Any],
                guard: dict[str, Any],
                features: dict[str, Any],
                peers: list[dict[str, Any]] | None,
                peers_configured: int,
                docker_info: dict[str, Any]) -> dict[str, Any]:
        static = self._cached("static", _STATIC_TTL_SECONDS,
                              self._static)
        systemd = self._cached("systemd", _DYNAMIC_TTL_SECONDS,
                               self._systemd)
        updates = self._cached("updates", _UPDATES_TTL_SECONDS,
                               self._updates)
        interfaces = static["interfaces"]
        primary = [n for n in interfaces
                   if not n["virtual"] and not n["loopback"]]
        virtual_count = sum(1 for n in interfaces if n["virtual"])
        boot_time = parse_boot_time(self._read_text("/proc/stat"))
        checks = guard.get("checks") or {}
        statuses = [str(c.get("status", ""))
                    for c in checks.values() if isinstance(c, dict)]
        now = datetime.now(timezone.utc).astimezone()
        return {
            "hostname": metrics.get("hostname") or static["hostname"],
            "os": static["os"],
            "kernel": static["kernel"],
            "arch": static["arch"],
            "cpu": {"model": static["cpu_model"],
                    "cores": static["cpu_cores"]},
            "memory_total": (metrics.get("memory") or {}).get("total"),
            "disk": metrics.get("disk"),
            "uptime_seconds": metrics.get("uptime_seconds"),
            "boot_time": boot_time,
            "timezone": static["timezone"],
            "now": now.isoformat(timespec="seconds"),
            "interfaces": primary,
            "virtual_interface_count": virtual_count,
            "virtualization": static["virtualization"],
            "systemd": systemd,
            "docker": docker_info,
            "guard": {
                "configured": bool(guard.get("configured")),
                "available": bool(guard.get("available")),
                "total": len(statuses),
                "ok": statuses.count("ok"),
                "failing": statuses.count("failing"),
                "down": statuses.count("down"),
                "stale": bool(guard.get("stale")),
                "version": guard.get("guard_version") or None,
            },
            "peers": {
                "configured": peers_configured,
                "ok": (sum(1 for p in peers if p.get("ok"))
                       if peers is not None else None),
            },
            "versions": {
                "portal": __version__,
                "guard": guard.get("guard_version") or None,
            },
            "features": {
                "terminal": bool(features.get("terminal", {})
                                 .get("enabled")),
                "files": bool(features.get("files", {}).get("enabled")),
                "files_write": bool(features.get("files", {})
                                    .get("allow_write")),
                "docker": bool(features.get("docker", {})
                               .get("enabled")),
                "docker_actions": bool(features.get("docker", {})
                                       .get("allow_actions")),
                "power": bool(features.get("power", {})
                              .get("enabled")),
                "power_shutdown": bool(features.get("power", {})
                                       .get("allow_shutdown")),
            },
            "updates": updates,
        }
