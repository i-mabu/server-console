# 📌 ターミナルセッション管理
"""pty 上でシェルを起動し、ポーリング方式で入出力を仲介する。

🚃 出力は累計バイト位置（since）で読み進める方式で、保持上限
（scrollback_bytes）を超えた古い出力は捨てる。捨てられた範囲を
since が指す場合は truncated=True で保持分の先頭から返す。
max_sessions は生存中セッション数に対する所有者ごとの上限で、
終了済みセッションは終了コード確認のため一定数だけ保持する。
アイドル判定は入力（write）を基準とし、出力ポーリングでは
延命しない。idle_timeout_seconds / max_lifetime_seconds が
0 以下ならその制限は無効。入力内容はログに出さない。
終了時はシェルのプロセスグループだけでなく、同一セッション
内のバックグラウンドジョブ等も捕捉して終了させる。
"""

from __future__ import annotations

import base64
import fcntl
import math
import os
import pty
import secrets
import select
import signal
import struct
import subprocess
import termios
import threading
import time
from typing import Any

# 🧩 定数
_MIN_COLS = 10
_MAX_COLS = 500
_MIN_ROWS = 5
_MAX_ROWS = 200
_DEFAULT_COLS = 80
_DEFAULT_ROWS = 24
_TERM_GRACE_SECONDS = 1.0
_WRITE_TIMEOUT_SECONDS = 5.0
_MAX_WRITE_BYTES = 256 * 1024
_READ_CHUNK_BYTES = 64 * 1024
_MAX_SCROLLBACK_BYTES = 64 * 1024 * 1024
_EXITED_KEEP_MIN = 4
_DRAIN_WAIT_SECONDS = 0.25


# ⚠️ エラー
class TerminalError(Exception):
    """ターミナル操作のエラー。status は HTTP ステータス相当。"""

    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = int(status)
        self.message = message


# ⚙️ 制御端末の設定（子プロセス側）
# 📌 start_new_session 直後の子で stdin（pty slave）を制御端末に
# する。これがないとジョブ制御が無効になり Ctrl-C 等の
# シグナル文字も効かない。スレッド存在下の preexec_fn は
# 原則危険なため、ここでは事前に読み込み済みモジュールの
# ioctl システムコール1回だけに限定する。失敗しても
# 制御端末なしでシェル起動自体は続行する。
def _set_controlling_terminal() -> None:
    try:
        fcntl.ioctl(0, termios.TIOCSCTTY, 0)
    except OSError:
        pass


# ⚙️ 設定値の正規化ヘルパー
def _cfg_int(cfg: dict[str, Any], key: str, default: int) -> int:
    value = cfg.get(key, default)
    if isinstance(value, bool) or not isinstance(value, (int, float)) \
            or not math.isfinite(value):
        raise TerminalError(500, f"terminal 設定が不正です: {key}")
    return int(value)


def _cfg_float(cfg: dict[str, Any], key: str, default: float) -> float:
    value = cfg.get(key, default)
    if isinstance(value, bool) or not isinstance(value, (int, float)) \
            or not math.isfinite(value):
        raise TerminalError(500, f"terminal 設定が不正です: {key}")
    return float(value)


def _clamp_dimension(value: Any, default: int,
                     low: int, high: int) -> int:
    if value is None:
        return default
    if isinstance(value, bool) or not isinstance(value, (int, float)) \
            or not math.isfinite(value):
        raise TerminalError(400, "cols / rows は数値にしてください")
    return max(low, min(high, int(value)))


# 🔄 セッション内部状態
class _Session:
    """1つの pty セッション。buffer は保持中の出力末尾部分。"""

    def __init__(self, session_id: str, owner: str,
                 proc: subprocess.Popen, master_fd: int,
                 cols: int, rows: int) -> None:
        self.id = session_id
        self.owner = owner
        self.proc = proc
        self.master_fd = master_fd
        self.cols = cols
        self.rows = rows
        self.created_at = time.time()
        self.created_mono = time.monotonic()
        self.last_activity_mono = self.created_mono
        self.buffer = bytearray()
        self.total_bytes = 0
        self.exit_code: int | None = None
        self.removed = False
        self.master_closed = False
        self.drain_waited = False
        self.lock = threading.Lock()
        self.io_lock = threading.Lock()
        self.terminate_lock = threading.Lock()
        self.reader_stop = threading.Event()
        self.reader_done = threading.Event()
        self.reader_thread: threading.Thread | None = None


# 📌 ターミナルマネージャ
class TerminalManager:
    """所有者ごとに上限を持つ pty セッション群を管理する。"""

    def __init__(self, cfg: dict) -> None:
        cfg = cfg if isinstance(cfg, dict) else {}
        self._enabled = bool(cfg.get("enabled", False))
        self._shell = str(cfg.get("shell", "/bin/sh") or "/bin/sh")
        shell_args = cfg.get("shell_args", [])
        if not isinstance(shell_args, (list, tuple)) or not all(
                isinstance(x, str) for x in shell_args):
            raise TerminalError(
                500, "terminal 設定が不正です: shell_args")
        self._shell_args = list(shell_args)
        self._cwd = str(cfg.get("cwd", "") or "")
        # 🔐 Portal の秘密値（API トークン等）を継承させない
        exclude = cfg.get("env_exclude", [])
        self._env_exclude = [str(x) for x in exclude] \
            if isinstance(exclude, (list, tuple)) else []
        self._max_sessions = max(0, _cfg_int(cfg, "max_sessions", 2))
        self._idle_timeout = max(
            0.0, _cfg_float(cfg, "idle_timeout_seconds", 900.0))
        self._max_lifetime = max(
            0.0, _cfg_float(cfg, "max_lifetime_seconds", 14400.0))
        self._scrollback = max(0, min(
            _MAX_SCROLLBACK_BYTES,
            _cfg_int(cfg, "scrollback_bytes", 256 * 1024)))
        self._sessions: dict[str, _Session] = {}
        self._lock = threading.Lock()
        self._shutdown = False
        self._reaper_thread: threading.Thread | None = None
        self._reaper_stop = threading.Event()
        timeouts = [t for t in (self._idle_timeout, self._max_lifetime)
                    if t > 0]
        self._reaper_interval = (
            max(0.05, min(1.0, min(timeouts) / 4)) if timeouts else 1.0)

    @property
    def enabled(self) -> bool:
        return self._enabled

    # 📌 セッション生成
    def create(self, owner: str, cols: int, rows: int) -> dict:
        self._validate_owner(owner)
        if not self._enabled:
            raise TerminalError(403, "ターミナル機能は無効です")
        cols = _clamp_dimension(cols, _DEFAULT_COLS,
                                _MIN_COLS, _MAX_COLS)
        rows = _clamp_dimension(rows, _DEFAULT_ROWS,
                                _MIN_ROWS, _MAX_ROWS)
        self._expire(owner=owner)
        if not os.path.isabs(self._shell) \
                or not os.access(self._shell, os.X_OK) \
                or not os.path.isfile(self._shell):
            raise TerminalError(
                500, "terminal.shell が実行可能な絶対パスではありません")
        if self._cwd and not os.path.isdir(self._cwd):
            raise TerminalError(
                500, "terminal.cwd が存在するディレクトリではありません")
        env = dict(os.environ)
        for name in self._env_exclude:
            env.pop(name, None)
        env["TERM"] = "xterm-256color"
        env["SHELL"] = self._shell
        env["COLUMNS"] = str(cols)
        env["LINES"] = str(rows)
        purge: list[_Session] = []
        with self._lock:
            if self._shutdown:
                raise TerminalError(503, "ターミナルは終了処理中です")
            alive = sum(
                1 for s in self._sessions.values()
                if s.owner == owner and self._refresh_alive(s))
            if alive >= self._max_sessions:
                raise TerminalError(
                    429, "ターミナルセッション数の上限に達しています")
            session = self._spawn_locked(owner, cols, rows, env)
            purge = self._collect_excess_exited_locked(owner)
        if purge:
            self._terminate_many(purge)
        return self._session_info(session)

    def _spawn_locked(self, owner: str, cols: int, rows: int,
                      env: dict[str, str]) -> _Session:
        # 📌 呼び出し側が self._lock を保持している前提
        try:
            master_fd, slave_fd = pty.openpty()
        except OSError as exc:
            raise TerminalError(
                500, "pty を作成できませんでした") from exc
        try:
            fcntl.ioctl(master_fd, termios.TIOCSWINSZ,
                        struct.pack("HHHH", rows, cols, 0, 0))
            os.set_blocking(master_fd, False)
            proc = subprocess.Popen(
                [self._shell, *self._shell_args],
                stdin=slave_fd, stdout=slave_fd, stderr=slave_fd,
                cwd=self._cwd or None, env=env,
                start_new_session=True, close_fds=True,
                preexec_fn=_set_controlling_terminal)
        except OSError as exc:
            os.close(master_fd)
            raise TerminalError(
                500, "シェルを起動できませんでした: "
                f"{exc.strerror or exc}") from exc
        finally:
            os.close(slave_fd)
        session_id = secrets.token_urlsafe(24)
        while session_id in self._sessions:
            session_id = secrets.token_urlsafe(24)
        session = _Session(session_id, owner, proc, master_fd,
                           cols, rows)
        self._sessions[session_id] = session
        reader = threading.Thread(
            target=self._reader_loop, args=(session,),
            name=f"serverportal-terminal-{session_id[:8]}",
            daemon=True)
        session.reader_thread = reader
        try:
            reader.start()
        except RuntimeError as exc:
            del self._sessions[session_id]
            session.removed = True
            session.reader_done.set()
            self._terminate_many([session])
            raise TerminalError(
                500, "リーダースレッドを開始できませんでした") from exc
        self._ensure_reaper_locked()
        return session

    # 📌 出力取得
    def output(self, owner: str, session_id: str,
               since: int) -> dict:
        session = self._get(owner, session_id)
        if isinstance(since, bool) \
                or not isinstance(since, (int, float)) \
                or not math.isfinite(since):
            raise TerminalError(400, "since は数値にしてください")
        since = max(0, int(since))
        self._expire(session=session)
        alive = self._refresh_alive(session)
        if not alive and not session.reader_done.is_set() \
                and not session.drain_waited:
            # 🧹 終了直後の最終出力を取りこぼさないよう待つ
            session.drain_waited = True
            session.reader_done.wait(_DRAIN_WAIT_SECONDS)
            alive = self._refresh_alive(session)
        with session.lock:
            start = session.total_bytes - len(session.buffer)
            truncated = since < start
            begin = max(since, start)
            data = bytes(session.buffer[begin - start:])
            total = session.total_bytes
            exit_code = session.exit_code
        info = self._session_info(session)
        return {
            "data_b64": base64.b64encode(data).decode("ascii"),
            "next": total,
            "alive": alive,
            "exit_code": exit_code,
            "truncated": truncated,
            "idle_remaining_seconds":
                info["idle_remaining_seconds"],
            "lifetime_remaining_seconds":
                info["lifetime_remaining_seconds"],
        }

    # 📌 セッション一覧（再接続用、自分の分だけ）
    def list_sessions(self, owner: str) -> list[dict]:
        self._validate_owner(owner)
        if not self._enabled:
            raise TerminalError(403, "ターミナル機能は無効です")
        self._expire(owner=owner)
        with self._lock:
            sessions = [s for s in self._sessions.values()
                        if s.owner == owner]
        sessions.sort(key=lambda s: s.created_mono)
        return [self._session_info(s) for s in sessions]

    # 📌 セッション情報（残り時間つき）
    def _session_info(self, session: _Session) -> dict:
        now = time.monotonic()
        with session.lock:
            last_activity = session.last_activity_mono
            total = session.total_bytes
        idle_remaining = None
        if self._idle_timeout > 0:
            idle_remaining = max(
                0, int(self._idle_timeout - (now - last_activity)))
        lifetime_remaining = None
        if self._max_lifetime > 0:
            lifetime_remaining = max(
                0, int(self._max_lifetime
                       - (now - session.created_mono)))
        return {
            "id": session.id,
            "cols": session.cols,
            "rows": session.rows,
            "created_at": session.created_at,
            "alive": self._refresh_alive(session),
            "exit_code": session.exit_code,
            "total_bytes": total,
            "idle_remaining_seconds": idle_remaining,
            "lifetime_remaining_seconds": lifetime_remaining,
        }

    # 📌 再接続確認（存在と所有者の検証）
    def attach(self, owner: str, session_id: str) -> dict:
        session = self._get(owner, session_id)
        self._expire(session=session)
        return self._session_info(session)

    # 📨 入力送信
    def write(self, owner: str, session_id: str, data: bytes) -> None:
        session = self._get(owner, session_id)
        if not isinstance(data, (bytes, bytearray, memoryview)):
            raise TerminalError(400, "入力はバイト列にしてください")
        payload = bytes(data)
        if len(payload) > _MAX_WRITE_BYTES:
            raise TerminalError(413, "入力が大きすぎます")
        self._expire(session=session)
        with session.lock:
            session.last_activity_mono = time.monotonic()
        with session.io_lock:
            if session.removed or session.master_closed \
                    or not self._refresh_alive(session):
                raise TerminalError(
                    409, "セッションは終了しています")
            deadline = time.monotonic() + _WRITE_TIMEOUT_SECONDS
            offset = 0
            while offset < len(payload):
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise TerminalError(
                        503, "入力の送信が滞留しています")
                try:
                    _r, writable, _x = select.select(
                        [], [session.master_fd], [], remaining)
                except (OSError, ValueError) as exc:
                    raise TerminalError(
                        409, "セッションは終了しています") from exc
                if not writable:
                    continue
                try:
                    written = os.write(
                        session.master_fd, payload[offset:])
                except BlockingIOError:
                    continue
                except OSError as exc:
                    raise TerminalError(
                        409, "セッションは終了しています") from exc
                if written <= 0:
                    raise TerminalError(
                        409, "セッションは終了しています")
                offset += written
        with session.lock:
            session.last_activity_mono = time.monotonic()

    # 📌 サイズ変更
    def resize(self, owner: str, session_id: str,
               cols: int, rows: int) -> None:
        session = self._get(owner, session_id)
        cols = _clamp_dimension(cols, _DEFAULT_COLS,
                                _MIN_COLS, _MAX_COLS)
        rows = _clamp_dimension(rows, _DEFAULT_ROWS,
                                _MIN_ROWS, _MAX_ROWS)
        self._expire(session=session)
        with session.io_lock:
            if session.removed or session.master_closed \
                    or not self._refresh_alive(session):
                raise TerminalError(
                    409, "セッションは終了しています")
            try:
                fcntl.ioctl(session.master_fd, termios.TIOCSWINSZ,
                            struct.pack("HHHH", rows, cols, 0, 0))
            except OSError as exc:
                raise TerminalError(
                    409, "セッションは終了しています") from exc
            with session.lock:
                session.cols = cols
                session.rows = rows
        self._signal_group(session, signal.SIGWINCH)

    # 🧹 セッション終了
    def close(self, owner: str, session_id: str) -> bool:
        self._validate_owner(owner)
        if not isinstance(session_id, str):
            return False
        with self._lock:
            session = self._sessions.get(session_id)
            if session is None or session.owner != owner:
                return False
            del self._sessions[session_id]
            session.removed = True
        self._terminate_many([session])
        return True

    def close_owner(self, owner: str) -> int:
        self._validate_owner(owner)
        with self._lock:
            targets = [s for s in self._sessions.values()
                       if s.owner == owner]
            for session in targets:
                del self._sessions[session.id]
                session.removed = True
        self._terminate_many(targets)
        return len(targets)

    def shutdown(self) -> None:
        with self._lock:
            self._shutdown = True
            self._reaper_stop.set()
            targets = list(self._sessions.values())
            self._sessions.clear()
            for session in targets:
                session.removed = True
            reaper = self._reaper_thread
        self._terminate_many(targets)
        if reaper is not None and reaper is not threading.current_thread():
            reaper.join(timeout=_TERM_GRACE_SECONDS + 5)

    def active_count(self, owner: str | None = None) -> int:
        if owner is not None:
            self._validate_owner(owner)
        self._expire(owner=owner)
        with self._lock:
            sessions = list(self._sessions.values())
        return sum(1 for s in sessions
                   if (owner is None or s.owner == owner)
                   and self._refresh_alive(s))

    # 🧪 内部ヘルパー: 参照と生存確認
    def _validate_owner(self, owner: Any) -> None:
        if not isinstance(owner, str) or not owner:
            raise TerminalError(400, "owner が必要です")

    def _get(self, owner: str, session_id: str) -> _Session:
        self._validate_owner(owner)
        session = None
        if isinstance(session_id, str):
            with self._lock:
                session = self._sessions.get(session_id)
        if session is None or session.owner != owner:
            # 📌 他所有者の存在有無を漏らさない
            raise TerminalError(404, "セッションが見つかりません")
        return session

    def _refresh_alive(self, session: _Session) -> bool:
        code = session.proc.poll()
        if code is not None:
            with session.lock:
                session.exit_code = code
            return False
        with session.lock:
            return session.exit_code is None

    def _is_expired(self, session: _Session, now: float) -> bool:
        with session.lock:
            last_activity = session.last_activity_mono
        if self._idle_timeout > 0 \
                and now - last_activity >= self._idle_timeout:
            return True
        if self._max_lifetime > 0 \
                and now - session.created_mono >= self._max_lifetime:
            return True
        return False

    # 🕐 内部ヘルパー: 期限切れと保持上限
    def _expire(self, owner: str | None = None,
                session: _Session | None = None) -> None:
        if session is not None:
            candidates = [session]
        else:
            with self._lock:
                candidates = [s for s in self._sessions.values()
                              if owner is None or s.owner == owner]
        now = time.monotonic()
        expired = [s for s in candidates
                   if self._refresh_alive(s)
                   and self._is_expired(s, now)]
        if expired:
            self._terminate_many(expired)

    def _collect_excess_exited_locked(
            self, owner: str | None) -> list[_Session]:
        # 📌 呼び出し側が self._lock を保持している前提
        keep = max(_EXITED_KEEP_MIN, self._max_sessions)
        by_owner: dict[str, list[_Session]] = {}
        for session in self._sessions.values():
            if owner is not None and session.owner != owner:
                continue
            if not self._refresh_alive(session):
                by_owner.setdefault(session.owner, []).append(session)
        excess: list[_Session] = []
        for exited in by_owner.values():
            exited.sort(key=lambda s: s.created_mono)
            for session in exited[:-keep] if len(exited) > keep else []:
                del self._sessions[session.id]
                session.removed = True
                excess.append(session)
        return excess

    # 📌 内部ヘルパー: 関連プロセスの捕捉
    # 📌 ジョブ制御下のバックグラウンドジョブはシェルとは別
    # プロセスグループになるため、killpg だけでは残る。
    # 同一セッション（sid = シェル pid）のプロセスと、シェル
    # 配下の子孫を /proc から捕捉する。pid 再利用による誤爆を
    # 避けるため開始時刻も記録して照合する。setsid で完全に
    # 切り離されたプロセスは追跡できない。
    @staticmethod
    def _read_proc_stat(pid: int) -> tuple[str, int, int, int] | None:
        try:
            with open(f"/proc/{pid}/stat", encoding="ascii") as fh:
                data = fh.read()
        except OSError:
            return None
        fields = data[data.rfind(")") + 2:].split()
        try:
            return (fields[0], int(fields[1]), int(fields[3]),
                    int(fields[19]))
        except (IndexError, ValueError):
            return None

    def _collect_related_pids(self, root_pid: int) -> dict[int, int]:
        try:
            entries = os.listdir("/proc")
        except OSError:
            return {}
        infos: dict[int, tuple[str, int, int, int]] = {}
        for entry in entries:
            if entry.isdigit():
                info = self._read_proc_stat(int(entry))
                if info is not None:
                    infos[int(entry)] = info
        related = {pid: info[3] for pid, info in infos.items()
                   if pid == root_pid or info[2] == root_pid}
        children: dict[int, list[int]] = {}
        for pid, info in infos.items():
            children.setdefault(info[1], []).append(pid)
        stack = [root_pid]
        while stack:
            for child in children.get(stack.pop(), []):
                if child not in related and child in infos:
                    related[child] = infos[child][3]
                    stack.append(child)
        related.pop(os.getpid(), None)
        return related

    def _pid_still_alive(self, pid: int, starttime: int) -> bool:
        info = self._read_proc_stat(pid)
        return info is not None and info[3] == starttime \
            and info[0] != "Z"

    def _signal_pids(self, captured: dict[int, int], sig: int) -> None:
        for pid, starttime in captured.items():
            if self._pid_still_alive(pid, starttime):
                try:
                    os.kill(pid, sig)
                except OSError:
                    pass

    # 🔧 内部ヘルパー: 終了処理
    def _signal_group(self, session: _Session, sig: int) -> None:
        try:
            os.killpg(session.proc.pid, sig)
        except (ProcessLookupError, PermissionError, OSError):
            try:
                if session.proc.poll() is None:
                    session.proc.send_signal(sig)
            except (ProcessLookupError, OSError):
                pass

    def _terminate_many(self, sessions: list[_Session]) -> None:
        if not sessions:
            return
        ordered = sorted(sessions, key=lambda s: s.id)
        for session in ordered:
            session.terminate_lock.acquire()
        try:
            captured = {s.id: self._collect_related_pids(s.proc.pid)
                        for s in ordered}
            for session in ordered:
                self._signal_group(session, signal.SIGTERM)
                self._signal_pids(captured[session.id], signal.SIGTERM)
            # 🧹 猶予内は全プロセス終了と出力EOFを待つ
            deadline = time.monotonic() + _TERM_GRACE_SECONDS
            while time.monotonic() < deadline:
                if all(not self._refresh_alive(s)
                       and s.reader_done.is_set()
                       and not any(
                           self._pid_still_alive(pid, start)
                           for pid, start in captured[s.id].items())
                       for s in ordered):
                    break
                time.sleep(0.02)
            for session in ordered:
                # 📌 猶予中に増えた関連プロセスも捕捉し直す
                captured[session.id].update(
                    self._collect_related_pids(session.proc.pid))
                self._signal_pids(captured[session.id], signal.SIGKILL)
                if self._refresh_alive(session) \
                        or not session.reader_done.is_set():
                    self._signal_group(session, signal.SIGKILL)
            for session in ordered:
                if session.proc.poll() is None:
                    try:
                        session.proc.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        # 📌 SIGKILL 後は回収まで待つ
                        session.proc.wait()
                self._refresh_alive(session)
            # 🧪 捕捉したプロセスの消滅を確認する
            deadline = time.monotonic() + 2.0
            while time.monotonic() < deadline and any(
                    self._pid_still_alive(pid, start)
                    for s in ordered
                    for pid, start in captured[s.id].items()):
                time.sleep(0.02)
            for session in ordered:
                session.reader_stop.set()
            join_deadline = time.monotonic() + 2.0
            for session in ordered:
                reader = session.reader_thread
                if reader is not None and reader.is_alive() \
                        and reader is not threading.current_thread():
                    reader.join(timeout=max(
                        0.0, join_deadline - time.monotonic()))
            for session in ordered:
                self._close_master(session)
        finally:
            for session in reversed(ordered):
                session.terminate_lock.release()

    def _close_master(self, session: _Session) -> None:
        with session.io_lock:
            if session.master_closed:
                return
            session.master_closed = True
            try:
                os.close(session.master_fd)
            except OSError:
                pass

    # 📌 リーダースレッド
    def _reader_loop(self, session: _Session) -> None:
        try:
            while not session.reader_stop.is_set():
                try:
                    readable, _w, _x = select.select(
                        [session.master_fd], [], [], 0.1)
                except (OSError, ValueError):
                    break
                if not readable:
                    continue
                if not self._read_once(session):
                    break
            if session.reader_stop.is_set():
                self._drain(session)
        finally:
            self._refresh_alive(session)
            self._close_master(session)
            session.reader_done.set()

    def _read_once(self, session: _Session) -> bool:
        try:
            data = os.read(session.master_fd, _READ_CHUNK_BYTES)
        except BlockingIOError:
            return True
        except OSError:
            return False
        if not data:
            return False
        with session.lock:
            session.buffer.extend(data)
            session.total_bytes += len(data)
            excess = len(session.buffer) - self._scrollback
            if excess > 0:
                del session.buffer[:excess]
        return True

    def _drain(self, session: _Session) -> None:
        # 🧹 終了指示時点の未読出力を上限付きで拾う
        for _ in range(32):
            try:
                readable, _w, _x = select.select(
                    [session.master_fd], [], [], 0)
            except (OSError, ValueError):
                return
            if not readable or not self._read_once(session):
                return

    # 📌 リーパースレッド
    def _ensure_reaper_locked(self) -> None:
        # 📌 呼び出し側が self._lock を保持している前提
        if self._reaper_thread is not None:
            return
        reaper = threading.Thread(
            target=self._reaper_loop,
            name="serverportal-terminal-reaper", daemon=True)
        self._reaper_thread = reaper
        reaper.start()

    def _reaper_loop(self) -> None:
        while not self._reaper_stop.wait(self._reaper_interval):
            try:
                self._expire()
                with self._lock:
                    purge = self._collect_excess_exited_locked(None)
                if purge:
                    self._terminate_many(purge)
            except Exception:
                # ⚠️ 個別の失敗で監視自体を止めない
                continue
