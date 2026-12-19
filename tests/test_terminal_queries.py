# ------------------
# ターミナル問い合わせ応答テスト
# ------------------
"""WebターミナルのDSR/DA等の応答をNodeで実行して検証する。"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from serverportal.web import INDEX_HTML

ESC = "\u001b"


def run_harness(cases: list[str]) -> list[dict]:
    """埋め込みJSのターミナル部を切り出してNodeで実行する。"""
    script = INDEX_HTML.rsplit("<script>", 1)[1].split("</script>")[0]
    start = script.index("// ------------------\n// ターミナル")
    end = script.index("// ------------------\n// ファイルマネージャー")
    section = script[start:end]
    harness = (
        "const document = {getElementById: function () { return null; },"
        " querySelectorAll: function () { return []; }};\n"
        "const window = {addEventListener: function () {}};\n"
        "function esc(s) { return String(s); }\n"
        + section
        + "\nlet sent = [];\n"
        "sendTerminal = function (t) { sent.push(t); };\n"
        "const cases = " + json.dumps(cases) + ";\n"
        "const results = cases.map(function (text) {\n"
        "  sent = [];\n"
        "  const reply = termFeed(text);\n"
        "  return {reply: reply, sent: sent, row: termRow, col: termCol};\n"
        "});\n"
        "console.log(JSON.stringify(results));\n"
    )
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "harness.js"
        path.write_text(harness, encoding="utf-8")
        proc = subprocess.run(
            [shutil.which("node"), str(path)],
            capture_output=True, text=True, timeout=30, check=False)
    if proc.returncode != 0:
        raise AssertionError(f"node実行失敗: {proc.stderr}")
    return json.loads(proc.stdout)


@unittest.skipUnless(shutil.which("node"), "node がありません")
class TerminalQueryTest(unittest.TestCase):
    # ------------------
    # DSR（カーソル位置報告）
    # ------------------
    def test_dsr_at_start_and_after_text(self):
        results = run_harness([
            f"{ESC}[6n",
            f"hello{ESC}[6n",
            f"\r\n$ {ESC}[6n",
        ])
        self.assertEqual(results[0]["reply"], f"{ESC}[1;1R")
        self.assertEqual(results[0]["sent"], [f"{ESC}[1;1R"])
        self.assertEqual(results[1]["reply"], f"{ESC}[1;6R")
        self.assertEqual(results[2]["reply"], f"{ESC}[2;3R")

    def test_dsr_split_across_chunks(self):
        results = run_harness([f"{ESC}[6", "n"])
        self.assertEqual(results[0]["reply"], "")
        self.assertEqual(results[1]["reply"], f"{ESC}[1;1R")

    def test_dsr_wide_chars(self):
        results = run_harness([f"あいう{ESC}[6n"])
        self.assertEqual(results[0]["reply"], f"{ESC}[1;7R")
        self.assertEqual(results[0]["col"], 6)

    def test_dsr_after_cursor_moves(self):
        results = run_harness([
            f"abcdef{ESC}[3D{ESC}[6n",
            f"{ESC}[2B{ESC}[6n",
            f"{ESC}7xyz{ESC}8{ESC}[6n",
        ])
        self.assertEqual(results[0]["reply"], f"{ESC}[1;4R")
        self.assertEqual(results[1]["reply"], f"{ESC}[3;4R")
        self.assertEqual(results[2]["reply"], f"{ESC}[3;4R")

    # ------------------
    # DA・状態問い合わせ
    # ------------------
    def test_device_attributes_and_status(self):
        results = run_harness([
            f"{ESC}[c{ESC}[>c{ESC}[=c",
            f"{ESC}[5n{ESC}[?6n{ESC}[?15n",
            f"{ESC}Z",
        ])
        self.assertEqual(
            results[0]["reply"],
            f"{ESC}[?62;22c{ESC}[>0;0;0c{ESC}P!|00000000{ESC}\\")
        self.assertEqual(
            results[1]["reply"],
            f"{ESC}[0n{ESC}[?1;1;1R{ESC}[?13n")
        self.assertEqual(results[2]["reply"], f"{ESC}[?62;22c")

    # ------------------
    # その他の問い合わせ
    # ------------------
    def test_misc_queries(self):
        results = run_harness([
            f"{ESC}[>q{ESC}[?u{ESC}[18t{ESC}[?2026$p",
            f"{ESC}]11;?\a{ESC}]10;?{ESC}\\",
            f"{ESC}P+q544e{ESC}\\{ESC}P$q\"p{ESC}\\",
            f"{ESC}]52;c;?\a",
        ])
        self.assertEqual(
            results[0]["reply"],
            f"{ESC}P>|ServerPortal{ESC}\\{ESC}[?0u"
            f"{ESC}[8;24;80t{ESC}[?2026;0$y")
        self.assertEqual(
            results[1]["reply"],
            f"{ESC}]11;rgb:0d0d/1111/1717\a"
            f"{ESC}]10;rgb:e6e6/eded/f3f3{ESC}\\")
        self.assertEqual(
            results[2]["reply"],
            f"{ESC}P0+r{ESC}\\{ESC}P0$r{ESC}\\")
        self.assertEqual(results[3]["reply"], f"{ESC}]52;c;\a")

    # ------------------
    # 問い合わせでない出力は応答しない
    # ------------------
    def test_no_reply_for_plain_output(self):
        results = run_harness([
            f"{ESC}[31mred{ESC}[0m plain\r\n",
            f"{ESC}[?25l{ESC}[?2004h{ESC}]0;title\a",
        ])
        self.assertEqual(results[0]["reply"], "")
        self.assertEqual(results[0]["sent"], [])
        self.assertEqual(results[1]["reply"], "")


if __name__ == "__main__":
    unittest.main()
