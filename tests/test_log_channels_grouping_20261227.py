# 🧪 スレッドログ設定のグループ化・一括操作のテスト
import unittest

from serverportal import botsettings
from serverportal.web import INDEX_HTML

DEST = "1548977830493163523"
CAT = "1549732369165193227"


class LogChannelsGroupingTest(unittest.TestCase):
    def test_summary_groups_and_unset(self):
        value = {
            "message_delete": DEST,
            "thread": DEST,
            f"thread_category:{CAT}": DEST,
            f"voice_category_join:{CAT}": "1548977830493163524",
            f"voice_category_leave:{CAT}": DEST,
            "voice_target": CAT,
        }
        summary = botsettings.log_channels_summary(value)
        self.assertEqual(summary["total"], 6)
        groups = {g["key"]: g["count"] for g in summary["groups"]}
        self.assertEqual(groups["basic"], 2)
        self.assertEqual(groups["thread_category"], 1)
        self.assertEqual(groups["voice_category_join"], 1)
        self.assertEqual(groups["voice_category_leave"], 1)
        self.assertEqual(groups["other"], 1)
        self.assertEqual(summary["destinations"][0],
                         {"id": DEST, "count": 4})
        self.assertIn("message_edit", summary["unset"])
        self.assertNotIn("message_delete", summary["unset"])
        self.assertIn("メッセージ編集", summary["unset_labels"])

    def test_validate_log_channels(self):
        field = {"label": "ログ", "type": "log_channels"}
        value = botsettings.validate_value(field, {
            "thread": DEST,
            f"thread_category:{CAT}": DEST,
            "voice_target": CAT,
        })
        self.assertEqual(len(value), 3)
        for bad in ({"Thread": DEST},
                    {"thread_category:abc": DEST},
                    {"thread": "not-id"},
                    {"": DEST}):
            with self.assertRaises(botsettings.SettingsError):
                botsettings.validate_value(field, bad)

    def test_kagenui_profile_uses_log_channels(self):
        profile = botsettings.profile_for(
            "nightcalm-sabalang@kagenui.service")
        field = profile["fields"][0]
        self.assertEqual(field["key"], "log_channels")
        self.assertEqual(field["type"], "log_channels")
        self.assertEqual(field["group"], "ログ")

    def test_inner_profile_log_group_first(self):
        profile = botsettings.profile_for("mafu-bot.service")
        keys = [f["key"] for f in profile["fields"]]
        self.assertEqual(keys[:3], ["LOG_CHANNEL_ID",
                                    "VC_NOTICE_CHANNEL_ID",
                                    "LOG_MESSAGE_CONTENT"])
        self.assertTrue(all(f["group"] == "ログ"
                            for f in profile["fields"][:3]))

    def test_ui_has_bulk_controls(self):
        for marker in ("logChannelsHtml", "bindLogChannels",
                       "グループ全件へ適用", "選択中へ適用",
                       "未設定の基本種別", "setting-group-title"):
            self.assertIn(marker, INDEX_HTML)

    def test_save_settings_has_no_stray_html(self):
        body = INDEX_HTML.split(
            "async function saveBotSettings", 1)[1].split(
                "// 📌 タブ切替", 1)[0]
        self.assertNotIn("settings-grid", body)


if __name__ == "__main__":
    unittest.main()
