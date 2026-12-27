# 🧪 UI 改善テスト
"""並列取得・期間切替・再認証など画面改善要素の存在を静的に検証する。"""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from serverportal.web import INDEX_HTML, LOGIN_HTML


class UiImprovementsTest(unittest.TestCase):
    # 📌 refresh の並列取得と一部失敗時の表示
    def test_refresh_parallel_all_settled(self):
        self.assertIn("Promise.allSettled", INDEX_HTML)
        for endpoint in (
            'api("/api/v1/summary")',
            'api("/api/v1/services")',
            'api("/api/v1/power/status")',
            'api("/api/v1/history?hours=" + historyHours)',
            'api("/api/v1/audit?limit=50")',
            'api("/api/v1/update-check")',
        ):
            self.assertIn(endpoint, INDEX_HTML)
        self.assertIn('id="fetch-errors"', INDEX_HTML)
        self.assertIn("一部を取得できませんでした", INDEX_HTML)
        # 💡 失敗した項目だけ小さく出し、他は描画を続ける
        self.assertIn("if (summary)", INDEX_HTML)
        self.assertIn("if (services) renderServices(services)", INDEX_HTML)
        self.assertIn("if (audit) renderAudit(audit)", INDEX_HTML)

    # 📌 履歴期間切替と選択保持・集計表示
    def test_history_period_switch(self):
        for hours, label in (("24", "24時間"), ("168", "7日"),
                             ("720", "30日")):
            self.assertIn(f'data-history-hours="{hours}"', INDEX_HTML)
            self.assertIn(label, INDEX_HTML)
        self.assertIn("serverportal-history-hours", INDEX_HTML)
        self.assertIn("localStorage.setItem", INDEX_HTML)
        self.assertIn('aria-label="履歴の期間"', INDEX_HTML)
        for field in ("memory_avg", "memory_max", "swap_delta",
                      "memory_warn", "swap_rising"):
            self.assertIn(field, INDEX_HTML)
        self.assertIn("renderHistory(history)", INDEX_HTML)
        self.assertIn("drawChart((history && history.samples)",
                      INDEX_HTML)

    # 📌 ポート一覧テーブルと公開ポート注意
    def test_ports_table_and_public_warning(self):
        for token in ("portScopeBadge", 'public: ["公開", "ng"]',
                      'tailnet: ["tailnet", "ok"]',
                      'localhost: ["localhost", "plain"]',
                      'private: ["私設", "warn"]',
                      "p.process", "p.unit", "p.pid", "p.address"):
            self.assertIn(token, INDEX_HTML)
        self.assertIn("<th scope=col>ポート</th>", INDEX_HTML)
        self.assertIn("<th scope=col>範囲</th>", INDEX_HTML)
        self.assertIn('p.scope === "public"', INDEX_HTML)
        self.assertIn("Guardの許可リスト内です", INDEX_HTML)

    # 🔐 公開IPマスク切替（既定マスク・保持）
    def test_public_ip_mask_toggle(self):
        self.assertIn("let ipMasked = true", INDEX_HTML)
        self.assertIn('id="ip-mask-toggle"', INDEX_HTML)
        self.assertIn("serverportal-ip-masked", INDEX_HTML)
        self.assertIn("function maskAddress(address)", INDEX_HTML)
        self.assertIn("(n.addresses || []).map(maskAddress)", INDEX_HTML)
        self.assertIn('aria-pressed="true"', INDEX_HTML)
        self.assertIn("公開IPを表示", INDEX_HTML)
        self.assertIn("公開IPを隠す", INDEX_HTML)

    # 🌊 ネットワーク速度・無通信仮想IF非表示・lo集約
    def test_network_speed_and_filtering(self):
        for token in ("rx_bps", "tx_bps", "bpsText(n.rx_bps)",
                      "bpsText(n.tx_bps)", "n.loopback",
                      "n.virtual && !hasTraffic(n)",
                      ").concat(loopbacks)"):
            self.assertIn(token, INDEX_HTML)
        self.assertIn("ネットワーク（通信速度）", INDEX_HTML)
        self.assertIn('"Kbps"', INDEX_HTML)
        self.assertIn('"Mbps"', INDEX_HTML)

    # 🔐 監査ログとGuardイベント履歴
    def test_audit_and_guard_events(self):
        self.assertIn('id="audit"', INDEX_HTML)
        self.assertIn("function renderAudit(data)", INDEX_HTML)
        self.assertIn("data.entries", INDEX_HTML)
        self.assertIn("esc(kind)", INDEX_HTML)
        self.assertIn("esc(eventTimeText(", INDEX_HTML)
        self.assertIn("Guardイベント履歴（新しい順）", INDEX_HTML)
        self.assertIn("guard.events", INDEX_HTML)

    # 📌 更新確認表示
    def test_update_check_display(self):
        self.assertIn('id="update-check"', INDEX_HTML)
        self.assertIn("function renderUpdateCheck(data)", INDEX_HTML)
        self.assertIn("data.configured", INDEX_HTML)
        self.assertIn("data.available", INDEX_HTML)
        self.assertIn("data.current", INDEX_HTML)
        self.assertIn("data.latest", INDEX_HTML)
        self.assertIn("新しい版があります", INDEX_HTML)
        self.assertIn('rel="noopener noreferrer"', INDEX_HTML)
        self.assertIn("更新確認は未設定です", INDEX_HTML)
        self.assertIn("更新確認に失敗しました", INDEX_HTML)

    # 🔐 ログインのパスワード表示切替
    def test_login_password_toggle(self):
        self.assertIn('id="password-toggle"', LOGIN_HTML)
        self.assertIn('aria-pressed="false"', LOGIN_HTML)
        self.assertIn('aria-label="パスワードを表示"', LOGIN_HTML)
        self.assertIn('aria-controls="password"', LOGIN_HTML)
        self.assertIn('input.type = show ? "text" : "password"',
                      LOGIN_HTML)

    # ⚠️ メモリ80%警告とswap増加傾向
    def test_memory_and_swap_warnings(self):
        self.assertIn("stats.memory_warn", INDEX_HTML)
        self.assertIn("m.memory.percent >= 80", INDEX_HTML)
        self.assertIn("最大が80%超", INDEX_HTML)
        self.assertIn("を超えた時点があります", INDEX_HTML)
        self.assertIn("stats.swap_rising", INDEX_HTML)
        self.assertIn("増加傾向です", INDEX_HTML)
        self.assertIn("alert-card", INDEX_HTML)
        self.assertIn("メモリは", INDEX_HTML)
        self.assertIn("swapは", INDEX_HTML)

    # 📌 サービスの意図的停止・ok・label
    def test_services_expected_label_ok(self):
        self.assertIn('s.expected === "stopped"', INDEX_HTML)
        self.assertIn('s.expected !== "stopped"', INDEX_HTML)
        self.assertIn("意図的停止", INDEX_HTML)
        self.assertIn("s.ok === false", INDEX_HTML)
        self.assertIn("要確認", INDEX_HTML)
        self.assertIn("esc(s.label)", INDEX_HTML)

    # 📌 failed件数の種別別表示
    def test_failed_units_by_type(self):
        self.assertIn("function countsByTypeText(byType)", INDEX_HTML)
        self.assertIn("systemd.by_type", INDEX_HTML)
        self.assertIn("systemd.failed_units_by_type", INDEX_HTML)
        self.assertIn("data.failed_units_by_type", INDEX_HTML)
        self.assertIn("services.failed_units_by_type", INDEX_HTML)
        for kind in ('"service"', '"timer"', '"socket"', '"scope"'):
            self.assertIn(kind, INDEX_HTML)

    # 📦 apt更新・再起動対象パッケージ一覧
    def test_update_packages_list(self):
        self.assertIn("updates.packages", INDEX_HTML)
        self.assertIn("updates.reboot_packages", INDEX_HTML)
        self.assertIn('<details class="packages">', INDEX_HTML)
        self.assertIn("更新パッケージ一覧", INDEX_HTML)
        self.assertIn("再起動対象", INDEX_HTML)
        self.assertIn("esc(name || ", INDEX_HTML)
        self.assertIn("esc(version)", INDEX_HTML)

    # 🔐 HTTPSでない場合の控えめな注意
    def test_https_warning(self):
        self.assertIn('id="security-note"', INDEX_HTML)
        self.assertIn("summary.security", INDEX_HTML)
        self.assertIn("security.https === false", INDEX_HTML)
        self.assertIn("security.cookie_secure === false", INDEX_HTML)
        self.assertIn("HTTPS 接続ではありません", INDEX_HTML)

    # 🔐 再認証モーダルと1回だけの再試行
    def test_reauth_flow(self):
        self.assertIn('id="reauth-modal"', INDEX_HTML)
        self.assertIn('id="reauth-password"', INDEX_HTML)
        self.assertIn('apiJson("/api/v1/reauth", {password: input.value})',
                      INDEX_HTML)
        # 💡 apiJson が CSRF ヘッダーを付ける経路を使う
        self.assertIn('"X-CSRF-Token": csrfToken', INDEX_HTML)
        self.assertIn('e.code !== "reauth_required"', INDEX_HTML)
        self.assertIn("e.status !== 403", INDEX_HTML)
        self.assertIn("await requestReauth();", INDEX_HTML)
        # 💡 定義1件＋ターミナル作成/再接続・電源2件・完全削除・Docker操作
        self.assertEqual(INDEX_HTML.count("apiJsonWithReauth("), 10)
        self.assertIn(
            'apiJsonWithReauth("/api/v1/terminal/sessions", size)',
            INDEX_HTML)
        self.assertIn('apiJsonWithReauth("/api/v1/power/"', INDEX_HTML)
        self.assertIn('apiJsonWithReauth("/api/v1/power/cancel"',
                      INDEX_HTML)

    # 📌 プロセスのユニット列
    def test_process_unit_column(self):
        self.assertIn("<th scope=col>ユニット</th>", INDEX_HTML)
        self.assertIn("esc(p.unit || ", INDEX_HTML)

    # 🧪 埋め込みJSの構文（nodeがある場合）
    def test_embedded_js_syntax(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("node がないためJS構文確認を省略")
        for html in (INDEX_HTML, LOGIN_HTML):
            for script in re.findall(r"<script>(.*?)</script>", html,
                                     re.S):
                with tempfile.NamedTemporaryFile(
                        "w", suffix=".js", delete=False) as fh:
                    fh.write(script)
                    path = fh.name
                try:
                    result = subprocess.run(
                        [node, "--check", path],
                        capture_output=True, text=True, timeout=30)
                finally:
                    Path(path).unlink(missing_ok=True)
                self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
