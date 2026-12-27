# 🧪 Bot アイコン取得・キャッシュのテスト
import json
import tempfile
import time
import unittest
from pathlib import Path

from serverportal.boticons import (BotIconCache, avatar_url,
                                     builtin_icon_kind,
                                     builtin_icon_svg, read_bot_token)
from serverportal.web import INDEX_HTML


class AvatarUrlTest(unittest.TestCase):
    def test_custom_avatar_png(self):
        url = avatar_url({"id": "123456789012345678",
                          "avatar": "abcdef0123456789abcdef0123456789"})
        self.assertEqual(
            url,
            "https://cdn.discordapp.com/avatars/123456789012345678/"
            "abcdef0123456789abcdef0123456789.png?size=128")

    def test_animated_avatar_gif(self):
        url = avatar_url({"id": "123456789012345678",
                          "avatar": "a_abcdef0123456789abcdef0123456789"})
        self.assertTrue(url.endswith(".gif?size=128"))

    def test_default_avatar(self):
        url = avatar_url({"id": "123456789012345678", "avatar": None})
        self.assertTrue(
            url.startswith("https://cdn.discordapp.com/embed/avatars/"))

    def test_invalid_id_rejected(self):
        self.assertIsNone(avatar_url({"id": "../etc", "avatar": "x"}))
        self.assertIsNone(avatar_url({}))

    def test_invalid_avatar_falls_back_to_default(self):
        url = avatar_url({"id": "123456789012345678",
                          "avatar": "../../secret"})
        self.assertIn("/embed/avatars/", url)


class ReadTokenTest(unittest.TestCase):
    def test_reads_discord_token_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            env = Path(tmp) / "bot.env"
            env.write_text(
                "OTHER=1\nDISCORD_TOKEN='dummy-token'\n",
                encoding="utf-8")
            self.assertEqual(read_bot_token([str(env)]), "dummy-token")

    def test_missing_file_returns_empty(self):
        self.assertEqual(read_bot_token(["/nonexistent/bot.env"]), "")


class CacheTest(unittest.TestCase):
    def test_refresh_and_persist(self):
        with tempfile.TemporaryDirectory() as tmp:
            env = Path(tmp) / "bot.env"
            env.write_text("DISCORD_TOKEN=dummy\n", encoding="utf-8")
            cache_path = str(Path(tmp) / "bot-icons.json")
            cache = BotIconCache(
                cache_path,
                image_fetcher=lambda url: b"PNGDATA",
                fetcher=lambda token: {
                    "id": "123456789012345678",
                    "username": "テストBot",
                    "avatar": "abcdef0123456789abcdef0123456789"})
            cache.refresh_async([("bot.service", [str(env)])])
            for _ in range(100):
                if cache.icon_for("bot.service").get("username"):
                    break
                time.sleep(0.05)
            icon = cache.icon_for("bot.service")
            self.assertIsNotNone(icon)
            self.assertEqual(icon["url"],
                             "/api/v1/bots/bot.service/icon")
            self.assertEqual(cache.icon_image("bot.service"),
                             (b"PNGDATA", "image/png"))
            self.assertEqual(icon["username"], "テストBot")
            # 💡 トークンはキャッシュへ書かれない
            saved = Path(cache_path).read_text(encoding="utf-8")
            self.assertNotIn("dummy", saved)
            # 💡 再読込でも引ける
            reloaded = BotIconCache(cache_path)
            self.assertEqual(reloaded.icon_for("bot.service"), icon)

    def test_failure_keeps_old_icon(self):
        with tempfile.TemporaryDirectory() as tmp:
            env = Path(tmp) / "bot.env"
            env.write_text("DISCORD_TOKEN=dummy\n", encoding="utf-8")
            cache_path = Path(tmp) / "bot-icons.json"
            cache_path.write_text(json.dumps({
                "bot.service": {
                    "icon_file": "png",
                    "username": "旧Bot",
                    "fetched_at": 0,
                    "attempted_at": 0}}), encoding="utf-8")

            icon_dir = Path(tmp) / "bot-icons"
            icon_dir.mkdir()
            (icon_dir / "bot.service.png").write_bytes(b"OLD")

            def fail(token):
                raise OSError("network down")

            cache = BotIconCache(str(cache_path), fetcher=fail,
                                 image_fetcher=lambda url: b"X")
            cache.refresh_async([("bot.service", [str(env)])])
            time.sleep(0.5)
            icon = cache.icon_for("bot.service")
            self.assertEqual(icon["username"], "旧Bot")

    def test_no_token_falls_back_to_builtin_icon(self):
        with tempfile.TemporaryDirectory() as tmp:
            cache = BotIconCache(str(Path(tmp) / "c.json"),
                                 fetcher=lambda token: {},
                                 image_fetcher=lambda url: b"X")
            cache.refresh_async([("atlas.service", [])])
            time.sleep(0.3)
            icon = cache.icon_for("atlas.service")
            self.assertTrue(icon["builtin"])
            self.assertEqual(icon["url"],
                             "/api/v1/bots/atlas.service/icon")
            data, content_type = cache.icon_image("atlas.service")
            self.assertEqual(content_type, "image/svg+xml")
            self.assertIn(b"<svg", data)


class WebTest(unittest.TestCase):
    def test_avatar_rendering_present(self):
        self.assertIn("function botAvatar(bot)", INDEX_HTML)
        self.assertIn("/api/v1/bots/", INDEX_HTML)
        self.assertNotIn("cdn.discordapp.com", INDEX_HTML)
        self.assertIn(".bot-avatar img", INDEX_HTML)
        self.assertIn("botAvatar(b)", INDEX_HTML)
        self.assertIn("botAvatar(data)", INDEX_HTML)




# 🧪 組み込みアイコン（Discord Bot 以外の項目）のテスト
class BuiltinIconTest(unittest.TestCase):
    def test_known_units_have_own_icons(self):
        units = {
            "serverportal.service": "serverportal",
            "serverguard.timer": "serverguard",
            "tailscaled.service": "tailscale",
            "docker.service": "docker",
            "fail2ban.service": "fail2ban",
            "atlas-shadow.service": "atlas",
            "nightcalm-whisper.service": "whisper",
            "voicevox-engine.service": "voicevox",
            "llama-server.service": "llama",
            "trasyi.service": "trasyi",
        }
        svgs = set()
        for unit, kind in units.items():
            self.assertEqual(builtin_icon_kind(unit), kind)
            svg = builtin_icon_svg(unit)
            self.assertTrue(svg.startswith(b"<svg"))
            self.assertNotIn(b"<script", svg)
            self.assertNotIn(b"http://", svg.replace(
                b"http://www.w3.org/2000/svg", b""))
            svgs.add(svg)
        # 💡 項目ごとに図柄が違う
        self.assertEqual(len(svgs), len(units))

    def test_unknown_unit_gets_generic_icon(self):
        self.assertEqual(builtin_icon_kind("mystery.service"),
                         "generic")
        self.assertIn(b"<svg", builtin_icon_svg("mystery.service"))


if __name__ == "__main__":
    unittest.main()
