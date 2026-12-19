# ------------------
# 状態とイベント履歴
# ------------------
"""state.json の原子書込と events.jsonl への追記、読み出しを行う。
ServerPortal はこの 2 ファイルを読むだけで連携できる（任意連携）。
実行排他ロック、イベントローテーション、破損状態の退避を含む。"""

from __future__ import annotations

import fcntl
import json
import os
import tempfile
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from . import __version__


class AlreadyRunningError(RuntimeError):
    """別の ServerGuard が実行中。"""


def now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def state_path(state_dir: str | Path) -> Path:
    return Path(state_dir) / "state.json"


def events_path(state_dir: str | Path) -> Path:
    return Path(state_dir) / "events.jsonl"


# ------------------
# 実行排他ロック
# ------------------
@contextmanager
def run_lock(state_dir: str | Path) -> Iterator[None]:
    """timer の重なり実行を防ぐ。取得できない場合は例外。"""
    directory = Path(state_dir)
    directory.mkdir(parents=True, exist_ok=True)
    lock_file = directory / "run.lock"
    with lock_file.open("a+") as fh:
        try:
            fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise AlreadyRunningError(
                "別の ServerGuard が実行中です（重なり実行を防ぎました）"
            ) from exc
        try:
            yield
        finally:
            fcntl.flock(fh.fileno(), fcntl.LOCK_UN)


# ------------------
# 状態の読み書き
# ------------------
def load_state(state_dir: str | Path,
               recover: bool = False) -> dict[str, Any]:
    path = state_path(state_dir)
    empty = {"version": 1, "updated_at": None, "checks": {}}
    if not path.is_file():
        return dict(empty)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict) and isinstance(data.get("checks"), dict):
            return data
        raise ValueError("unexpected state shape")
    except (OSError, ValueError):
        if recover:
            # ------------------
            # 破損ファイルを退避してから初期化
            # ------------------
            stamp = datetime.now().strftime("%Y%m%d%H%M%S")
            quarantine = path.with_name(f"state.json.corrupt-{stamp}")
            try:
                os.replace(path, quarantine)
                empty["recovered_from"] = quarantine.name
            except OSError:
                pass
        return dict(empty)


def save_state(state_dir: str | Path, state: dict[str, Any]) -> None:
    directory = Path(state_dir)
    directory.mkdir(parents=True, exist_ok=True)
    state["updated_at"] = now_iso()
    # ------------------
    # Portal の概要表示用（旧 Portal は無視する）
    # ------------------
    state["guard_version"] = __version__
    fd, tmp_name = tempfile.mkstemp(dir=str(directory), suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(state, fh, ensure_ascii=False, indent=2, sort_keys=True)
            fh.write("\n")
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_name, state_path(directory))
    except BaseException:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


# ------------------
# イベント履歴
# ------------------
def _rotate_events(directory: Path, max_bytes: int, keep: int) -> None:
    if max_bytes <= 0:
        return
    current = events_path(directory)
    try:
        if not current.is_file() or current.stat().st_size < max_bytes:
            return
    except OSError:
        return
    if keep <= 0:
        try:
            current.unlink()
        except OSError:
            pass
        return
    for index in range(keep, 0, -1):
        source = current if index == 1 else directory / f"events.jsonl.{index - 1}"
        target = directory / f"events.jsonl.{index}"
        try:
            if source.is_file():
                os.replace(source, target)
        except OSError:
            pass


def append_event(state_dir: str | Path, event: dict[str, Any],
                 max_bytes: int = 5_000_000, keep: int = 3) -> None:
    directory = Path(state_dir)
    directory.mkdir(parents=True, exist_ok=True)
    _rotate_events(directory, max_bytes, keep)
    record = {"time": now_iso(), **event}
    with events_path(directory).open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False) + "\n")


def _read_tail_lines(path: Path, max_bytes: int = 1_048_576) -> list[str]:
    try:
        with path.open("rb") as fh:
            fh.seek(0, os.SEEK_END)
            size = fh.tell()
            fh.seek(max(0, size - max_bytes))
            return fh.read().decode("utf-8", "replace").splitlines()
    except OSError:
        return []


def load_events(state_dir: str | Path, limit: int = 50) -> list[dict[str, Any]]:
    if limit <= 0:
        return []
    directory = Path(state_dir)
    lines = _read_tail_lines(events_path(directory))
    index = 1
    # ------------------
    # 足りなければ退避世代もさかのぼる
    # ------------------
    while len(lines) < limit and index <= 30:
        rotated = directory / f"events.jsonl.{index}"
        if not rotated.is_file():
            break
        lines = _read_tail_lines(rotated) + lines
        index += 1
    events: list[dict[str, Any]] = []
    for line in lines[-limit:]:
        try:
            item = json.loads(line)
        except ValueError:
            continue
        if isinstance(item, dict):
            events.append(item)
    return events
