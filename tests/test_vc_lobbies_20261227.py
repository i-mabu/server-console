# 🧪 一時VC設定（vc_lobbies）編集のテスト
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from serverportal import botsettings
from serverportal.web import INDEX_HTML

LOBBY = "1548977830493163523"
LOBBY2 = "1548977830493163524"
CATEGORY = "1549732369165193227"
INNER_UNITS = (
    "mafu-bot.service", "himitsu-bot.service",
    "mabusaba-bot.service", "strelitzia-bot.service",
    "ryuseigun-bot.service", "shumi-bot.service",
)


# 📌 テスト用ストア作成
def make_store(tmp: str) -> str:
    path = str(Path(tmp) / "bot.store.db")
    con = sqlite3.connect(path)
    con.execute(
        "CREATE TABLE sabalang_store(scope TEXT, "
        "scope_id TEXT, field TEXT, value TEXT, "
        "updated_at TEXT, PRIMARY KEY(scope, scope_id, field))")
    con.commit()
    con.close()
    return path


class VcLobbiesProfileTest(unittest.TestCase):
    def test_profiles_have_vc_fields(self):
        for unit in ("nightcalm-sabalang@kagenui.service",) \
                + INNER_UNITS:
            fields = {f["key"]: f for f in
                      botsettings.profile_for(unit)["fields"]}
            lobby = fields["vc_lobbies"]
            self.assertEqual(lobby["type"], "vc_lobbies", unit)
            self.assertEqual(lobby["source"], "store", unit)
            self.assertEqual(lobby["group"], "一時VC", unit)
            self.assertTrue(lobby["editable"], unit)
            temp = fields["vc_temp_channels"]
            self.assertEqual(temp["type"], "readonly_count", unit)
            self.assertEqual(temp["group"], "一時VC", unit)
            self.assertFalse(temp["editable"], unit)

    def test_other_bots_have_no_vc_fields(self):
        for unit in ("nightcalm-sabalang@seito.service",
                     "nightcalm-sabalang@tsuyu.service",
                     "nightcalm-sabalang@kotonoha.service",
                     "sabanpu.service", "atlas-shadow.service"):
            keys = [f["key"] for f in
                    botsettings.profile_for(unit)["fields"]]
            self.assertNotIn("vc_lobbies", keys, unit)


class VcLobbiesValidateTest(unittest.TestCase):
    field = {"label": "一時VC", "type": "vc_lobbies"}

    def test_validate_ok_and_defaults(self):
        value = botsettings.validate_value(self.field, {
            LOBBY: {"category_id": "", "mode": "username",
                    "base": ""},
            LOBBY2: {"category_id": CATEGORY, "mode": "Numbered",
                     "base": "  一時VC  "},
        })
        self.assertEqual(value[LOBBY], {
            "category_id": "", "mode": "username", "base": ""})
        self.assertEqual(value[LOBBY2], {
            "category_id": CATEGORY, "mode": "numbered",
            "base": "一時VC"})
        # 💡 欠けた項目は既定値で補う
        value = botsettings.validate_value(self.field, {LOBBY: {}})
        self.assertEqual(value[LOBBY]["mode"], "username")
        self.assertEqual(
            botsettings.validate_value(self.field, {}), {})

    def test_validate_rejects_bad_values(self):
        bad_values = (
            {"123": {"mode": "username"}},
            {"not-id": {"mode": "username"}},
            {LOBBY: {"category_id": "abc"}},
            {LOBBY: {"category_id": "123"}},
            {LOBBY: {"mode": "random"}},
            {LOBBY: {"mode": "numbered", "base": "あ" * 81}},
            {LOBBY: {"base": "改行\nあり"}},
            {LOBBY: {"unknown_key": "x"}},
            {LOBBY: "username"},
            "not-a-dict",
            None,
        )
        for bad in bad_values:
            with self.assertRaises(botsettings.SettingsError,
                                   msg=repr(bad)):
                botsettings.validate_value(self.field, bad)

    def test_normalize_for_display(self):
        value = botsettings.normalize_vc_lobbies({
            LOBBY2: {"mode": "numbered", "base": " 部屋 "},
            LOBBY: {"category_id": CATEGORY},
        })
        self.assertEqual(list(value), [LOBBY, LOBBY2])
        self.assertEqual(value[LOBBY], {
            "category_id": CATEGORY, "mode": "username",
            "base": ""})
        self.assertEqual(value[LOBBY2]["base"], "部屋")
        self.assertEqual(botsettings.normalize_vc_lobbies(None), {})
        self.assertEqual(
            botsettings.normalize_vc_lobbies({LOBBY: "broken"}),
            {LOBBY: {"category_id": "", "mode": "username",
                     "base": ""}})


class VcLobbiesStoreTest(unittest.TestCase):
    def test_get_settings_normalizes_and_counts(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = make_store(tmp)
            botsettings.store_set(
                store, "guild", LOBBY, "vc_lobbies",
                {LOBBY2: {"mode": "numbered", "base": "部屋"}})
            botsettings.store_set(
                store, "guild", LOBBY, "vc_temp_channels",
                {"111": {}, "222": {}})
            ctx = {"store_path": store, "shared_path": "",
                   "env_path": "", "env": {}, "guild_id": LOBBY,
                   "workdir": ""}
            with mock.patch.object(botsettings, "resolve_unit",
                                   return_value=ctx):
                settings = botsettings.get_settings("mafu-bot.service")
            fields = {f["key"]: f for f in settings["fields"]}
            self.assertEqual(fields["vc_lobbies"]["value"], {
                LOBBY2: {"category_id": "", "mode": "numbered",
                         "base": "部屋"}})
            self.assertEqual(fields["vc_temp_channels"]["value"], 2)

    def test_apply_saves_vc_lobbies(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = make_store(tmp)
            ctx = {"store_path": store, "shared_path": "",
                   "env_path": "", "env": {}, "guild_id": LOBBY,
                   "workdir": ""}
            changes = {"vc_lobbies": {
                LOBBY2: {"category_id": CATEGORY,
                         "mode": "numbered", "base": "部屋"}}}
            with mock.patch.object(botsettings, "resolve_unit",
                                   return_value=ctx):
                result = botsettings.apply_unit_settings(
                    "nightcalm-sabalang@kagenui.service", changes,
                    restart=lambda: True,
                    verify=lambda path, before: {"ok": True})
            self.assertTrue(result["ok"])
            self.assertEqual(
                botsettings.store_get(store, "guild", LOBBY,
                                      "vc_lobbies"),
                changes["vc_lobbies"])

    def test_apply_rejects_readonly_temp_channels(self):
        with self.assertRaises(botsettings.SettingsError):
            botsettings.apply_unit_settings(
                "mafu-bot.service", {"vc_temp_channels": {}})


class VcLobbiesUiTest(unittest.TestCase):
    def test_ui_has_row_editor(self):
        for marker in ("vcLobbiesHtml", "vcLobbyRowHtml",
                       "ロビーVC ID", "生成先カテゴリーID",
                       "ユーザー名方式", "採番方式", "基礎名",
                       "vc-category", "vc-mode", "vc-base",
                       'field.type === "vc_lobbies"'):
            self.assertIn(marker, INDEX_HTML)


if __name__ == "__main__":
    unittest.main()
