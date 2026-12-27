# 🧪 警告表示の修正（公開ポート許可判定・一時ユニット・swap閾値）
import unittest

from serverportal.history import history_stats
from serverportal.metrics import is_transient_unit, parse_failed_units_by_type
from serverportal.web import INDEX_HTML


class WarningFixesTest(unittest.TestCase):
    # 🌐 Guardチェック名 public-ports（ハイフン）でも許可判定できる
    def test_public_ports_check_name_hyphen(self):
        self.assertIn(r"/public[-_]ports/.test(name)", INDEX_HTML)

    # 🌐 IPv4/IPv6同一ポートは1件にまとめる
    def test_public_ports_deduped(self):
        self.assertIn("uniquePorts", INDEX_HTML)
        self.assertIn('replace(/6$/, "")', INDEX_HTML)

    # 💡 systemd-run一時ユニットはfailed警告から除外
    def test_transient_units_excluded(self):
        self.assertTrue(is_transient_unit("run-u957.service"))
        self.assertTrue(is_transient_unit("run-r1234.scope"))
        self.assertFalse(is_transient_unit("nightcalm.service"))
        text = ("run-u957.service loaded failed failed x\n"
                "foo.service loaded failed failed y\n")
        self.assertEqual(parse_failed_units_by_type(text),
                         {"service": ["foo.service"]})

    # 💡 起動直後の通常swap増加では警告しない
    def test_swap_rising_threshold(self):
        low = history_stats([{"swap": 0.0}, {"swap": 8.8}])
        self.assertFalse(low["swap_rising"])
        # 💡 zram 前提の通常使用（2 割前後）では警告しない
        normal = history_stats([{"swap": 0.0}, {"swap": 22.3}])
        self.assertFalse(normal["swap_rising"])
        high = history_stats([{"swap": 30.0}, {"swap": 45.0}])
        self.assertTrue(high["swap_rising"])
        surge = history_stats([{"swap": 0.0}, {"swap": 32.0}])
        self.assertTrue(surge["swap_rising"])
        flat = history_stats([{"swap": 45.0}, {"swap": 46.0}])
        self.assertFalse(flat["swap_rising"])


if __name__ == "__main__":
    unittest.main()
