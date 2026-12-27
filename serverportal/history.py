# 🗄️ 履歴サンプリング（SQLite）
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

    def query(self, hours: float = 24,
              max_points: int = 240) -> list[dict[str, Any]]:
        """期間内のサンプルを最大 ``max_points`` 点で返す。

        点数が多い場合は時間バケットごとに平均化し、メモリ／
        スワップのピークが埋もれないよう memory_max / swap_max を
        併記する（集約しない場合も同名フィールドを持つ）。
        """
        since = int(time.time() - max(hours, 0.01) * 3600)
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT ts, cpu, memory, swap, disk, load1 FROM samples "
                "WHERE ts >= ? ORDER BY ts ASC",
                (since,)).fetchall()
        try:
            limit = max(1, int(max_points))
        except (TypeError, ValueError):
            limit = 240
        samples = [{"ts": r[0], "cpu": r[1], "memory": r[2],
                    "swap": r[3], "disk": r[4], "load1": r[5],
                    "memory_max": r[2], "swap_max": r[3]}
                   for r in rows]
        if len(samples) <= limit:
            return samples
        return _bucketize(samples, limit)


# 📊 バケット集約と統計
_FIELDS = ("cpu", "memory", "swap", "disk", "load1")


def _average(values: list[float]) -> float | None:
    if not values:
        return None
    return round(sum(values) / len(values), 2)


def _bucketize(samples: list[dict[str, Any]],
               max_points: int) -> list[dict[str, Any]]:
    first_ts = int(samples[0]["ts"])
    last_ts = int(samples[-1]["ts"])
    width = max(1.0, (last_ts - first_ts + 1) / max_points)
    buckets: dict[int, list[dict[str, Any]]] = {}
    for sample in samples:
        index = int((int(sample["ts"]) - first_ts) / width)
        index = min(index, max_points - 1)
        buckets.setdefault(index, []).append(sample)
    result: list[dict[str, Any]] = []
    for index in sorted(buckets):
        group = buckets[index]
        # 💡 時刻はバケット末尾のサンプル時刻（最新点を落とさない）
        entry: dict[str, Any] = {"ts": int(group[-1]["ts"])}
        for field in _FIELDS:
            entry[field] = _average(
                [float(s[field]) for s in group
                 if isinstance(s.get(field), (int, float))])
        for field, key in (("memory", "memory_max"),
                           ("swap", "swap_max")):
            values = [float(s[field]) for s in group
                      if isinstance(s.get(field), (int, float))]
            entry[key] = round(max(values), 2) if values else None
        result.append(entry)
    return result


def history_stats(
        samples: list[dict[str, Any]]) -> dict[str, Any]:
    """サンプル列の要約統計（平均・最大・スワップ増減・警告）。"""
    memory = [float(s["memory"]) for s in samples
              if isinstance(s.get("memory"), (int, float))]
    memory_max_values = [
        float(s.get("memory_max", s.get("memory")))
        for s in samples
        if isinstance(s.get("memory_max", s.get("memory")),
                      (int, float))]
    swap = [float(s["swap"]) for s in samples
            if isinstance(s.get("swap"), (int, float))]
    memory_avg = _average(memory)
    memory_max = (round(max(memory_max_values), 2)
                  if memory_max_values else None)
    swap_first = round(swap[0], 2) if swap else None
    swap_last = round(swap[-1], 2) if swap else None
    swap_delta = (round(swap_last - swap_first, 2)
                  if swap_first is not None
                  and swap_last is not None else None)
    return {
        "memory_avg": memory_avg,
        "memory_max": memory_max,
        "swap_first": swap_first,
        "swap_last": swap_last,
        "swap_delta": swap_delta,
        # ⚠️ 期間中のピークが 80% 以上なら警告
        "memory_warn": bool(memory_max is not None
                            and memory_max >= 80),
        # 💡 swap は zram 前提では通常使用でも 2 割前後まで増えるのが
        # 正常なため、現在値 40% 以上で 10pt 以上増えた場合か、
        # 30pt 以上の急増のときだけ警告する（Guard 閾値は 60%）
        "swap_rising": bool(swap_delta is not None
                            and swap_last is not None
                            and ((swap_delta >= 10 and swap_last >= 40)
                                 or swap_delta >= 30)),
    }


# 📌 サンプリングスレッド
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
