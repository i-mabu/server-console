# ------------------
# サーバー電源コマンド（再起動・シャットダウン）
# ------------------
"""systemd の ``shutdown`` コマンドを argv 実行（shell 不使用）して
再起動・シャットダウンの予約とキャンセルを行う。既定無効の明示
opt-in で、シャットダウンはさらに ``allow_shutdown`` で分離する。
サスペンド／ハイバネートは VPS では復帰不能の恐れがあるため
実装しない。"""

from __future__ import annotations

import re
import shutil
import socket
import subprocess
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

# ------------------
# runner の型（テストでは差し替え可能）
# ------------------
# ------------------
# runner(argv, timeout) -> (終了コード, stdout, stderr) を返す
# 呼び出し可能オブジェクト。既定は subprocess.run による実行。
# テストでは偽コマンド／モックに差し替え、本物の電源操作はしない。
# ------------------
Runner = Callable[[list[str], float], tuple[int, str, str]]

# ------------------
# 定数
# ------------------
_DEFAULT_COMMAND = "shutdown"
_DEFAULT_SCHEDULED_PATH = "/run/systemd/shutdown/scheduled"
_DEFAULT_TIMEOUT_SECONDS = 15.0
_MESSAGE_MAX_CHARS = 200
_STDERR_SUMMARY_CHARS = 300
# ------------------
# 制御文字（改行・タブ含む）は理由メッセージから除去する
# ------------------
_CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]")
# ------------------
# stderr 要約に秘密を混ぜないためのマスク
# ------------------
_SECRET_TEXT_RE = re.compile(
    r"(?i)((?:--?)?[\w\-]*(?:password|passwd|token|secret"
    r"|api[-_]?key|auth)[\w\-]*(?:=|\s+))\S+")
# ------------------
# 予約ファイルの MODE 値と操作名の対応
# ------------------
_MODE_ACTIONS = {
    "reboot": "reboot",
    "poweroff": "shutdown",
    "halt": "shutdown",
    "kexec": "reboot",
}


# ------------------
# エラー型
# ------------------
class PowerError(Exception):
    """電源操作のエラー。status は HTTP ステータス相当の整数。"""

    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = int(status)
        self.message = message


# ------------------
# 理由メッセージの検証・整形
# ------------------
def sanitize_message(value: Any) -> str:
    """理由メッセージを検証して整形する。不正なら PowerError。

    制御文字は空白へ置き換え、連続空白を畳む。上限を超える場合は
    切り捨てずにエラーにする（意図しない文面で壁通知しないため）。
    """
    if value is None:
        return ""
    if not isinstance(value, str):
        raise PowerError(400, "理由は文字列にしてください")
    cleaned = _CONTROL_RE.sub(" ", value)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    if len(cleaned) > _MESSAGE_MAX_CHARS:
        raise PowerError(
            400, f"理由は {_MESSAGE_MAX_CHARS} 文字以内にしてください")
    return cleaned


# ------------------
# 遅延（分）の検証
# ------------------
def validate_delay(value: Any, max_delay_minutes: int) -> int:
    """遅延分を検証する。0 は即時。"""
    if isinstance(value, bool) or not isinstance(value, int):
        raise PowerError(400, "遅延は整数（分）にしてください")
    if not 0 <= value <= max_delay_minutes:
        raise PowerError(
            400,
            f"遅延は 0〜{max_delay_minutes} 分にしてください")
    return value


# ------------------
# shutdown argv の組み立て
# ------------------
def build_schedule_argv(command: str, action: str, delay_minutes: int,
                        message: str) -> list[str]:
    """予約用 argv を組み立てる。メッセージはオプション注入防止の
    ため接頭辞を付けて位置引数として渡す。"""
    if action not in ("reboot", "shutdown"):
        raise PowerError(400, "操作は reboot / shutdown のみです")
    flag = "-r" if action == "reboot" else "-P"
    when = "now" if delay_minutes == 0 else f"+{delay_minutes}"
    argv = [command, flag, when]
    if message:
        argv.append(f"ServerPortal: {message}")
    return argv


def build_cancel_argv(command: str, message: str) -> list[str]:
    argv = [command, "-c"]
    if message:
        argv.append(f"ServerPortal: {message}")
    return argv


# ------------------
# 予約ファイル（systemd）の解析
# ------------------
def parse_scheduled(text: str) -> dict[str, Any] | None:
    """``/run/systemd/shutdown/scheduled`` の内容を解析する。

    形式は ``USEC=<epochマイクロ秒>`` / ``WARN_WALL=1`` /
    ``MODE=reboot|poweroff|...`` の key=value 行。解析できなければ
    None を返す。
    """
    values: dict[str, str] = {}
    for line in text.splitlines():
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip()
    usec_text = values.get("USEC", "")
    if not usec_text.isdigit():
        return None
    at_epoch = int(usec_text) / 1_000_000
    mode = values.get("MODE", "")
    return {
        "action": _MODE_ACTIONS.get(mode, mode or "unknown"),
        "mode": mode,
        "at_epoch": at_epoch,
        "at": datetime.fromtimestamp(at_epoch, timezone.utc)
        .astimezone().isoformat(timespec="seconds"),
        "message": "",
    }


# ------------------
# stderr 要約（秘密マスク付き）
# ------------------
def _summarize_stderr(text: str) -> str:
    cleaned = _SECRET_TEXT_RE.sub(r"\1***", (text or "").strip())
    cleaned = _CONTROL_RE.sub(" ", cleaned)
    return re.sub(r"\s+", " ", cleaned)[:_STDERR_SUMMARY_CHARS]


# ------------------
# 電源マネージャー
# ------------------
class PowerManager:
    """再起動・シャットダウンの予約／キャンセルと状態取得。

    操作はロックで直列化し、二重予約を防ぐ。予約状態は systemd の
    予約ファイルを正とし、読めない場合は自プロセスで予約した記録を
    補助として返す。
    """

    def __init__(self, cfg: dict[str, Any],
                 runner: Runner | None = None,
                 hostname: Callable[[], str] | None = None,
                 which: Callable[[str], str | None] | None = None,
                 now: Callable[[], float] | None = None) -> None:
        self._cfg = cfg or {}
        self._runner = runner or self._default_runner
        self._hostname = hostname or socket.gethostname
        self._which = which or shutil.which
        self._now = now or time.time
        self._lock = threading.Lock()
        self._last: dict[str, Any] | None = None

    # ------------------
    # 設定値
    # ------------------
    @property
    def enabled(self) -> bool:
        return bool(self._cfg.get("enabled"))

    @property
    def allow_shutdown(self) -> bool:
        return bool(self._cfg.get("allow_shutdown"))

    @property
    def command(self) -> str:
        return str(self._cfg.get("command") or _DEFAULT_COMMAND)

    @property
    def default_delay_minutes(self) -> int:
        return int(self._cfg.get("default_delay_minutes", 1))

    @property
    def max_delay_minutes(self) -> int:
        return int(self._cfg.get("max_delay_minutes", 1440))

    @property
    def scheduled_path(self) -> Path:
        return Path(str(self._cfg.get("scheduled_path")
                        or _DEFAULT_SCHEDULED_PATH))

    def hostname(self) -> str:
        return self._hostname()

    def command_present(self) -> bool:
        command = self.command
        if "/" in command:
            path = Path(command)
            return path.is_file() and bool(path.stat().st_mode & 0o111)
        return self._which(command) is not None

    # ------------------
    # 既定の実行器（argv 実行、shell 不使用）
    # ------------------
    @staticmethod
    def _default_runner(argv: list[str],
                        timeout: float) -> tuple[int, str, str]:
        try:
            proc = subprocess.run(argv, capture_output=True, text=True,
                                  timeout=timeout, check=False)
            return proc.returncode, proc.stdout or "", proc.stderr or ""
        except subprocess.TimeoutExpired:
            return 124, "", "コマンドがタイムアウトしました"
        except OSError as exc:
            return 127, "", str(exc)

    def _run(self, argv: list[str]) -> tuple[int, str, str]:
        timeout = float(self._cfg.get("timeout_seconds")
                        or _DEFAULT_TIMEOUT_SECONDS)
        return self._runner(argv, timeout)

    # ------------------
    # 予約状態の取得
    # ------------------
    def _scheduled_from_file(self) -> dict[str, Any]:
        """予約ファイルから状態を読む。

        ``known`` は「予約の有無を判定できたか」。ファイルが無く
        親ディレクトリも無い環境（systemd 以外等）では不明とする。
        """
        path = self.scheduled_path
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except FileNotFoundError:
            if path.parent.is_dir():
                return {"known": True, "scheduled": False}
            return {"known": False, "scheduled": False}
        except OSError:
            return {"known": False, "scheduled": False}
        parsed = parse_scheduled(text)
        if parsed is None:
            return {"known": False, "scheduled": False}
        if parsed["at_epoch"] <= self._now():
            # ------------------
            # 時刻を過ぎた予約は実行済みとみなす
            # ------------------
            return {"known": True, "scheduled": False}
        return {"known": True, "scheduled": True, **parsed}

    def status(self) -> dict[str, Any]:
        scheduled = self._scheduled_from_file()
        if not scheduled["known"] and self._last is not None:
            # ------------------
            # ファイルで判定できない環境では自記録を補助表示
            # ------------------
            if self._last["at_epoch"] > self._now():
                scheduled = {"known": False, "scheduled": True,
                             **self._last}
            else:
                scheduled = {"known": False, "scheduled": False}
        elif scheduled.get("scheduled") and self._last is not None \
                and not scheduled.get("message"):
            # ------------------
            # 自分で予約した理由を補う
            # ------------------
            scheduled = {**scheduled,
                         "message": self._last.get("message", "")}
        return {
            "enabled": self.enabled,
            "allow_shutdown": self.allow_shutdown,
            "hostname": self.hostname(),
            "default_delay_minutes": self.default_delay_minutes,
            "max_delay_minutes": self.max_delay_minutes,
            "command_present": self.command_present(),
            **scheduled,
        }

    # ------------------
    # ホスト名確認
    # ------------------
    def _require_hostname(self, confirm_hostname: Any) -> None:
        expected = self.hostname()
        provided = confirm_hostname.strip() \
            if isinstance(confirm_hostname, str) else ""
        if provided != expected:
            raise PowerError(
                400,
                f"確認のためホスト名「{expected}」を正確に入力してください")

    # ------------------
    # 予約（再起動／シャットダウン）
    # ------------------
    def schedule(self, action: str, delay_minutes: Any,
                 message: Any, confirm_hostname: Any,
                 replace: bool = False) -> dict[str, Any]:
        if action not in ("reboot", "shutdown"):
            raise PowerError(400, "操作は reboot / shutdown のみです")
        if action == "shutdown" and not self.allow_shutdown:
            raise PowerError(
                403,
                "シャットダウンは無効です"
                "（[power] allow_shutdown = true が必要です）")
        delay = validate_delay(delay_minutes, self.max_delay_minutes)
        reason = sanitize_message(message)
        self._require_hostname(confirm_hostname)
        with self._lock:
            current = self._scheduled_from_file()
            already = bool(current.get("scheduled")) or (
                not current["known"] and self._last is not None
                and self._last["at_epoch"] > self._now())
            if already and not replace:
                raise PowerError(
                    409,
                    "すでに電源操作が予約されています。"
                    "キャンセルするか、置き換えを確認してください")
            if already and replace:
                code, _out, err = self._run(
                    build_cancel_argv(self.command, ""))
                if code != 0:
                    raise PowerError(
                        502,
                        "既存予約のキャンセルに失敗しました: "
                        + (_summarize_stderr(err) or f"終了コード {code}"))
                self._last = None
            argv = build_schedule_argv(self.command, action, delay,
                                       reason)
            code, _out, err = self._run(argv)
            if code != 0:
                raise PowerError(
                    502,
                    "電源操作の予約に失敗しました: "
                    + (_summarize_stderr(err) or f"終了コード {code}"))
            at_epoch = self._now() + delay * 60
            self._last = {
                "action": action,
                "mode": "reboot" if action == "reboot" else "poweroff",
                "at_epoch": at_epoch,
                "at": datetime.fromtimestamp(at_epoch, timezone.utc)
                .astimezone().isoformat(timespec="seconds"),
                "message": reason,
            }
            return {
                "ok": True,
                "action": action,
                "delay_minutes": delay,
                "message": reason,
                "hostname": self.hostname(),
                "scheduled_at": self._last["at"],
                "replaced": bool(already and replace),
            }

    # ------------------
    # 予約のキャンセル
    # ------------------
    def cancel(self, message: Any = "") -> dict[str, Any]:
        reason = sanitize_message(message)
        with self._lock:
            code, _out, err = self._run(
                build_cancel_argv(self.command, reason))
            if code != 0:
                raise PowerError(
                    502,
                    "予約のキャンセルに失敗しました: "
                    + (_summarize_stderr(err) or f"終了コード {code}"))
            self._last = None
            return {"ok": True, "message": reason,
                    "hostname": self.hostname()}
