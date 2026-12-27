# 🧪 Bot 管理コンソールと設定編集のテスト
import json
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from serverportal import bots, botsettings
from serverportal.web import INDEX_HTML


class BotsModuleTest(unittest.TestCase):
    def test_categorize(self):
        self.assertEqual(
            bots.categorize("nightcalm-sabalang@seito.service"),
            "nightcalm")
        self.assertEqual(bots.categorize("mafu-bot.service"), "inner")
        self.assertEqual(bots.categorize("sabanpu.service"), "sabanpu")
        self.assertEqual(bots.categorize("atlas-shadow.service"),
                         "atlas")

    def test_parse_pm2_jlist_strips_env(self):
        text = json.dumps([{
            "name": "logbot", "pid": 123,
            "pm2_env": {"status": "online", "restart_time": 2,
                        "pm_cwd": "/opt/bots/logbot",
                        "pm_exec_path": "/opt/bots/logbot/dist/index.js",
                        "pm_out_log_path": "/root/.pm2/logs/logbot-out.log",
                        "pm_err_log_path": "/root/.pm2/logs/logbot-error.log",
                        "env": {"DISCORD_TOKEN": "secret-value"}},
            "monit": {"memory": 1000, "cpu": 1.5}}])
        result = bots.parse_pm2_jlist(text)
        self.assertEqual(result[0]["name"], "logbot")
        self.assertNotIn("secret-value", json.dumps(result))
        self.assertNotIn("env", result[0])

    def test_env_keys_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "x.env"
            path.write_text("TOKEN=abc123\nCHANNEL_ID=123\n# comment\n")
            self.assertEqual(bots.env_keys(str(path)),
                             ["TOKEN", "CHANNEL_ID"])

    def test_related_guard_checks(self):
        checks = {"unit-nightcalm-kagenui": {"status": "ok"},
                  "unit-voicevox-engine": {"status": "ok"},
                  "listen-voicevox": {"status": "ok"},
                  "unit-lolbot": {"status": "ok"},
                  "listen-lolbot": {"status": "ok"},
                  "proc-logbot": {"status": "ok"},
                  "log-logbot-out": {"status": "warn", "detail": "x"},
                  "atlas-http": {"status": "ok"}}
        # 💡 Guard 側の短縮名 unit-nightcalm-<名前> にも一致する
        names = [c["name"] for c in bots.related_guard_checks(
            checks, unit="nightcalm-sabalang@kagenui.service")]
        self.assertEqual(names, ["unit-nightcalm-kagenui"])
        names = [c["name"] for c in bots.related_guard_checks(
            checks, unit="voicevox-engine.service")]
        self.assertEqual(names, ["listen-voicevox",
                                 "unit-voicevox-engine"])
        names = [c["name"] for c in bots.related_guard_checks(
            checks, unit="lolbot.service")]
        self.assertEqual(names, ["listen-lolbot", "unit-lolbot"])
        names = [c["name"] for c in bots.related_guard_checks(
            checks, pm2_name="logbot")]
        self.assertEqual(names, ["log-logbot-out", "proc-logbot"])

    def test_pm2_log_tail_rejects_outside(self):
        self.assertEqual(bots.pm2_log_tail("/etc/passwd", 10), [])


class BotSettingsTest(unittest.TestCase):
    def test_validate_id(self):
        field = {"label": "x", "type": "id"}
        self.assertEqual(
            botsettings.validate_value(field, "1548977830493163523"),
            "1548977830493163523")
        with self.assertRaises(botsettings.SettingsError):
            botsettings.validate_value(field, "abc")
        with self.assertRaises(botsettings.SettingsError):
            botsettings.validate_value(field, "123")

    def test_validate_dict_route(self):
        field = {"label": "x", "type": "dict_route"}
        value = botsettings.validate_value(field, {
            "ジャンル": {"channel_id": "1548977830493163523",
                         "channel_name": "募集"}})
        self.assertEqual(value["ジャンル"]["channel_id"],
                         "1548977830493163523")
        with self.assertRaises(botsettings.SettingsError):
            botsettings.validate_value(field, {
                "ジャンル": {"channel_id": "bad"}})

    def test_validate_flag(self):
        field = {"label": "x", "type": "flag"}
        self.assertEqual(botsettings.validate_value(field, "ON"), "on")
        with self.assertRaises(botsettings.SettingsError):
            botsettings.validate_value(field, "maybe")

    def test_store_roundtrip_and_backup(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = str(Path(tmp) / "x.store.db")
            con = sqlite3.connect(path)
            con.execute(
                "CREATE TABLE sabalang_store(scope TEXT, "
                "scope_id TEXT, field TEXT, value TEXT, "
                "updated_at TEXT, PRIMARY KEY(scope, scope_id, field))")
            con.commit()
            con.close()
            botsettings.store_set(path, "guild", "123",
                                  "log_channels", {"a": "1"})
            self.assertEqual(
                botsettings.store_get(path, "guild", "123",
                                      "log_channels"), {"a": "1"})
            backup = botsettings.backup_file(path)
            self.assertTrue(os.path.isfile(backup))
            botsettings.store_set(path, "guild", "123",
                                  "log_channels", {"a": "2"})
            botsettings.restore_file(backup, path)
            self.assertEqual(
                botsettings.store_get(path, "guild", "123",
                                      "log_channels"), {"a": "1"})

    def test_write_env_preserves_other_lines(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bot.env"
            path.write_text("# comment\nDISCORD_TOKEN=secret\n"
                            "XP_ENABLED=off\n")
            os.chmod(path, 0o640)
            inode = path.stat().st_ino
            botsettings.write_env(str(path), {"XP_ENABLED": "on",
                                              "NEW_FLAG": "on"})
            # 💡 上書き方式で所有者・権限・inode を保つ
            self.assertEqual(path.stat().st_ino, inode)
            self.assertEqual(path.stat().st_mode & 0o777, 0o640)
            text = path.read_text()
            self.assertIn("DISCORD_TOKEN=secret", text)
            self.assertIn("XP_ENABLED=on", text)
            self.assertIn("NEW_FLAG=on", text)

    def test_profiles_cover_all_bots(self):
        for unit in ("nightcalm-sabalang@seito.service",
                     "nightcalm-sabalang@kagenui.service",
                     "nightcalm-sabalang@tsuyu.service",
                     "nightcalm-sabalang@kotonoha.service",
                     "nightcalm-sabalang@tsumugikoto.service",
                     "mafu-bot.service", "himitsu-bot.service",
                     "mabusaba-bot.service", "strelitzia-bot.service",
                     "ryuseigun-bot.service", "shumi-bot.service",
                     "sabanpu.service", "atlas-shadow.service",
                     "nightcalm-whisper.service",
                     "invite-tracker-bot.service", "logbot.service",
                     "suzushiro.service", "lolbot.service",
                     "voicevox-engine.service",
                     "llama-server.service"):
            self.assertIsNotNone(botsettings.profile_for(unit), unit)
        for name in ("lolbot", "invite-tracker-bot", "suzushiro",
                     "logbot", "voicevox"):
            self.assertIsNotNone(botsettings.pm2_profile_for(name), name)

    def test_apply_rejects_unknown_field(self):
        with self.assertRaises(botsettings.SettingsError):
            botsettings.apply_unit_settings(
                "nightcalm-sabalang@seito.service",
                {"DISCORD_TOKEN": "x"})

    def test_apply_rolls_back_on_verify_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = str(Path(tmp) / "seito.store.db")
            con = sqlite3.connect(store)
            con.execute(
                "CREATE TABLE sabalang_store(scope TEXT, "
                "scope_id TEXT, field TEXT, value TEXT, "
                "updated_at TEXT, PRIMARY KEY(scope, scope_id, field))")
            con.commit()
            con.close()
            botsettings.store_set(store, "guild", "1548977830493163523",
                                  "ticket_category",
                                  "1548977830493163523")
            ctx = {"store_path": store, "shared_path": "",
                   "env_path": "", "env": {},
                   "guild_id": "1548977830493163523", "workdir": ""}
            with mock.patch.object(botsettings, "resolve_unit",
                                   return_value=ctx), \
                    mock.patch.object(botsettings, "_run",
                                      return_value=(0, "")), \
                    mock.patch.object(
                        botsettings, "_verify_unit",
                        side_effect=[
                            {"ok": False, "active": False,
                             "errors": ["x"], "heartbeat_ok": False},
                            {"ok": True, "active": True,
                             "errors": [], "heartbeat_ok": True}]):
                result = botsettings.apply_unit_settings(
                    "nightcalm-sabalang@seito.service",
                    {"ticket_category": "1548977830493163524"})
            self.assertTrue(result["rolled_back"])
            self.assertEqual(
                botsettings.store_get(store, "guild",
                                      "1548977830493163523",
                                      "ticket_category"),
                "1548977830493163523")


class BotConsoleUiTest(unittest.TestCase):
    def test_bots_tab_present(self):
        self.assertIn('data-tab="bots"', INDEX_HTML)
        self.assertIn('id="panel-bots"', INDEX_HTML)
        self.assertIn("Bot 管理コンソール", INDEX_HTML)
        self.assertIn("/api/v1/bots", INDEX_HTML)
        self.assertIn("loadBotSettings", INDEX_HTML)


if __name__ == "__main__":
    unittest.main()
