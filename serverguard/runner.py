# 🩺 監視実行と状態遷移
"""チェック実行、連続失敗カウント、障害確定、復旧検知、対処、通知を
1 回分まとめて行う。cron や systemd timer から定期実行する想定。
dry-run では状態・履歴・対処・通知のいずれも変更／実行しない。"""

from __future__ import annotations

import time
from typing import Any

from . import actions as action_mod
from . import checks as check_mod
from . import notify as notify_mod
from . import state as state_mod


def _safe_int(value: Any, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _safe_float(value: Any) -> float | None:
    try:
        return float(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def run_once(cfg: dict[str, Any], dry_run: bool = False) -> dict[str, Any]:
    if dry_run:
        return _run_once_locked(cfg, dry_run=True)
    # 📌 通常実行は排他ロックで重なりを防ぐ
    with state_mod.run_lock(cfg["state_dir"]):
        return _run_once_locked(cfg, dry_run=False)


def _run_once_locked(cfg: dict[str, Any],
                     dry_run: bool) -> dict[str, Any]:
    state_dir = cfg["state_dir"]
    state = state_mod.load_state(state_dir, recover=not dry_run)
    previous: dict[str, Any] = state.get("checks", {})
    current: dict[str, Any] = {}
    results: list[dict[str, Any]] = []
    events: list[dict[str, Any]] = []
    if state.pop("recovered_from", None):
        events.append({
            "event": "state_recovered", "check": "-",
            "detail": "破損した状態ファイルを退避して初期化しました"})
    now = time.time()
    active_windows = [w for w in cfg.get("maintenance", [])
                      if w["start_epoch"] <= now < w["end_epoch"]]

    for check in cfg["checks"]:
        name = check["name"]
        ok, detail, value = check_mod.run_check(check)
        before = previous.get(name, {}) if isinstance(
            previous.get(name), dict) else {}
        threshold = int(check.get("failure_threshold",
                                  cfg["failure_threshold"]))
        cooldown = float(check.get("cooldown_seconds",
                                   cfg["cooldown_seconds"]))
        # 🛠️ 計画メンテナンス中は記録を続け、通知と自動対処だけ抑制
        window = next((w for w in active_windows
                       if not w["checks"] or name in w["checks"]), None)
        suppressed = window is not None
        entry: dict[str, Any] = {
            "name": name,
            "type": check["type"],
            "ok": ok,
            "detail": detail,
            "value": value,
            "checked_at": state_mod.now_iso(),
            "consecutive_failures": 0,
            "status": "ok",
            "action_count": max(0, _safe_int(before.get("action_count", 0))),
            "last_action_at": _safe_float(before.get("last_action_at")),
            "last_notified_at": _safe_float(before.get("last_notified_at")),
            "since": before.get("since"),
            "maintenance": suppressed,
            "maintenance_reason": window["reason"] if window else "",
        }
        if ok:
            was_down = before.get("status") == "down"
            entry["action_count"] = 0
            entry["since"] = None
            if was_down:
                event = {"event": "recovery", "check": name,
                         "detail": detail}
                if suppressed:
                    event["suppressed"] = True
                    event["maintenance_reason"] = window["reason"]
                events.append(event)
        else:
            failures = max(
                0, _safe_int(before.get("consecutive_failures", 0))) + 1
            entry["consecutive_failures"] = failures
            if failures >= threshold:
                entry["status"] = "down"
                if not entry["since"]:
                    entry["since"] = state_mod.now_iso()
                newly_down = before.get("status") != "down"
                last_notified = _safe_float(before.get("last_notified_at"))
                notify_due = newly_down or last_notified is None or \
                    (now - last_notified) >= cooldown
                if suppressed:
                    # 💡 抑制中の障害確定は履歴にだけ残し、通知済みに
                    # しないことで時間帯終了後の再通知を可能にする
                    if newly_down:
                        events.append({
                            "event": "failure", "check": name,
                            "detail": detail, "suppressed": True,
                            "maintenance_reason": window["reason"]})
                else:
                    if notify_due:
                        events.append({"event": "failure", "check": name,
                                       "detail": detail})
                        entry["last_notified_at"] = now
                    _maybe_act(check, entry, before, now, cooldown,
                               dry_run, events)
            else:
                entry["status"] = "failing"
        current[name] = entry
        results.append({k: entry[k] for k in
                        ("name", "type", "ok", "detail", "value",
                         "status", "consecutive_failures", "maintenance",
                         "maintenance_reason")})

    notifications: list[str] = []
    if not dry_run:
        for event in events:
            state_mod.append_event(
                state_dir, event,
                max_bytes=int(cfg.get("events_max_bytes", 5_000_000)),
                keep=int(cfg.get("events_keep", 3)))
            if not event.get("suppressed"):
                notifications.extend(notify_mod.send_notifications(
                    cfg["notifications"], event))
        state["checks"] = current
        state_mod.save_state(state_dir, state)
    else:
        for event in events:
            event["dry_run"] = True

    any_failure = any(not r["ok"] for r in results)
    any_down = any(r["status"] == "down" for r in results)
    return {
        "dry_run": dry_run,
        "ok": not any_failure,
        "any_down": any_down,
        "results": results,
        "events": events,
        "notifications": notifications,
        "maintenance": [
            {k: w[k] for k in ("start", "end", "checks", "reason")}
            for w in active_windows],
    }


# 📌 対処の要否判定
def _maybe_act(check: dict[str, Any], entry: dict[str, Any],
               before: dict[str, Any], now: float, cooldown: float,
               dry_run: bool, events: list[dict[str, Any]]) -> None:
    action = check.get("action")
    # 🔐 文字列 "false" 等の非 bool を有効として扱わない
    if not isinstance(action, dict) or action.get("enabled") is not True:
        return
    max_actions = int(action.get("max_actions", 3))
    if entry["action_count"] >= max_actions:
        return
    last_action = _safe_float(before.get("last_action_at"))
    if last_action is not None and (now - last_action) < cooldown:
        return
    description = action_mod.describe_action(action)
    if dry_run:
        events.append({"event": "action", "check": entry["name"],
                       "detail": f"dry-run のため未実行: {description}"})
        return
    success, message = action_mod.execute_action(action)
    entry["action_count"] += 1
    entry["last_action_at"] = now
    events.append({"event": "action", "check": entry["name"],
                   "detail": message, "success": success})
