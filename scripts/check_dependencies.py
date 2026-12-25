# 📌 第三者依存なしの前提検査（依存が増えたらロック整備を強制する）
"""依存宣言ファイルが無く、importが標準ライブラリだけであることを検査する。

第三者依存を足す場合は、宣言の固定・requirements.lock.txt・
ロック一致インストール・CI依存監査を同じ変更で入れて、この検査を
一致検査へ置き換えてください（CONTRIBUTING.ja.md参照）。
"""

from __future__ import annotations

import ast
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
# 💡 これらが現れたら依存宣言として扱い、ロック整備なしでは通さない
DECLARATION_FILES = (
    "pyproject.toml", "requirements.txt", "requirements-build.txt",
    "requirements-ci.txt", "requirements.lock.txt", "Pipfile",
    "Pipfile.lock", "setup.py", "setup.cfg", "poetry.lock", "uv.lock",
)
# 💡 検査対象の本体パッケージ（テストは対象外）
SOURCE_DIRS = ("serverguard", "serverportal")


def main() -> int:
    found = [name for name in DECLARATION_FILES if (ROOT / name).exists()]
    if found:
        raise SystemExit(
            "依存宣言ファイルがあります: " + ", ".join(found)
            + "（ロック固定とCI依存監査を入れてください）")
    stdlib = set(sys.stdlib_module_names)
    imported: set[str] = set()
    files = 0
    for dirname in SOURCE_DIRS:
        for path in sorted((ROOT / dirname).rglob("*.py")):
            files += 1
            tree = ast.parse(path.read_text("utf-8"), filename=str(path))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        imported.add(alias.name.split(".")[0])
                elif isinstance(node, ast.ImportFrom):
                    if node.level == 0 and node.module:
                        imported.add(node.module.split(".")[0])
    if files == 0 or not imported:
        raise SystemExit("検査対象が読めません（空回り防止）")
    external = sorted(
        name for name in imported
        if name not in stdlib and name not in SOURCE_DIRS
        and name != "__future__")
    if external:
        raise SystemExit(
            "標準ライブラリ外のimportがあります: " + ", ".join(external)
            + "（ロック固定とCI依存監査を入れてください）")
    print(f"dependencies ok: third-party 0件, "
          f"stdlib imports {len(imported)}件, files {files}件")
    return 0


if __name__ == "__main__":
    sys.exit(main())
