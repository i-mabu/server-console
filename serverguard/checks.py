# 📌 チェック実装
"""各チェック種別の実装。すべて標準ライブラリのみで、外部コマンドは
argv 配列で実行し shell は使わない。結果は (ok, detail, value) で返す。"""

from __future__ import annotations

import glob as glob_mod
import ipaddress
import json
import os
import re
import shutil
import socket
import ssl
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

Result = tuple[bool, str, float | None]

# 📁 apt_updates / public_ports の参照先（テストで差し替え可能）
_REBOOT_REQUIRED_PATH = Path("/var/run/reboot-required")
_REBOOT_REQUIRED_PKGS_PATH = Path("/var/run/reboot-required.pkgs")
_UPDATES_AVAILABLE_PATH = Path("/var/lib/update-notifier/updates-available")
_APT_CACHE_PATH = Path(tempfile.gettempdir()) / "serverguard-apt-updates.json"
_PROC_NET_DIR = Path("/proc/net")
# 💡 apt 件数のプロセス内キャッシュ（ファイルキャッシュと併用）
_apt_memory_cache: tuple[float, int] | None = None


# 📌 共通ヘルパー
def _run_argv(argv: list[str], timeout: float,
              env: dict[str, str] | None = None) -> tuple[int, str]:
    try:
        proc = subprocess.run(argv, capture_output=True, text=True,
                              timeout=timeout, check=False, env=env)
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


# 📌 個別チェック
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
            lines = (_PROC_NET_DIR / name).read_text().splitlines()[1:]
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


# 🌐 リダイレクトを追わないハンドラ（3xx はそのまま判定対象にする）
class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def check_http(check: dict[str, Any]) -> Result:
    url = check["url"]
    timeout = float(check.get("timeout_seconds", 10))
    expect = int(check.get("expect_status", 200))
    keyword = check.get("keyword")
    request = urllib.request.Request(
        url, method="GET", headers={"User-Agent": "ServerGuard/1.1"})
    opener = urllib.request.build_opener(_NoRedirectHandler())
    try:
        with opener.open(request, timeout=timeout) as resp:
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
    if url.startswith("https://") and isinstance(warn_days, (int, float)) \
            and not isinstance(warn_days, bool):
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
    max_bytes = float(check["max_bytes"])
    pattern = check.get("path_glob")
    if isinstance(pattern, str) and pattern:
        # 📁 glob は複数ログの合計サイズで判定し、任意で単体上限も見る
        max_file = check.get("max_file_bytes")
        matched: list[tuple[Path, int]] = []
        for name in sorted(glob_mod.glob(pattern, recursive=True)):
            candidate = Path(name)
            try:
                if candidate.is_file():
                    matched.append((candidate, candidate.stat().st_size))
            except OSError:
                continue
        if not matched:
            return False, f"glob に一致するファイルがありません: {pattern}", None
        total = sum(size for _p, size in matched)
        largest_path, largest = max(matched, key=lambda item: item[1])
        detail = (f"{pattern} 一致 {len(matched)} 件、合計 {total} バイト"
                  f"（上限 {int(max_bytes)}）、最大 {largest} バイト"
                  f"（{largest_path}）")
        if total > max_bytes:
            return False, detail, float(total)
        if isinstance(max_file, (int, float)) \
                and not isinstance(max_file, bool) \
                and largest > float(max_file):
            return False, detail + f"、単体上限 {int(max_file)} 超過", float(total)
        return True, detail, float(total)
    path = Path(check["path"])
    try:
        size = path.stat().st_size
    except OSError:
        return False, f"ファイルが見つかりません: {path}", None
    ok = size <= max_bytes
    return ok, f"{path} サイズ {size} バイト（上限 {int(max_bytes)}）", float(size)


def check_file_age(check: dict[str, Any]) -> Result:
    path = Path(check["path"])
    # 💡 max_age_hours を優先し、従来の max_age_seconds も受け付ける
    if check.get("max_age_hours") is not None:
        max_age = float(check["max_age_hours"]) * 3600
        limit_text = f"上限 {float(check['max_age_hours']):g} 時間"
    else:
        max_age = float(check["max_age_seconds"])
        limit_text = f"上限 {int(max_age)} 秒"
    try:
        mtime = path.stat().st_mtime
    except OSError:
        return False, f"ファイルが見つかりません: {path}", None
    age = time.time() - mtime
    detail = (f"{path} 最終更新から {age / 3600:.2f} 時間"
              f"（{int(age)} 秒、{limit_text}）")
    prefix = check.get("status_prefix")
    if isinstance(prefix, str) and prefix:
        # 📌 バックアップ last-status 等の内容先頭も成功条件にする
        try:
            head = path.read_bytes()[:4096].decode("utf-8", "replace")
        except OSError as exc:
            return False, detail + f"、内容を読めません: {exc.__class__.__name__}", age
        if not head.startswith(prefix):
            return False, detail + f"、内容先頭が {prefix!r} と一致しません", age
        detail += f"、内容先頭 {prefix!r} 一致"
    return age <= max_age, detail, age


def check_command(check: dict[str, Any]) -> Result:
    argv = list(check["argv"])
    expect = int(check.get("expect_exit_code", 0))
    timeout = float(check.get("timeout_seconds", 30))
    code, _out = _run_argv(argv, timeout)
    ok = code == expect
    return ok, f"コマンド {argv[0]} 終了コード {code}（期待値 {expect}）", float(code)


# 📦 apt 更新件数の取得（更新の実行はしない）
def _parse_updates_available(text: str) -> int | None:
    # 💡 先頭行の最初の整数が更新件数（例 "3 packages can be updated."）
    for line in text.splitlines():
        if line.strip():
            match = re.search(r"\d+", line)
            return int(match.group()) if match else None
    return None


def _read_apt_cache(cache_seconds: float) -> int | None:
    global _apt_memory_cache
    now = time.time()
    if _apt_memory_cache is not None \
            and now - _apt_memory_cache[0] < cache_seconds:
        return _apt_memory_cache[1]
    try:
        # 🔐 シンボリックリンク経由の読み取りを避け、所有者も確認する
        fd = os.open(_APT_CACHE_PATH, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
        try:
            info = os.fstat(fd)
            if info.st_uid != os.geteuid():
                return None
            data = json.loads(os.read(fd, 4096).decode("utf-8"))
        finally:
            os.close(fd)
        cached_at = float(data["cached_at"])
        count = int(data["count"])
        if count < 0 or not 0 <= now - cached_at < cache_seconds:
            return None
        _apt_memory_cache = (cached_at, count)
        return count
    except (OSError, ValueError, KeyError, TypeError):
        return None


def _write_apt_cache(count: int) -> None:
    global _apt_memory_cache
    now = time.time()
    _apt_memory_cache = (now, count)
    try:
        # 🔐 O_NOFOLLOW で既存リンク先への書き込みを防ぐ
        fd = os.open(_APT_CACHE_PATH,
                     os.O_WRONLY | os.O_CREAT | os.O_TRUNC
                     | getattr(os, "O_NOFOLLOW", 0), 0o600)
        try:
            if os.fstat(fd).st_uid != os.geteuid():
                return
            os.write(fd, json.dumps(
                {"cached_at": now, "count": count}).encode("utf-8"))
        finally:
            os.close(fd)
    except OSError:
        pass


def _apt_upgradable_count(timeout: float,
                          cache_seconds: float) -> tuple[int | None, str]:
    if cache_seconds > 0:
        cached = _read_apt_cache(cache_seconds)
        if cached is not None:
            return cached, "apt list --upgradable（キャッシュ）"
    env = dict(os.environ, LC_ALL="C", DEBIAN_FRONTEND="noninteractive")
    code, out = _run_argv(["apt", "list", "--upgradable"], timeout, env=env)
    if code != 0:
        return None, f"apt list --upgradable 失敗（終了コード {code}）"
    # 💡 "Listing..." 見出しと警告を除き、"名前/スイート" 行を数える
    count = sum(1 for line in out.splitlines()
                if "/" in line.split(" ", 1)[0]
                and not line.startswith(("WARNING", "Listing")))
    if cache_seconds > 0:
        _write_apt_cache(count)
    return count, "apt list --upgradable"


def check_apt_updates(check: dict[str, Any]) -> Result:
    threshold = int(check.get("threshold_count", 0))
    # 💡 設定検証で bool を保証する。直接呼び出し時の非 bool は既定側に倒す
    fail_on_reboot = check.get("fail_on_reboot_required", True) is not False
    timeout = float(check.get("timeout_seconds", 30))
    cache_seconds = float(check.get("cache_seconds", 3600))
    reboot = _REBOOT_REQUIRED_PATH.exists()
    reboot_detail = ""
    if reboot:
        pkgs: list[str] = []
        try:
            pkgs = [line.strip() for line in
                    _REBOOT_REQUIRED_PKGS_PATH.read_text().splitlines()
                    if line.strip()]
        except OSError:
            pass
        reboot_detail = "、再起動が必要です" + (
            f"（対象: {', '.join(pkgs[:5])}"
            + (f" 他 {len(pkgs) - 5} 件" if len(pkgs) > 5 else "") + "）"
            if pkgs else "")
    count: int | None = None
    source = ""
    if _UPDATES_AVAILABLE_PATH.is_file():
        try:
            count = _parse_updates_available(
                _UPDATES_AVAILABLE_PATH.read_text(errors="replace"))
        except OSError:
            count = None
        if count is not None:
            source = "updates-available"
    if count is None:
        # 💡 updates-available が無い／読めない環境は apt で数え、詳細に残す
        count, source = _apt_upgradable_count(timeout, cache_seconds)
        source += "（updates-available なし）"
    if count is None:
        return False, (f"更新件数を取得できません: {source}"
                       + reboot_detail), None
    detail = (f"更新可能 {count} 件（閾値 {threshold} 件、取得元 {source}）"
              + reboot_detail)
    ok = count <= threshold and not (reboot and fail_on_reboot)
    return ok, detail, float(count)


# 🌐 公開待ち受けポートの列挙
def _parse_proc_address(text: str, is_v6: bool) -> Any:
    raw = bytes.fromhex(text)
    if is_v6:
        # 💡 IPv6 は 4 バイト単位でリトルエンディアン格納
        raw = b"".join(raw[i:i + 4][::-1] for i in range(0, 16, 4))
        return ipaddress.IPv6Address(raw)
    return ipaddress.IPv4Address(raw[::-1])


def _is_public_address(addr: Any) -> bool:
    mapped = getattr(addr, "ipv4_mapped", None)
    if mapped is not None:
        addr = mapped
    return bool(addr.is_unspecified or addr.is_global)


def _public_listeners() -> list[tuple[str, Any, int]]:
    listeners: list[tuple[str, Any, int]] = []
    for name in ("tcp", "tcp6", "udp", "udp6"):
        try:
            lines = (_PROC_NET_DIR / name).read_text().splitlines()[1:]
        except OSError:
            continue
        is_tcp = name.startswith("tcp")
        for line in lines:
            parts = line.split()
            if len(parts) < 4:
                continue
            # 💡 TCP は LISTEN(0A)、UDP は未接続(07) のみ待ち受けとみなす
            if parts[3] != ("0A" if is_tcp else "07"):
                continue
            try:
                addr_text, port_text = parts[1].rsplit(":", 1)
                addr = _parse_proc_address(addr_text, name.endswith("6"))
                port = int(port_text, 16)
            except ValueError:
                continue
            if _is_public_address(addr):
                listeners.append((name, addr, port))
    return listeners


def check_public_ports(check: dict[str, Any]) -> Result:
    allowed = {int(p) for p in check.get("allowed_ports", [])}
    unexpected = sorted(
        {(proto, str(addr), port) for proto, addr, port in _public_listeners()
         if port not in allowed},
        key=lambda item: (item[2], item[0], item[1]))
    if not unexpected:
        return True, (f"公開待ち受けは許可ポートのみです"
                      f"（許可 {sorted(allowed)}）"), 0.0
    listed = ", ".join(f"{proto} {addr}:{port}"
                       for proto, addr, port in unexpected)
    return False, f"許可外の公開待ち受けがあります: {listed}", \
        float(len(unexpected))


# 📌 ディスパッチ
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
    "apt_updates": check_apt_updates,
    "public_ports": check_public_ports,
}


def run_check(check: dict[str, Any]) -> Result:
    func = _DISPATCH[check["type"]]
    try:
        return func(check)
    except Exception as exc:
        return False, f"チェック内部エラー: {exc.__class__.__name__}", None
