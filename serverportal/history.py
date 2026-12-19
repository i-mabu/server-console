# ------------------
# 履歴サンプリング（SQLite）
# ------------------
"""定期サンプリングした指標を SQLite に保存し、グラフ用に返す。
標準ライブラリ sqlite3 のみを使う。"""

from __future__ import annotations

import sqlite3
import sys
import threading
import time
from pathlib import Path
from typing import Any

from .metrics import CpuSampler, collect_metrics


class HistoryStore:
    def __init__(self, db_path: str) -> None:
        self._path = db_path
        self._lock = threading.Lock()
        parent = Path(db_path).parent
        if str(parent):
            parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            conn.execute(
                "CREATE TABLE IF NOT EXISTS samples ("
                "ts INTEGER PRIMARY KEY, cpu REAL, memory REAL, "
                "swap REAL, disk REAL, load1 REAL)")

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self._path, timeout=10)

    def record(self, metrics: dict[str, Any]) -> None:
        disk = metrics.get("disk") or {}
        load = metrics.get("load") or [None]
        row = (
            int(metrics.get("time") or time.time()),
            metrics.get("cpu_percent"),
            (metrics.get("memory") or {}).get("percent"),
            (metrics.get("swap") or {}).get("percent"),
            disk.get("percent"),
            load[0] if load else None,
        )
        with self._lock, self._connect() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO samples "
                "(ts, cpu, memory, swap, disk, load1) "
                "VALUES (?, ?, ?, ?, ?, ?)", row)

    def prune(self, retention_days: float) -> int:
        cutoff = int(time.time() - retention_days * 86400)
        with self._lock, self._connect() as conn:
            cur = conn.execute(
                "DELETE FROM samples WHERE ts < ?", (cutoff,))
            return cur.rowcount

    def query(self, hours: float = 24) -> list[dict[str, Any]]:
        since = int(time.time() - max(hours, 0.01) * 3600)
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT ts, cpu, memory, swap, disk, load1 FROM samples "
                "WHERE ts >= ? ORDER BY ts ASC",
                (since,)).fetchall()
        # ------------------
        # 多すぎる場合は全体から間引く（古い側だけ残さない）
        # ------------------
        max_points = 1000
        if len(rows) > max_points:
            step = (len(rows) + max_points - 1) // max_points
            picked = rows[::step]
            if picked[-1] is not rows[-1]:
                picked.append(rows[-1])
            rows = picked
        return [{"ts": r[0], "cpu": r[1], "memory": r[2], "swap": r[3],
                 "disk": r[4], "load1": r[5]} for r in rows]


# ------------------
# サンプリングスレッド
# ------------------
class Sampler(threading.Thread):
    def __init__(self, store: HistoryStore, cpu: CpuSampler,
                 interval_seconds: float, retention_days: float) -> None:
        super().__init__(daemon=True, name="serverportal-sampler")
        self._store = store
        self._cpu = cpu
        self._interval = max(5.0, float(interval_seconds))
        self._retention = float(retention_days)
        self._stop_event = threading.Event()
        self._last_prune = 0.0
        self._error_reported = False

    def stop(self) -> None:
        self._stop_event.set()

    def run(self) -> None:
        while not self._stop_event.is_set():
            try:
                self._store.record(collect_metrics(self._cpu))
                if time.time() - self._last_prune >= 3600:
                    self._store.prune(self._retention)
                    self._last_prune = time.time()
                self._error_reported = False
            except Exception as exc:
                if not self._error_reported:
                    print("履歴サンプリングに失敗しました: "
                          f"{exc.__class__.__name__}", file=sys.stderr,
                          flush=True)
                    self._error_reported = True
            self._stop_event.wait(self._interval)
