# ------------------
# チェック実装
# ------------------
"""各チェック種別の実装。すべて標準ライブラリのみで、外部コマンドは
argv 配列で実行し shell は使わない。結果は (ok, detail, value) で返す。"""

from __future__ import annotations

import os
import shutil
import socket
import ssl
import subprocess
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

Result = tuple[bool, str, float | None]


# ------------------
# 共通ヘルパー
# ------------------
def _run_argv(argv: list[str], timeout: float) -> tuple[int, str]:
    try:
        proc = subprocess.run(argv, capture_output=True, text=True,
                              timeout=timeout, check=False)
        return proc.returncode, (proc.stdout or "") + (proc.stderr or "")
    except FileNotFoundError:
        return 127, f"コマンドが見つかりません: {argv[0]}"
    except subprocess.TimeoutExpired:
        return 124, f"タイムアウトしました: {argv[0]}"
    except OSError as exc:
        return 126, f"実行できませんでした: {exc.__class__.__name__}"


def _meminfo() -> dict[str, int]:
    info: dict[str, int] = {}
    try:
        for line in Path("/proc/meminfo").read_text().splitlines():
            parts = line.split()
            if len(parts) >= 2 and parts[0].endswith(":"):
                info[parts[0][:-1]] = int(parts[1]) * 1024
    except (OSError, ValueError):
        pass
    return info


def _cpu_times() -> tuple[int, int] | None:
    try:
        first = Path("/proc/stat").read_text().splitlines()[0].split()[1:]
        values = [int(v) for v in first]
        idle = values[3] + (values[4] if len(values) > 4 else 0)
        return sum(values), idle
    except (OSError, ValueError, IndexError):
        return None


# ------------------
# 個別チェック
# ------------------
def check_systemd(check: dict[str, Any]) -> Result:
    unit = check["unit"]
    code, out = _run_argv(
        ["systemctl", "is-active", "--quiet", "--", unit],
        float(check.get("timeout_seconds", 10)))
    if code == 0:
        return True, f"{unit} は active です", None
    return False, f"{unit} が active ではありません（終了コード {code}）", None


def check_process(check: dict[str, Any]) -> Result:
    pattern = check["pattern"]
    count = 0
    proc_root = Path("/proc")
    for entry in proc_root.iterdir():
        if not entry.name.isdigit() or int(entry.name) == os.getpid():
            continue
        try:
            cmdline = (entry / "cmdline").read_bytes() \
                .replace(b"\x00", b" ").decode("utf-8", "replace")
            comm = (entry / "comm").read_text().strip()
        except OSError:
            continue
        if pattern in cmdline or pattern in comm:
            count += 1
    if count > 0:
        return True, f"パターンに一致するプロセスが {count} 件あります", float(count)
    return False, "パターンに一致するプロセスがありません", 0.0


def check_tcp_connect(check: dict[str, Any]) -> Result:
    host = str(check.get("host", "127.0.0.1"))
    port = int(check["port"])
    timeout = float(check.get("timeout_seconds", 5))
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True, f"{host}:{port} へ接続できました", None
    except OSError as exc:
        return False, f"{host}:{port} へ接続できません: {exc.__class__.__name__}", None


def _listening_ports() -> set[int]:
    ports: set[int] = set()
    for name in ("tcp", "tcp6", "udp", "udp6"):
        try:
            lines = Path(f"/proc/net/{name}").read_text().splitlines()[1:]
        except OSError:
            continue
        for line in lines:
            parts = line.split()
            if len(parts) < 4:
                continue
            state = parts[3]
            is_tcp = name.startswith("tcp")
            if is_tcp and state != "0A":
                continue
            try:
                ports.add(int(parts[1].split(":")[1], 16))
            except (ValueError, IndexError):
                continue
    return ports


def check_tcp_listen(check: dict[str, Any]) -> Result:
    port = int(check["port"])
    if port in _listening_ports():
        return True, f"ポート {port} は待ち受け中です", None
    return False, f"ポート {port} は待ち受けていません", None


def _cert_days_left(host: str, port: int, timeout: float) -> int | None:
    try:
        ctx = ssl.create_default_context()
        with socket.create_connection((host, port), timeout=timeout) as sock:
            with ctx.wrap_socket(sock, server_hostname=host) as tls:
                cert = tls.getpeercert()
        not_after = cert.get("notAfter")
        if not not_after:
            return None
        expiry = datetime.strptime(not_after, "%b %d %H:%M:%S %Y %Z") \
            .replace(tzinfo=timezone.utc)
        return (expiry - datetime.now(timezone.utc)).days
    except (OSError, ssl.SSLError, ValueError):
        return None


def check_http(check: dict[str, Any]) -> Result:
    url = check["url"]
    timeout = float(check.get("timeout_seconds", 10))
    expect = int(check.get("expect_status", 200))
    keyword = check.get("keyword")
    request = urllib.request.Request(
        url, headers={"User-Agent": "ServerGuard/1.1"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as resp:
            status = resp.status
            body = resp.read(65536).decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        status = exc.code
        body = exc.read(65536).decode("utf-8", "replace") \
            if exc.fp else ""
    except (urllib.error.URLError, OSError) as exc:
        return False, f"HTTP 取得に失敗しました: {exc.__class__.__name__}", None
    if status != expect:
        return False, f"HTTP ステータス {status}（期待値 {expect}）", float(status)
    if isinstance(keyword, str) and keyword and keyword not in body:
        return False, "応答にキーワードが含まれていません", float(status)
    warn_days = check.get("cert_warn_days")
    if url.startswith("https://") and isinstance(warn_days, (int, float)):
        from urllib.parse import urlparse
        parsed = urlparse(url)
        days = _cert_days_left(parsed.hostname or "", parsed.port or 443,
                               timeout)
        if days is not None and days < warn_days:
            return False, f"証明書の残り日数が {days} 日です（警告閾値 {warn_days} 日）", float(days)
        if days is not None:
            return True, f"HTTP {status}、証明書残り {days} 日", float(status)
    return True, f"HTTP {status} で応答しました", float(status)


def check_disk(check: dict[str, Any]) -> Result:
    path = str(check.get("path", "/"))
    threshold = float(check.get("threshold_percent", 90))
    try:
        usage = shutil.disk_usage(path)
    except OSError as exc:
        return False, f"ディスク情報を取得できません: {exc.__class__.__name__}", None
    percent = usage.used / usage.total * 100 if usage.total else 0.0
    ok = percent < threshold
    return ok, f"{path} 使用率 {percent:.1f}%（閾値 {threshold:.0f}%）", percent


def check_inode(check: dict[str, Any]) -> Result:
    path = str(check.get("path", "/"))
    threshold = float(check.get("threshold_percent", 90))
    try:
        st = os.statvfs(path)
    except OSError as exc:
        return False, f"inode 情報を取得できません: {exc.__class__.__name__}", None
    if st.f_files == 0:
        return True, f"{path} は inode 数を報告しません", None
    percent = (st.f_files - st.f_ffree) / st.f_files * 100
    ok = percent < threshold
    return ok, f"{path} inode 使用率 {percent:.1f}%（閾値 {threshold:.0f}%）", percent


def check_memory(check: dict[str, Any]) -> Result:
    threshold = float(check.get("threshold_percent", 95))
    info = _meminfo()
    total = info.get("MemTotal", 0)
    available = info.get("MemAvailable", info.get("MemFree", 0))
    if not total:
        return False, "メモリ情報を取得できません", None
    percent = (total - available) / total * 100
    ok = percent < threshold
    return ok, f"メモリ使用率 {percent:.1f}%（閾値 {threshold:.0f}%）", percent


def check_swap(check: dict[str, Any]) -> Result:
    threshold = float(check.get("threshold_percent", 90))
    info = _meminfo()
    total = info.get("SwapTotal", 0)
    free = info.get("SwapFree", 0)
    if not total:
        return True, "swap は設定されていません", 0.0
    percent = (total - free) / total * 100
    ok = percent < threshold
    return ok, f"swap 使用率 {percent:.1f}%（閾値 {threshold:.0f}%）", percent


def check_load(check: dict[str, Any]) -> Result:
    threshold = float(check.get("threshold_per_cpu", 2.0))
    try:
        load1 = os.getloadavg()[0]
    except OSError:
        return False, "load average を取得できません", None
    cpus = os.cpu_count() or 1
    per_cpu = load1 / cpus
    ok = per_cpu < threshold
    return ok, (f"load(1分) {load1:.2f} / CPU {cpus} 台 = {per_cpu:.2f}"
                f"（閾値 {threshold}）"), per_cpu


def check_cpu(check: dict[str, Any]) -> Result:
    threshold = float(check.get("threshold_percent", 95))
    interval = float(check.get("sample_seconds", 0.5))
    first = _cpu_times()
    if first is None:
        return False, "CPU 情報を取得できません", None
    time.sleep(max(0.05, min(interval, 5.0)))
    second = _cpu_times()
    if second is None or second[0] == first[0]:
        return True, "CPU 使用率を計測できませんでした（変化なし）", 0.0
    total_delta = second[0] - first[0]
    idle_delta = second[1] - first[1]
    percent = (1 - idle_delta / total_delta) * 100
    ok = percent < threshold
    return ok, f"CPU 使用率 {percent:.1f}%（閾値 {threshold:.0f}%）", percent


def check_file_size(check: dict[str, Any]) -> Result:
    path = Path(check["path"])
    max_bytes = float(check["max_bytes"])
    try:
        size = path.stat().st_size
    except OSError:
        return False, f"ファイルが見つかりません: {path}", None
    ok = size <= max_bytes
    return ok, f"{path} サイズ {size} バイト（上限 {int(max_bytes)}）", float(size)


def check_file_age(check: dict[str, Any]) -> Result:
    path = Path(check["path"])
    max_age = float(check["max_age_seconds"])
    try:
        mtime = path.stat().st_mtime
    except OSError:
        return False, f"ファイルが見つかりません: {path}", None
    age = time.time() - mtime
    ok = age <= max_age
    return ok, f"{path} 最終更新から {int(age)} 秒（上限 {int(max_age)} 秒）", age


def check_command(check: dict[str, Any]) -> Result:
    argv = list(check["argv"])
    expect = int(check.get("expect_exit_code", 0))
    timeout = float(check.get("timeout_seconds", 30))
    code, _out = _run_argv(argv, timeout)
    ok = code == expect
    return ok, f"コマンド {argv[0]} 終了コード {code}（期待値 {expect}）", float(code)


# ------------------
# ディスパッチ
# ------------------
_DISPATCH = {
    "systemd": check_systemd,
    "process": check_process,
    "tcp_connect": check_tcp_connect,
    "tcp_listen": check_tcp_listen,
    "http": check_http,
    "disk": check_disk,
    "inode": check_inode,
    "memory": check_memory,
    "swap": check_swap,
    "load": check_load,
    "cpu": check_cpu,
    "file_size": check_file_size,
    "file_age": check_file_age,
    "command": check_command,
}


def run_check(check: dict[str, Any]) -> Result:
    func = _DISPATCH[check["type"]]
    try:
        return func(check)
    except Exception as exc:
        return False, f"チェック内部エラー: {exc.__class__.__name__}", None
