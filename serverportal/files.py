# 📁 ファイルマネージャー（バックエンド）
"""設定されたルート配下だけを操作するファイルマネージャー。

パスはルートからの相対 POSIX 形式（"" はルート自体）で受け取り、
実パスは返さない。すべての操作で realpath 検証を行い、``../`` や
シンボリックリンク経由でルート外へ出るアクセスを拒否する。ただし
リンク自体の削除・リネームは、リンク先を辿らずリンク自体を対象
として許可する。書き込みは同一ディレクトリ内の一時ファイルから
``os.replace`` する原子書込で行う。
"""

from __future__ import annotations

import errno
import grp
import os
import pwd
import shutil
import stat
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any

# 🧩 定数
_TRASH_DIR_NAME = ".serverportal-trash"
_TMP_PREFIX = ".serverportal-tmp-"
_SORTS = ("name", "size", "mtime")
# 🖼️ 画像プレビュー対象（拡張子とマジックバイトの両方で確認）
_IMAGE_TYPES = {
    ".png": ("image/png", b"\x89PNG\r\n\x1a\n"),
    ".jpg": ("image/jpeg", b"\xff\xd8\xff"),
    ".jpeg": ("image/jpeg", b"\xff\xd8\xff"),
    ".gif": ("image/gif", b"GIF8"),
    ".webp": ("image/webp", b"RIFF"),
    ".bmp": ("image/bmp", b"BM"),
}
_PREVIEW_MAX_BYTES = 8 * 1024 * 1024
_SEARCH_MAX_RESULTS = 200
_SEARCH_MAX_VISITED = 20000


# ⚠️ 例外
class FileError(Exception):
    """ファイル操作エラー。HTTP ステータス相当の ``status`` を持つ。"""

    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.message = message


# ⚠️ OS エラーの変換
def _os_error(exc: OSError, rel: str) -> FileError:
    """OSError を FileError に変換する。実パスは含めない。"""
    label = f": {rel}" if rel else ""
    if isinstance(exc, PermissionError):
        return FileError(403, f"権限がありません{label}")
    if isinstance(exc, FileNotFoundError):
        return FileError(404, f"見つかりません{label}")
    if isinstance(exc, FileExistsError):
        return FileError(409, f"既に存在します{label}")
    if isinstance(exc, (IsADirectoryError, NotADirectoryError)):
        return FileError(400, f"ファイルとディレクトリの区別が不正です{label}")
    return FileError(500, f"ファイル操作に失敗しました{label}")


# 📁 ファイルマネージャー本体
class FileManager:
    """cfg の ``roots`` 配下に閉じたファイル操作を提供する。

    cfg キー: ``enabled`` / ``roots``（絶対パスのリスト）/
    ``allow_write`` / ``max_upload_bytes`` / ``max_edit_bytes`` /
    ``trash``。``enabled`` が偽なら全操作を 403 で拒否する。
    """

    def __init__(self, cfg: dict[str, Any]) -> None:
        if not isinstance(cfg, dict):
            raise ValueError("files 設定はテーブルである必要があります")
        self.enabled = bool(cfg.get("enabled", False))
        self.allow_write = bool(cfg.get("allow_write", False))
        self.trash = bool(cfg.get("trash", True))
        self.max_upload_bytes = self._limit(
            cfg.get("max_upload_bytes", 10 * 1024 * 1024),
            "max_upload_bytes")
        self.max_edit_bytes = self._limit(
            cfg.get("max_edit_bytes", 1024 * 1024), "max_edit_bytes")
        roots = cfg.get("roots", [])
        if not isinstance(roots, list) \
                or not all(isinstance(r, str) for r in roots):
            raise ValueError("files.roots は文字列の配列にしてください")
        self._roots: list[tuple[Path, str]] = []
        for root in roots:
            if not root or "\x00" in root or not os.path.isabs(root):
                raise ValueError(
                    "files.roots は絶対パスで指定してください")
            real = Path(os.path.realpath(root))
            base = os.path.basename(root.rstrip("/")) or "/"
            self._roots.append((real, base))

    # ⚙️ 設定値の検証
    @staticmethod
    def _limit(value: Any, key: str) -> int:
        if isinstance(value, bool) or not isinstance(value, int) \
                or value < 0:
            raise ValueError(f"files.{key} は 0 以上の整数にしてください")
        return value

    # 📌 共通チェック
    def _require_enabled(self) -> None:
        if not self.enabled:
            raise FileError(403, "ファイルマネージャーは無効です")

    def _require_write(self) -> None:
        self._require_enabled()
        if not self.allow_write:
            raise FileError(403, "ファイルの書き込みは許可されていません")

    def _root(self, root_id: Any) -> Path:
        self._require_enabled()
        if isinstance(root_id, bool) or not isinstance(root_id, int) \
                or not 0 <= root_id < len(self._roots):
            raise FileError(404, "ルートが見つかりません")
        return self._roots[root_id][0]

    # 📁 ルート一覧（実パスは返さない）
    def roots_info(self) -> list[dict[str, Any]]:
        self._require_enabled()
        used: set[str] = set()
        info: list[dict[str, Any]] = []
        for root_id, (_real, base) in enumerate(self._roots):
            name = base
            suffix = 2
            while name in used:
                name = f"{base} ({suffix})"
                suffix += 1
            used.add(name)
            info.append({"id": root_id, "name": name,
                         "path": str(_real)})
        return info

    # 📁 相対パスの正規化
    @staticmethod
    def _components(path: Any) -> list[str]:
        """相対 POSIX パスを要素列へ正規化する。

        ``.`` と空要素は落とし、``..`` は仮想ツリー上で 1 つ戻る。
        ルートより上へ戻ろうとしたら 403、絶対パスは 403、
        NUL や文字列以外は 400 で拒否する。
        """
        if not isinstance(path, str):
            raise FileError(400, "パスは文字列で指定してください")
        if "\x00" in path:
            raise FileError(400, "パスに NUL 文字は使えません")
        if path.startswith("/"):
            raise FileError(403, "絶対パスは指定できません")
        components: list[str] = []
        for part in path.split("/"):
            if part in ("", "."):
                continue
            if part == "..":
                if not components:
                    raise FileError(403, "ルートの外へはアクセスできません")
                components.pop()
                continue
            components.append(part)
        return components

    @staticmethod
    def _rel(components: list[str]) -> str:
        return "/".join(components)

    # 🧭 ルート内包チェック
    @staticmethod
    def _inside(root: Path, real: Path) -> bool:
        return real == root or root in real.parents

    def _resolve_follow(self, root: Path,
                        components: list[str]) -> Path:
        """リンクを辿った実パスを返し、ルート外なら 403。"""
        joined = root.joinpath(*components) if components else root
        real = Path(os.path.realpath(joined))
        if not self._inside(root, real):
            raise FileError(403, "ルートの外へはアクセスできません")
        return real

    def _resolve_parent(self, root: Path,
                        components: list[str]) -> tuple[Path, Path]:
        """末尾要素の親を実パス解決し、(親実パス, 対象パス) を返す。

        対象自体は辿らないため、末尾がリンクでもリンク自体を指す。
        親がリンク経由でルート外へ出る場合は 403。
        """
        parent_components, name = components[:-1], components[-1]
        parent_joined = root.joinpath(*parent_components) \
            if parent_components else root
        parent_real = Path(os.path.realpath(parent_joined))
        if not self._inside(root, parent_real):
            raise FileError(403, "ルートの外へはアクセスできません")
        if not parent_real.exists():
            raise FileError(
                404, f"親ディレクトリが見つかりません: "
                     f"{self._rel(parent_components)}")
        if not parent_real.is_dir():
            raise FileError(
                400, f"親がディレクトリではありません: "
                     f"{self._rel(parent_components)}")
        return parent_real, parent_real / name

    # 📌 一覧
    def list(self, root_id: Any, path: str = "",
             show_hidden: bool = False,
             sort: str = "name") -> dict[str, Any]:
        root = self._root(root_id)
        if sort not in _SORTS:
            raise FileError(400, "sort は name / size / mtime の"
                                 "いずれかにしてください")
        components = self._components(path)
        rel = self._rel(components)
        real = self._resolve_follow(root, components)
        if not real.exists():
            raise FileError(404, f"見つかりません: {rel}")
        if not real.is_dir():
            raise FileError(400, f"ディレクトリではありません: {rel}")
        entries: list[dict[str, Any]] = []
        try:
            with os.scandir(real) as scan:
                for entry in scan:
                    hidden = entry.name.startswith(".")
                    if hidden and not show_hidden:
                        continue
                    entries.append(self._entry_info(entry, hidden))
        except OSError as exc:
            raise _os_error(exc, rel) from exc
        entries.sort(key=lambda e: self._sort_key(e, sort))
        parent = self._rel(components[:-1]) if components else None
        return {"root": root_id, "path": rel, "parent": parent,
                "entries": entries}

    # 📌 一覧の 1 件分
    @staticmethod
    def _entry_info(entry: os.DirEntry[str],
                    hidden: bool) -> dict[str, Any]:
        info = entry.stat(follow_symlinks=False)
        link_target_type: str | None = None
        if entry.is_symlink():
            entry_type = "symlink"
            try:
                target = entry.stat(follow_symlinks=True)
            except OSError:
                target = None
            if target is not None:
                if stat.S_ISDIR(target.st_mode):
                    link_target_type = "dir"
                elif stat.S_ISREG(target.st_mode):
                    link_target_type = "file"
                else:
                    link_target_type = "other"
        elif stat.S_ISDIR(info.st_mode):
            entry_type = "dir"
        elif stat.S_ISREG(info.st_mode):
            entry_type = "file"
        else:
            entry_type = "other"
        try:
            owner = pwd.getpwuid(info.st_uid).pw_name
        except (KeyError, OSError):
            owner = str(info.st_uid)
        try:
            group = grp.getgrgid(info.st_gid).gr_name
        except (KeyError, OSError):
            group = str(info.st_gid)
        children = None
        if entry_type == "dir":
            try:
                with os.scandir(entry.path) as scan:
                    children = sum(1 for _ in scan)
            except OSError:
                children = None
        return {
            "name": entry.name,
            "owner": owner,
            "group": group,
            "children": children,
            "type": entry_type,
            "size": 0 if entry_type == "dir" else info.st_size,
            "mtime": info.st_mtime,
            "mode": stat.filemode(info.st_mode)[1:],
            "hidden": hidden,
            "link_target_type": link_target_type,
        }

    # 📁 並び順（ディレクトリ優先）
    @staticmethod
    def _sort_key(entry: dict[str, Any], sort: str) -> tuple:
        group = 0 if entry["type"] == "dir" else 1
        name_key = (entry["name"].casefold(), entry["name"])
        if sort == "size":
            return (group, -entry["size"], *name_key)
        if sort == "mtime":
            return (group, -entry["mtime"], *name_key)
        return (group, *name_key)

    # 📁 テキスト読み込み
    def read_text(self, root_id: Any, path: str) -> dict[str, Any]:
        root = self._root(root_id)
        components = self._components(path)
        rel = self._rel(components)
        if not components:
            raise FileError(400, "ルート自体は読み込めません")
        real = self._resolve_follow(root, components)
        if not real.exists():
            raise FileError(404, f"見つかりません: {rel}")
        if real.is_dir():
            raise FileError(400, f"ディレクトリは読み込めません: {rel}")
        if not real.is_file():
            raise FileError(400, f"通常ファイルではありません: {rel}")
        try:
            info = real.stat()
            if info.st_size > self.max_edit_bytes:
                raise FileError(
                    413, f"編集上限（{self.max_edit_bytes} バイト）を"
                         f"超えています: {rel}")
            data = real.read_bytes()
        except FileError:
            raise
        except OSError as exc:
            raise _os_error(exc, rel) from exc
        if len(data) > self.max_edit_bytes:
            raise FileError(
                413, f"編集上限（{self.max_edit_bytes} バイト）を"
                     f"超えています: {rel}")
        if b"\x00" in data:
            raise FileError(415, f"バイナリファイルは編集できません: {rel}")
        try:
            content = data.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise FileError(
                415, f"UTF-8 テキストではありません: {rel}") from exc
        return {"path": rel, "content": content, "size": len(data),
                "mtime": info.st_mtime}

    # 🔍 再帰検索（名前の部分一致、上限つき）
    def search(self, root_id: Any, path: str, query: str,
               show_hidden: bool = False) -> dict[str, Any]:
        root = self._root(root_id)
        if not isinstance(query, str) or not query.strip():
            raise FileError(400, "検索語を入力してください")
        needle = query.strip().casefold()
        if len(needle) > 200:
            raise FileError(400, "検索語が長すぎます")
        components = self._components(path)
        base = self._resolve_follow(root, components)
        if not base.is_dir():
            raise FileError(400, "検索開始位置がディレクトリではありません")
        results: list[dict[str, Any]] = []
        visited = 0
        truncated = False
        stack: list[tuple[Path, list[str]]] = [(base, components)]
        while stack and not truncated:
            current, current_components = stack.pop()
            try:
                with os.scandir(current) as scan:
                    entries = sorted(scan, key=lambda e: e.name)
            except OSError:
                continue
            for entry in entries:
                visited += 1
                if visited > _SEARCH_MAX_VISITED:
                    truncated = True
                    break
                hidden = entry.name.startswith(".")
                if hidden and not show_hidden:
                    continue
                entry_components = [*current_components, entry.name]
                if needle in entry.name.casefold():
                    try:
                        info = self._entry_info(entry, hidden)
                    except OSError:
                        continue
                    info["path"] = self._rel(entry_components)
                    results.append(info)
                    if len(results) >= _SEARCH_MAX_RESULTS:
                        truncated = True
                        break
                # 🧭 リンク先は辿らない（ルート外脱出と循環の防止）
                try:
                    if entry.is_dir(follow_symlinks=False):
                        stack.append((Path(entry.path),
                                      entry_components))
                except OSError:
                    continue
        return {"query": query.strip(), "results": results,
                "truncated": truncated}

    # 📌 大きいファイルの末尾表示（ログ確認用、編集不可）
    def read_tail(self, root_id: Any, path: str,
                  tail_bytes: int = 65536) -> dict[str, Any]:
        root = self._root(root_id)
        components = self._components(path)
        rel = self._rel(components)
        if not components:
            raise FileError(400, "ルート自体は読み込めません")
        if isinstance(tail_bytes, bool) \
                or not isinstance(tail_bytes, int):
            raise FileError(400, "tail_bytes は整数にしてください")
        tail_bytes = max(1024, min(tail_bytes, 1024 * 1024))
        real = self._resolve_follow(root, components)
        if not real.is_file():
            raise FileError(400, f"通常ファイルではありません: {rel}")
        try:
            info = real.stat()
            start = max(0, info.st_size - tail_bytes)
            with real.open("rb") as fh:
                fh.seek(start)
                data = fh.read(tail_bytes)
        except OSError as exc:
            raise _os_error(exc, rel) from exc
        if b"\x00" in data:
            raise FileError(415, f"バイナリファイルは表示できません: {rel}")
        content = data.decode("utf-8", "replace")
        if start > 0:
            _partial, _sep, content = content.partition("\n")
        return {"path": rel, "content": content, "size": info.st_size,
                "mtime": info.st_mtime, "truncated": start > 0}

    # 🖼️ 画像プレビュー対象（形式とサイズを確認）
    def preview_target(self, root_id: Any,
                       path: str) -> tuple[Path, str, int, str]:
        target, filename, size = self.download_target(root_id, path)
        ext = os.path.splitext(filename)[1].casefold()
        spec = _IMAGE_TYPES.get(ext)
        if spec is None:
            raise FileError(415, "画像プレビュー対象ではありません")
        if size > _PREVIEW_MAX_BYTES:
            raise FileError(413, "プレビュー上限（8MiB）を超えています")
        try:
            with target.open("rb") as fh:
                head = fh.read(16)
        except OSError as exc:
            raise _os_error(exc, path) from exc
        content_type, magic = spec
        if not head.startswith(magic) or (
                ext == ".webp" and head[8:12] != b"WEBP"):
            raise FileError(415, "画像形式が拡張子と一致しません")
        return target, filename, size, content_type

    # 📌 ダウンロード対象
    def download_target(self, root_id: Any,
                        path: str) -> tuple[Path, str, int]:
        root = self._root(root_id)
        components = self._components(path)
        rel = self._rel(components)
        if not components:
            raise FileError(400, "ルート自体はダウンロードできません")
        real = self._resolve_follow(root, components)
        if not real.exists():
            raise FileError(404, f"見つかりません: {rel}")
        if real.is_dir():
            raise FileError(
                400, f"ディレクトリはダウンロードできません: {rel}")
        if not real.is_file():
            raise FileError(400, f"通常ファイルではありません: {rel}")
        try:
            size = real.stat().st_size
        except OSError as exc:
            raise _os_error(exc, rel) from exc
        return real, components[-1], size

    # 📁 書き込み先の決定（リンク末尾の扱い）
    def _dest_file(self, root: Path, parent_real: Path, name: str,
                   rel: str, overwrite: bool) -> tuple[Path, int | None]:
        """書込先実パスと保持すべき mode（新規なら None）を返す。

        末尾がルート内ファイルへのリンクならリンク先へ書き、ルート外
        へのリンクなら 403。リンク先が無い（壊れたリンク）場合は
        上書き指定時にリンク自体を置き換える。
        """
        target = parent_real / name
        if not os.path.lexists(target):
            return target, None
        if target.is_symlink():
            real = Path(os.path.realpath(target))
            if not self._inside(root, real):
                raise FileError(403, "ルートの外へはアクセスできません")
            if not overwrite:
                raise FileError(409, f"既に存在します: {rel}")
            if not real.exists():
                return target, None
            if real.is_dir():
                raise FileError(400, f"ディレクトリには書けません: {rel}")
            if not real.is_file():
                raise FileError(400, f"通常ファイルではありません: {rel}")
            return real, stat.S_IMODE(real.stat().st_mode)
        if target.is_dir():
            raise FileError(400, f"ディレクトリには書けません: {rel}")
        if not target.is_file():
            raise FileError(400, f"通常ファイルではありません: {rel}")
        if not overwrite:
            raise FileError(409, f"既に存在します: {rel}")
        return target, stat.S_IMODE(target.stat().st_mode)

    # 📌 原子書込
    @staticmethod
    def _atomic_write(dest: Path, data: bytes,
                      mode: int | None, rel: str) -> float:
        tmp_name: str | None = None
        try:
            with tempfile.NamedTemporaryFile(
                    mode="wb", dir=str(dest.parent),
                    prefix=_TMP_PREFIX, delete=False) as tmp:
                tmp_name = tmp.name
                tmp.write(data)
                tmp.flush()
                os.fsync(tmp.fileno())
            os.chmod(tmp_name, 0o644 if mode is None else mode)
            os.replace(tmp_name, dest)
            tmp_name = None
            return dest.stat().st_mtime
        except OSError as exc:
            raise _os_error(exc, rel) from exc
        finally:
            if tmp_name is not None:
                try:
                    os.unlink(tmp_name)
                except OSError:
                    pass

    # 📁 テキスト書き込み
    def write_text(self, root_id: Any, path: str, content: str,
                   overwrite: bool = False) -> dict[str, Any]:
        self._require_write()
        root = self._root(root_id)
        if not isinstance(content, str):
            raise FileError(400, "content は文字列で指定してください")
        data = content.encode("utf-8")
        if len(data) > self.max_edit_bytes:
            raise FileError(
                413, f"編集上限（{self.max_edit_bytes} バイト）を"
                     "超えています")
        components = self._components(path)
        rel = self._rel(components)
        if not components:
            raise FileError(400, "ルート自体には書けません")
        parent_real, _target = self._resolve_parent(root, components)
        dest, mode = self._dest_file(
            root, parent_real, components[-1], rel, overwrite)
        mtime = self._atomic_write(dest, data, mode, rel)
        return {"path": rel, "size": len(data), "mtime": mtime}

    # 📌 アップロード
    def upload(self, root_id: Any, path: str, filename: str,
               data: bytes, overwrite: bool = False) -> dict[str, Any]:
        self._require_write()
        root = self._root(root_id)
        name = self._sanitize_filename(filename)
        if not isinstance(data, (bytes, bytearray, memoryview)):
            raise FileError(400, "data はバイト列で指定してください")
        payload = bytes(data)
        if len(payload) > self.max_upload_bytes:
            raise FileError(
                413, f"アップロード上限（{self.max_upload_bytes} バイト）"
                     "を超えています")
        components = self._components(path)
        dir_rel = self._rel(components)
        dir_real = self._resolve_follow(root, components)
        if not dir_real.exists():
            raise FileError(404, f"見つかりません: {dir_rel}")
        if not dir_real.is_dir():
            raise FileError(
                400, f"ディレクトリではありません: {dir_rel}")
        rel = f"{dir_rel}/{name}" if dir_rel else name
        dest, mode = self._dest_file(root, dir_real, name, rel, overwrite)
        mtime = self._atomic_write(dest, payload, mode, rel)
        return {"path": rel, "name": name, "size": len(payload),
                "mtime": mtime}

    # 📁 ファイル名のサニタイズ
    @staticmethod
    def _sanitize_filename(filename: Any) -> str:
        if not isinstance(filename, str) or not filename \
                or filename in (".", "..") \
                or "/" in filename or "\\" in filename \
                or "\x00" in filename:
            raise FileError(400, "ファイル名が不正です")
        return filename

    # 📌 コピー（同一ルート内、上書きなし）
    def copy(self, root_id: Any, path: str,
             new_path: str) -> dict[str, Any]:
        self._require_write()
        root = self._root(root_id)
        components = self._components(path)
        new_components = self._components(new_path)
        rel = self._rel(components)
        new_rel = self._rel(new_components)
        if not components or not new_components:
            raise FileError(400, "ルート自体はコピーできません")
        _src_parent, source = self._resolve_parent(root, components)
        if not os.path.lexists(source):
            raise FileError(404, f"見つかりません: {rel}")
        dest_parent, dest = self._resolve_parent(root, new_components)
        if os.path.lexists(dest):
            raise FileError(409, f"コピー先が既に存在します: {new_rel}")
        if source.is_dir() and not source.is_symlink():
            if dest_parent == source or source in dest_parent.parents:
                raise FileError(
                    400, "ディレクトリを自分自身の中へはコピーできません")
        try:
            if source.is_symlink():
                # 🧭 リンクは辿らずリンク自体を複製する
                os.symlink(os.readlink(source), dest)
            elif source.is_dir():
                shutil.copytree(source, dest, symlinks=True)
            elif source.is_file():
                shutil.copy2(source, dest)
            else:
                raise FileError(400, f"通常ファイルではありません: {rel}")
        except FileError:
            raise
        except OSError as exc:
            raise _os_error(exc, rel) from exc
        return {"path": new_rel, "old_path": rel}

    # 📁 ディレクトリ作成
    def mkdir(self, root_id: Any, path: str) -> dict[str, Any]:
        self._require_write()
        root = self._root(root_id)
        components = self._components(path)
        rel = self._rel(components)
        if not components:
            raise FileError(409, "ルートは既に存在します")
        _parent_real, target = self._resolve_parent(root, components)
        if os.path.lexists(target):
            raise FileError(409, f"既に存在します: {rel}")
        try:
            os.mkdir(target, 0o755)
        except OSError as exc:
            raise _os_error(exc, rel) from exc
        return {"path": rel}

    # 🧭 リネーム・移動（同一ルート内）
    def rename(self, root_id: Any, path: str,
               new_path: str) -> dict[str, Any]:
        self._require_write()
        root = self._root(root_id)
        components = self._components(path)
        new_components = self._components(new_path)
        rel = self._rel(components)
        new_rel = self._rel(new_components)
        if not components:
            raise FileError(400, "ルート自体は移動できません")
        if not new_components:
            raise FileError(400, "移動先にルート自体は指定できません")
        _src_parent, source = self._resolve_parent(root, components)
        if not os.path.lexists(source):
            raise FileError(404, f"見つかりません: {rel}")
        dest_parent, dest = self._resolve_parent(root, new_components)
        if os.path.lexists(dest):
            raise FileError(409, f"移動先が既に存在します: {new_rel}")
        if source.is_dir() and not source.is_symlink():
            if dest_parent == source or source in dest_parent.parents:
                raise FileError(
                    400, "ディレクトリを自分自身の中へは移動できません")
        try:
            os.rename(source, dest)
        except OSError as exc:
            raise _os_error(exc, rel) from exc
        return {"path": new_rel, "old_path": rel}

    # 📌 削除（ゴミ箱／完全削除）
    def delete(self, root_id: Any, path: str,
               recursive: bool = False,
               permanent: bool = False) -> dict[str, Any]:
        self._require_write()
        root = self._root(root_id)
        components = self._components(path)
        rel = self._rel(components)
        if not components:
            raise FileError(400, "ルート自体は削除できません")
        _parent_real, target = self._resolve_parent(root, components)
        if not os.path.lexists(target):
            raise FileError(404, f"見つかりません: {rel}")
        is_dir = target.is_dir() and not target.is_symlink()
        if is_dir and not recursive:
            try:
                with os.scandir(target) as scan:
                    nonempty = next(scan, None) is not None
            except OSError as exc:
                raise _os_error(exc, rel) from exc
            if nonempty:
                raise FileError(
                    409, f"空でないディレクトリです（recursive が必要）: "
                         f"{rel}")
        in_trash = components[0] == _TRASH_DIR_NAME
        if self.trash and not permanent and not in_trash:
            trash_rel = self._move_to_trash(root, target, components[-1],
                                            rel)
            return {"trashed": True, "path": rel,
                    "trash_path": trash_rel}
        self._delete_permanent(target, is_dir, recursive, rel)
        return {"trashed": False, "path": rel, "trash_path": None}

    # 🔧 完全削除の実処理
    @staticmethod
    def _delete_permanent(target: Path, is_dir: bool,
                          recursive: bool, rel: str) -> None:
        try:
            if is_dir and recursive:
                shutil.rmtree(target)
            elif is_dir:
                os.rmdir(target)
            else:
                os.unlink(target)
        except OSError as exc:
            raise _os_error(exc, rel) from exc

    # 📌 ゴミ箱への移動
    def _move_to_trash(self, root: Path, target: Path, name: str,
                       rel: str) -> str:
        trash_dir = root / _TRASH_DIR_NAME
        try:
            if os.path.lexists(trash_dir):
                if trash_dir.is_symlink() or not trash_dir.is_dir():
                    raise FileError(
                        403, "ゴミ箱ディレクトリが不正なため"
                             "移動できません")
            else:
                os.mkdir(trash_dir, 0o755)
        except FileError:
            raise
        except OSError as exc:
            raise _os_error(exc, rel) from exc
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        candidate = f"{stamp}-{name}"
        suffix = 2
        while os.path.lexists(trash_dir / candidate):
            candidate = f"{stamp}-{name}-{suffix}"
            suffix += 1
        dest = trash_dir / candidate
        try:
            os.rename(target, dest)
        except OSError as exc:
            if exc.errno != errno.EXDEV:
                raise _os_error(exc, rel) from exc
            self._move_cross_device(target, dest, rel)
        return f"{_TRASH_DIR_NAME}/{candidate}"

    # 📌 別デバイス間の移動（マウント跨ぎ）
    @staticmethod
    def _move_cross_device(target: Path, dest: Path, rel: str) -> None:
        try:
            if target.is_symlink():
                os.symlink(os.readlink(target), dest)
                os.unlink(target)
            else:
                shutil.move(str(target), str(dest))
        except OSError as exc:
            raise _os_error(exc, rel) from exc
