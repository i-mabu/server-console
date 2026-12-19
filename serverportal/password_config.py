# ------------------
# パスワードの安全な設定書き込み
# ------------------
"""password_hash だけを設定ファイルへ原子的に書き込む。
コメントと他の設定行は保持し、書き換え前にバックアップを作り、
ファイル権限を維持する。新設定が検証を通らない場合は書き換えない。"""

from __future__ import annotations

import os
import re
import stat
import tempfile
from datetime import datetime
from pathlib import Path

from .auth import hash_password
from .config import ConfigError, load_config

_PORTAL_HEADER_RE = re.compile(r"^\s*\[portal\]\s*(?:#.*)?$")
_TABLE_HEADER_RE = re.compile(r"^\s*\[")
_PASSWORD_LINE_RE = re.compile(r"^(\s*)password_hash\s*=.*$")


def render_with_password_hash(text: str, hashed: str) -> str:
    """設定テキストの password_hash を差し替えた文字列を返す。"""
    lines = text.splitlines()
    in_portal = False
    portal_index: int | None = None
    for i, line in enumerate(lines):
        if _PORTAL_HEADER_RE.match(line):
            in_portal = True
            portal_index = i
            continue
        if in_portal and _TABLE_HEADER_RE.match(line):
            break
        if in_portal and _PASSWORD_LINE_RE.match(line):
            lines[i] = f'password_hash = "{hashed}"'
            return "\n".join(lines) + "\n"
    if portal_index is not None:
        lines.insert(portal_index + 1, f'password_hash = "{hashed}"')
        return "\n".join(lines) + "\n"
    header = ["[portal]", f'password_hash = "{hashed}"', ""]
    return "\n".join(header + lines) + "\n"


def set_password_in_config(config_path: str | Path,
                           password: str) -> Path:
    """パスワードを設定し、バックアップのパスを返す。"""
    path = Path(config_path)
    if not path.is_file():
        raise ConfigError(
            f"設定ファイルが見つかりません: {path}"
            "（先に init-config を実行してください）")
    if len(password) < 8:
        raise ConfigError("パスワードは 8 文字以上にしてください")
    original = path.read_text(encoding="utf-8")
    mode = stat.S_IMODE(path.stat().st_mode)
    updated = render_with_password_hash(original, hash_password(password))
    stamp = datetime.now().strftime("%Y%m%d%H%M%S")
    backup = path.with_name(f"{path.name}.bak-{stamp}")
    counter = 1
    while backup.exists():
        backup = path.with_name(f"{path.name}.bak-{stamp}-{counter}")
        counter += 1
    # ------------------
    # 一時ファイルで検証してから原子的に置換
    # ------------------
    fd, tmp_name = tempfile.mkstemp(
        dir=str(path.parent), prefix=path.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(updated)
            fh.flush()
            os.fsync(fh.fileno())
        os.chmod(tmp_name, mode)
        load_config(tmp_name)
        backup.write_text(original, encoding="utf-8")
        os.chmod(backup, mode)
        os.replace(tmp_name, path)
    except BaseException:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise
    return backup
