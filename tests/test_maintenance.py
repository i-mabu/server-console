# 🧪 ServerGuard 計画メンテナンス抑制テスト
"""時間帯内は記録を続け、通知と自動対処だけを抑制することを検証する。"""

from __future__ import annotations

import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from serverguard import state as state_mod
from serverguard.config import ConfigError, validate_config
from serverguard.runner import run_once


def window(hours_from_now: float, hours: float = 2, **extra):
    start = datetime.now(timezone.utc) + timedelta(hours=hours_from_now)
    return {"start": start.isoformat(),
            "end": (start + timedelta(hours=hours)).isoformat(), **extra}


def make_cfg(state_dir, maintenance, argv_exit=1, target=None):
    check = {"name": "c", "type": "command",
             "argv": [sys.executable, "-c", f"raise SystemExit({argv_exit})"]}
    if target is not None:
        check = {"name": "f", "type": "file_size", "path": str(target),
                 "max_bytes": 10,
                 "action": {"type": "truncate_file", "path": str(target),
                            "enabled": True, "max_actions": 1}}
    return validate_config({
        "guard": {"state_dir": state_dir, "failure_threshold": 1,
                  "cooldown_seconds": 0},
        "checks": [check], "notifications": [],
        "maintenance": maintenance})


class MaintenanceConfigTest(unittest.TestCase):
    def test_end_must_be_after_start(self):
        with self.assertRaises(ConfigError):
            make_cfg("/tmp/x", [window(1, hours=-1)])

    def test_unknown_check_rejected(self):
        with self.assertRaises(ConfigError):
            make_cfg("/tmp/x", [window(-1, checks=["nope"])])

    def test_bad_datetime_rejected(self):
        with self.assertRaises(ConfigError):
            make_cfg("/tmp/x", [{"start": "soon", "end": "later"}])

    def test_toml_datetime_objects_accepted(self):
        start = datetime.now(timezone.utc)
        cfg = make_cfg("/tmp/x", [{"start": start,
                                   "end": start + timedelta(hours=1)}])
        self.assertEqual(len(cfg["maintenance"]), 1)


class MaintenanceRunnerTest(unittest.TestCase):
    def test_failure_recorded_but_suppressed(self):
        with tempfile.TemporaryDirectory() as tmp:
            state_dir = str(Path(tmp) / "state")
            cfg = make_cfg(state_dir, [window(-1, reason="計画作業")])
            report = run_once(cfg)
            self.assertFalse(report["ok"])
            self.assertEqual(report["results"][0]["status"], "down")
            self.assertTrue(report["results"][0]["maintenance"])
            self.assertEqual(report["results"][0]["maintenance_reason"],
                             "計画作業")
            self.assertEqual(len(report["maintenance"]), 1)
            events = state_mod.load_events(state_dir)
            self.assertEqual(events[-1]["event"], "failure")
            self.assertTrue(events[-1]["suppressed"])
            state = state_mod.load_state(state_dir)
            self.assertIsNone(state["checks"]["c"]["last_notified_at"])
            # 💡 抑制中の再実行で履歴イベントを量産しない
            run_once(cfg)
            self.assertEqual(len(state_mod.load_events(state_dir)), 1)

    def test_action_suppressed_during_window(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "big.log"
            target.write_text("x" * 100)
            cfg = make_cfg(str(Path(tmp) / "state"), [window(-1)],
                           target=target)
            run_once(cfg)
            self.assertEqual(target.stat().st_size, 100)

    def test_outside_window_notifies_as_before(self):
        with tempfile.TemporaryDirectory() as tmp:
            state_dir = str(Path(tmp) / "state")
            cfg = make_cfg(state_dir, [window(24)])
            report = run_once(cfg)
            self.assertFalse(report["results"][0]["maintenance"])
            self.assertEqual(report["maintenance"], [])
            events = state_mod.load_events(state_dir)
            self.assertNotIn("suppressed", events[-1])

    def test_check_scoped_window(self):
        with tempfile.TemporaryDirectory() as tmp:
            state_dir = str(Path(tmp) / "state")
            failing = {"type": "command",
                       "argv": [sys.executable, "-c", "raise SystemExit(1)"]}
            cfg = validate_config({
                "guard": {"state_dir": state_dir, "failure_threshold": 1,
                          "cooldown_seconds": 0},
                "checks": [{"name": "a", **failing},
                           {"name": "b", **failing}],
                "notifications": [],
                "maintenance": [window(-1, checks=["a"])]})
            report = run_once(cfg)
            by_name = {r["name"]: r for r in report["results"]}
            self.assertTrue(by_name["a"]["maintenance"])
            self.assertFalse(by_name["b"]["maintenance"])

if __name__ == "__main__":
    unittest.main()
