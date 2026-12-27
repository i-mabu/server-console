# 🧪 本格UI・コンテナBot対応の回帰テスト
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from serverportal import botsettings
from serverportal.bots import related_guard_checks
from serverportal.config import ConfigError, validate_config
from serverportal.server import (
    container_runtime,
    parse_memory_usage,
)
from serverportal.web import INDEX_HTML, LOGIN_HTML


def base_config(container: str) -> dict:
    # 💡 最小構成の設定辞書
    return {
        "portal": {
            "bind": "127.0.0.1",
            "port": 8802,
            "services": [{
                "unit": "invite-tracker-bot.service",
                "expected": "running",
                "label": "invite-tracker",
                "container": container,
            }],
        },
    }


class ContainerConfigTest(unittest.TestCase):
    # 🧪 コンテナ指定の検証
    def test_valid_container_accepted(self) -> None:
        config = validate_config(base_config("invite-tracker-bot"))
        service = config["service_settings"][0]
        self.assertEqual(service["container"], "invite-tracker-bot")

    def test_invalid_container_rejected(self) -> None:
        with self.assertRaises(ConfigError):
            validate_config(base_config("../etc/passwd"))

    def test_guard_matches_container_names(self) -> None:
        checks = {
            "docker-invite-tracker-bot": {"status": "ok"},
            "unit-other": {"status": "ok"},
        }
        related = related_guard_checks(
            checks, "invite-tracker-bot.service",
            container="invite-tracker-bot")
        self.assertEqual(
            [check["name"] for check in related],
            ["docker-invite-tracker-bot"])


class ContainerRuntimeTest(unittest.TestCase):
    # 🧪 Docker状態の変換
    def test_parse_memory_usage(self) -> None:
        self.assertEqual(
            parse_memory_usage("12.3MiB / 256MiB"),
            int(12.3 * 1024 * 1024))
        self.assertIsNone(parse_memory_usage(""))

    def test_running_container(self) -> None:
        runtime = container_runtime(
            {"name": "invite-tracker-bot", "id": "abc",
             "image": "mabu/invite-tracker-bot:1.3.0",
             "state": "running", "status": "Up 2 hours",
             "health": ""},
            {"restart_count": 0,
             "state": {"started_at": "2026-12-27T16:09:00Z"},
             "restart_policy": "unless-stopped",
             "networks": ["bridge"], "ports": [], "mounts": []},
            {"cpu_percent": "0.20%",
             "memory_usage": "64MiB / 256MiB"})
        self.assertTrue(runtime["available"])
        self.assertTrue(runtime["ok"])
        self.assertEqual(runtime["active_state"], "active")
        self.assertEqual(runtime["memory_bytes"], 64 * 1024 * 1024)
        self.assertEqual(runtime["cpu_percent"], "0.20%")
        self.assertIsNotNone(runtime["uptime_seconds"])

    def test_missing_container_is_not_running(self) -> None:
        runtime = container_runtime(None)
        self.assertFalse(runtime["available"])
        self.assertFalse(runtime["ok"])
        self.assertEqual(runtime["active_state"], "unknown")


class SettingsRestartHookTest(unittest.TestCase):
    # 🧪 設定保存の再起動先分岐とロールバック
    def test_container_restart_and_rollback(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            env_path = Path(tmp) / "bot.env"
            env_path.write_text("LOG_LEVEL=info\n", encoding="utf-8")
            profile = {"kind": "env", "fields": [{
                "key": "LOG_LEVEL", "label": "ログレベル",
                "type": "text", "source": "env", "editable": True}]}
            restarts: list[str] = []
            verifies = iter([{"ok": False}, {"ok": True}])

            def fake_restart() -> bool:
                restarts.append("container")
                return True

            with patch.object(botsettings, "profile_for",
                              return_value=profile), \
                    patch.object(
                        botsettings, "resolve_unit",
                        return_value={"store_path": "",
                                      "guild_id": "",
                                      "env_path": str(env_path)}), \
                    patch.object(botsettings, "_run") as run:
                result = botsettings.apply_unit_settings(
                    "bot.service", {"LOG_LEVEL": "debug"},
                    restart=fake_restart,
                    verify=lambda _path, _before: next(verifies))
            self.assertFalse(result["ok"])
            self.assertTrue(result["rolled_back"])
            self.assertEqual(restarts, ["container", "container"])
            run.assert_not_called()
            self.assertEqual(
                env_path.read_text(encoding="utf-8"),
                "LOG_LEVEL=info\n")


class FullUiTest(unittest.TestCase):
    # 🧪 本格UIの主要要素
    def test_dashboard_and_bot_ui(self) -> None:
        for marker in (
            "overview-hero", "hero-main", "Operations overview",
            "data-spark", "drawSparklines", "80%",
            "bots-summary", "kpi-grid", "bot-category-head",
            "runtime-badge container", "standalone",
            'value="container"', "コンテナのみ",
            "bot-detail-hero", "detail-kpis", "detail-section",
            "settings-grid", "guard-list", "location-list",
            "docker-summary", "toast-region", "showToast",
            "nav-foot", "ショートカット",
            "Docker コンテナへ実行",
        ):
            self.assertIn(marker, INDEX_HTML)

    def test_safety_presentation_kept(self) -> None:
        for marker in (
            'class="card power dash-power"',
            "ok のチェック", "確認＋パスワード再認証＋監査ログ付き",
            "意図的停止", "id=\"banner\"",
        ):
            self.assertIn(marker, INDEX_HTML)

    def test_no_plain_alert_calls(self) -> None:
        self.assertNotIn(" alert(", INDEX_HTML)

    def test_login_polished(self) -> None:
        self.assertIn("radial-gradient", LOGIN_HTML)
        self.assertIn("brand-mark", LOGIN_HTML)


if __name__ == "__main__":
    unittest.main()
