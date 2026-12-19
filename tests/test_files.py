# ------------------
# ファイルマネージャー テスト
# ------------------
"""一覧・読み書き・アップロード・削除と、パス走査やシンボリック
リンク経由のルート外脱出拒否を検証する。"""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from serverportal.files import FileError, FileManager


# ------------------
# テスト基盤
# ------------------
class FileManagerTestBase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        base = Path(self._tmp.name)
        self.root = base / "root"
        self.root.mkdir()
        self.outside = base / "outside"
        self.outside.mkdir()
        (self.outside / "secret.txt").write_text(
            "秘密", encoding="utf-8")
        self.fm = self.make_manager()

    def tearDown(self):
        self._tmp.cleanup()

    def make_manager(self, **overrides):
        cfg = {
            "enabled": True,
            "roots": [str(self.root)],
            "allow_write": True,
            "max_upload_bytes": 1024,
            "max_edit_bytes": 1024,
            "trash": True,
        }
        cfg.update(overrides)
        return FileManager(cfg)

    def assert_status(self, status, func, *args, **kwargs):
        with self.assertRaises(FileError) as caught:
            func(*args, **kwargs)
        self.assertEqual(caught.exception.status, status)
        return caught.exception

    def write_file(self, rel, content="内容"):
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return path


# ------------------
# ルート情報と一覧
# ------------------
class RootsAndListTest(FileManagerTestBase):
    def test_roots_info_hides_real_path_and_dedupes_names(self):
        other = Path(self._tmp.name) / "elsewhere" / "root"
        other.mkdir(parents=True)
        third = Path(self._tmp.name) / "third" / "root"
        third.mkdir(parents=True)
        fm = self.make_manager(
            roots=[str(self.root), str(other), str(third)])
        info = fm.roots_info()
        self.assertEqual([r["id"] for r in info], [0, 1, 2])
        self.assertEqual([r["name"] for r in info],
                         ["root", "root (2)", "root (3)"])
        self.assertNotIn(str(self.root), str(info))

    def test_disabled_rejects_everything(self):
        fm = self.make_manager(enabled=False)
        self.assert_status(403, fm.roots_info)
        self.assert_status(403, fm.list, 0)
        self.assert_status(403, fm.read_text, 0, "a.txt")

    def test_list_entries_and_hidden(self):
        self.write_file("b.txt", "bb")
        self.write_file("a.txt", "a")
        (self.root / "sub").mkdir()
        self.write_file(".hidden", "h")
        os.symlink("a.txt", self.root / "link.txt")
        os.symlink("nowhere", self.root / "broken")

        result = self.fm.list(0)
        self.assertEqual(result["root"], 0)
        self.assertEqual(result["path"], "")
        self.assertIsNone(result["parent"])
        names = [e["name"] for e in result["entries"]]
        self.assertEqual(names,
                         ["sub", "a.txt", "b.txt", "broken", "link.txt"])
        by_name = {e["name"]: e for e in result["entries"]}
        self.assertEqual(by_name["sub"]["type"], "dir")
        self.assertEqual(by_name["a.txt"]["type"], "file")
        self.assertEqual(by_name["a.txt"]["size"], 1)
        self.assertEqual(len(by_name["a.txt"]["mode"]), 9)
        self.assertFalse(by_name["a.txt"]["hidden"])
        self.assertIsNone(by_name["a.txt"]["link_target_type"])
        self.assertEqual(by_name["link.txt"]["type"], "symlink")
        self.assertEqual(by_name["link.txt"]["link_target_type"], "file")
        self.assertIsNone(by_name["broken"]["link_target_type"])

        shown = self.fm.list(0, show_hidden=True)
        hidden = [e for e in shown["entries"] if e["hidden"]]
        self.assertEqual([e["name"] for e in hidden], [".hidden"])

    def test_list_sort_size_and_mtime_dirs_first(self):
        self.write_file("small.txt", "x")
        self.write_file("large.txt", "x" * 100)
        self.write_file("mid.txt", "x" * 10)
        (self.root / "zdir").mkdir()
        os.utime(self.root / "small.txt", (3000, 3000))
        os.utime(self.root / "large.txt", (1000, 1000))
        os.utime(self.root / "mid.txt", (2000, 2000))

        by_size = [e["name"] for e in self.fm.list(0, sort="size")
                   ["entries"]]
        self.assertEqual(by_size,
                         ["zdir", "large.txt", "mid.txt", "small.txt"])
        by_mtime = [e["name"] for e in self.fm.list(0, sort="mtime")
                    ["entries"]]
        self.assertEqual(by_mtime,
                         ["zdir", "small.txt", "mid.txt", "large.txt"])
        self.assert_status(400, self.fm.list, 0, sort="bogus")

    def test_list_subdir_parent_and_errors(self):
        self.write_file("sub/inner.txt")
        result = self.fm.list(0, "sub")
        self.assertEqual(result["path"], "sub")
        self.assertEqual(result["parent"], "")
        self.assertEqual([e["name"] for e in result["entries"]],
                         ["inner.txt"])
        self.assert_status(404, self.fm.list, 0, "missing")
        self.assert_status(400, self.fm.list, 0, "sub/inner.txt")
        self.assert_status(404, self.fm.list, 99)


# ------------------
# 読み書きとダウンロード
# ------------------
class ReadWriteTest(FileManagerTestBase):
    def test_read_write_and_overwrite(self):
        result = self.fm.write_text(0, "new.txt", "こんにちは")
        self.assertEqual(result["path"], "new.txt")
        self.assertEqual(result["size"],
                         len("こんにちは".encode("utf-8")))
        read = self.fm.read_text(0, "new.txt")
        self.assertEqual(read["content"], "こんにちは")
        self.assertEqual(read["path"], "new.txt")

        self.assert_status(409, self.fm.write_text, 0, "new.txt", "上書き")
        self.fm.write_text(0, "new.txt", "上書き済み", overwrite=True)
        self.assertEqual(self.fm.read_text(0, "new.txt")["content"],
                         "上書き済み")

    def test_write_preserves_mode_and_requires_parent(self):
        path = self.write_file("mode.txt", "旧")
        os.chmod(path, 0o640)
        self.fm.write_text(0, "mode.txt", "新", overwrite=True)
        self.assertEqual(path.stat().st_mode & 0o777, 0o640)
        self.assert_status(404, self.fm.write_text, 0,
                           "missing/dir/file.txt", "x")
        self.assert_status(400, self.fm.write_text, 0, "", "x")
        (self.root / "adir").mkdir()
        self.assert_status(400, self.fm.write_text, 0, "adir", "x",
                           overwrite=True)

    def test_read_errors_binary_and_limits(self):
        self.assert_status(404, self.fm.read_text, 0, "missing.txt")
        (self.root / "adir").mkdir()
        self.assert_status(400, self.fm.read_text, 0, "adir")
        (self.root / "bin.dat").write_bytes(b"a\x00b")
        self.assert_status(415, self.fm.read_text, 0, "bin.dat")
        (self.root / "sjis.txt").write_bytes("あ".encode("shift_jis"))
        self.assert_status(415, self.fm.read_text, 0, "sjis.txt")

        fm = self.make_manager(max_edit_bytes=4)
        self.write_file("big.txt", "12345")
        self.assert_status(413, fm.read_text, 0, "big.txt")
        self.assert_status(413, fm.write_text, 0, "out.txt", "12345")
        self.assertFalse((self.root / "out.txt").exists())

    def test_download_target(self):
        self.write_file("sub/data.bin", "12345")
        path, filename, size = self.fm.download_target(
            0, "sub/data.bin")
        self.assertEqual(path, (self.root / "sub" / "data.bin")
                         .resolve())
        self.assertEqual(filename, "data.bin")
        self.assertEqual(size, 5)
        self.assert_status(400, self.fm.download_target, 0, "sub")
        self.assert_status(404, self.fm.download_target, 0, "none.bin")

    def test_hidden_file_direct_access_allowed(self):
        self.fm.write_text(0, ".config", "値")
        self.assertEqual(self.fm.read_text(0, ".config")["content"],
                         "値")


# ------------------
# アップロード
# ------------------
class UploadTest(FileManagerTestBase):
    def test_upload_and_overwrite(self):
        result = self.fm.upload(0, "", "up.bin", b"\x00\x01\x02")
        self.assertEqual(result["path"], "up.bin")
        self.assertEqual((self.root / "up.bin").read_bytes(),
                         b"\x00\x01\x02")
        self.assert_status(409, self.fm.upload, 0, "", "up.bin", b"x")
        self.fm.upload(0, "", "up.bin", b"y", overwrite=True)
        self.assertEqual((self.root / "up.bin").read_bytes(), b"y")

        (self.root / "sub").mkdir()
        result = self.fm.upload(0, "sub", "inner.txt", b"z")
        self.assertEqual(result["path"], "sub/inner.txt")
        self.assert_status(404, self.fm.upload, 0, "missing",
                           "a.txt", b"z")
        self.assert_status(400, self.fm.upload, 0, "sub/inner.txt",
                           "a.txt", b"z")

    def test_upload_filename_sanitize_and_limit(self):
        for bad in ("", ".", "..", "../evil.txt", "a/b.txt",
                    "a\\b.txt", "a\x00b.txt"):
            with self.subTest(filename=bad):
                self.assert_status(400, self.fm.upload, 0, "", bad, b"x")
        fm = self.make_manager(max_upload_bytes=3)
        self.assert_status(413, fm.upload, 0, "", "big.bin", b"1234")
        self.assertFalse((self.root / "big.bin").exists())


# ------------------
# 作成・移動・削除
# ------------------
class MutateTest(FileManagerTestBase):
    def test_mkdir_and_rename(self):
        self.assertEqual(self.fm.mkdir(0, "newdir"), {"path": "newdir"})
        self.assertTrue((self.root / "newdir").is_dir())
        self.assert_status(409, self.fm.mkdir, 0, "newdir")
        self.assert_status(409, self.fm.mkdir, 0, "")
        self.assert_status(404, self.fm.mkdir, 0, "missing/child")

        self.write_file("a.txt", "a")
        result = self.fm.rename(0, "a.txt", "newdir/b.txt")
        self.assertEqual(result["path"], "newdir/b.txt")
        self.assertEqual(result["old_path"], "a.txt")
        self.assertTrue((self.root / "newdir" / "b.txt").exists())

        self.write_file("c.txt", "c")
        self.assert_status(409, self.fm.rename, 0, "c.txt",
                           "newdir/b.txt")
        self.assert_status(404, self.fm.rename, 0, "missing.txt", "x.txt")
        self.assert_status(400, self.fm.rename, 0, "", "x")
        self.assert_status(400, self.fm.rename, 0, "c.txt", "")
        self.assert_status(400, self.fm.rename, 0, "newdir",
                           "newdir/inner")

    def test_delete_to_trash_and_collision(self):
        self.write_file("gone.txt", "消える")
        result = self.fm.delete(0, "gone.txt")
        self.assertTrue(result["trashed"])
        self.assertEqual(result["path"], "gone.txt")
        self.assertFalse((self.root / "gone.txt").exists())
        trashed = self.root / result["trash_path"]
        self.assertEqual(trashed.read_text(encoding="utf-8"), "消える")
        self.assertTrue(result["trash_path"].startswith(
            ".serverportal-trash/"))
        self.assertIn("-gone.txt", result["trash_path"])

        self.write_file("gone.txt", "二度目")
        again = self.fm.delete(0, "gone.txt")
        self.assertNotEqual(again["trash_path"], result["trash_path"])
        self.assertTrue((self.root / again["trash_path"]).exists())

    def test_delete_recursive_requirement_and_permanent(self):
        self.write_file("tree/inner.txt", "x")
        self.assert_status(409, self.fm.delete, 0, "tree")
        self.assertTrue((self.root / "tree").exists())
        result = self.fm.delete(0, "tree", recursive=True,
                                permanent=True)
        self.assertFalse(result["trashed"])
        self.assertFalse((self.root / "tree").exists())

        (self.root / "empty").mkdir()
        self.fm.delete(0, "empty", permanent=True)
        self.assertFalse((self.root / "empty").exists())

        self.write_file("plain.txt", "x")
        self.fm.delete(0, "plain.txt", permanent=True)
        self.assertFalse((self.root / "plain.txt").exists())

        self.assert_status(400, self.fm.delete, 0, "")
        self.assert_status(404, self.fm.delete, 0, "missing.txt")

    def test_delete_without_trash_is_permanent(self):
        fm = self.make_manager(trash=False)
        self.write_file("plain.txt", "x")
        result = fm.delete(0, "plain.txt")
        self.assertFalse(result["trashed"])
        self.assertFalse((self.root / ".serverportal-trash").exists())

    def test_delete_inside_trash_is_permanent(self):
        self.write_file("gone.txt", "x")
        result = self.fm.delete(0, "gone.txt")
        again = self.fm.delete(0, result["trash_path"])
        self.assertFalse(again["trashed"])
        self.assertFalse((self.root / result["trash_path"]).exists())


# ------------------
# 書き込み許可の有無
# ------------------
class AllowWriteTest(FileManagerTestBase):
    def test_write_operations_rejected_read_allowed(self):
        self.write_file("a.txt", "読める")
        fm = self.make_manager(allow_write=False)
        self.assertEqual(fm.read_text(0, "a.txt")["content"], "読める")
        self.assertEqual(len(fm.list(0)["entries"]), 1)
        self.assert_status(403, fm.write_text, 0, "b.txt", "x")
        self.assert_status(403, fm.upload, 0, "", "b.txt", b"x")
        self.assert_status(403, fm.mkdir, 0, "dir")
        self.assert_status(403, fm.rename, 0, "a.txt", "b.txt")
        self.assert_status(403, fm.delete, 0, "a.txt")
        self.assertTrue((self.root / "a.txt").exists())


# ------------------
# パス走査とリンク脱出
# ------------------
class SecurityTest(FileManagerTestBase):
    def test_dotdot_traversal_rejected(self):
        self.assert_status(403, self.fm.read_text, 0,
                           "../outside/secret.txt")
        self.assert_status(403, self.fm.list, 0, "..")
        self.assert_status(403, self.fm.list, 0, "sub/../../outside")
        self.assert_status(403, self.fm.write_text, 0,
                           "../outside/evil.txt", "x")
        self.assert_status(403, self.fm.delete, 0,
                           "../outside/secret.txt")
        self.assert_status(403, self.fm.rename, 0, "../outside",
                           "stolen")
        self.assert_status(403, self.fm.mkdir, 0, "../outside/newdir")
        self.assertFalse((self.outside / "evil.txt").exists())
        self.assertTrue((self.outside / "secret.txt").exists())

    def test_absolute_and_nul_rejected(self):
        self.assert_status(403, self.fm.read_text, 0,
                           str(self.outside / "secret.txt"))
        self.assert_status(403, self.fm.list, 0, "/etc")
        self.assert_status(400, self.fm.read_text, 0, "a\x00b.txt")

    def test_internal_dotdot_normalized(self):
        self.write_file("sub/a.txt", "中")
        self.write_file("b.txt", "外側でない")
        self.assertEqual(
            self.fm.read_text(0, "sub/../b.txt")["content"],
            "外側でない")

    def test_symlink_to_outside_rejected(self):
        os.symlink(self.outside / "secret.txt",
                   self.root / "escape.txt")
        os.symlink(self.outside, self.root / "escape-dir")
        self.assert_status(403, self.fm.read_text, 0, "escape.txt")
        self.assert_status(403, self.fm.list, 0, "escape-dir")
        self.assert_status(403, self.fm.read_text, 0,
                           "escape-dir/secret.txt")
        self.assert_status(403, self.fm.download_target, 0,
                           "escape.txt")
        self.assert_status(403, self.fm.write_text, 0, "escape.txt",
                           "改竄", overwrite=True)
        self.assert_status(403, self.fm.write_text, 0,
                           "escape-dir/evil.txt", "x")
        self.assert_status(403, self.fm.upload, 0, "escape-dir",
                           "evil.txt", b"x")
        self.assert_status(403, self.fm.mkdir, 0, "escape-dir/newdir")
        self.assert_status(403, self.fm.delete, 0,
                           "escape-dir/secret.txt")
        self.assertEqual(
            (self.outside / "secret.txt").read_text(encoding="utf-8"),
            "秘密")
        self.assertFalse((self.outside / "evil.txt").exists())

    def test_symlink_itself_delete_and_rename_allowed(self):
        os.symlink(self.outside / "secret.txt",
                   self.root / "escape.txt")
        result = self.fm.rename(0, "escape.txt", "moved.txt")
        self.assertEqual(result["path"], "moved.txt")
        self.assertTrue((self.root / "moved.txt").is_symlink())
        self.fm.delete(0, "moved.txt", permanent=True)
        self.assertFalse(os.path.lexists(self.root / "moved.txt"))
        self.assertTrue((self.outside / "secret.txt").exists())

    def test_delete_symlink_to_dir_keeps_target(self):
        os.symlink(self.outside, self.root / "escape-dir")
        self.fm.delete(0, "escape-dir", permanent=True)
        self.assertFalse(os.path.lexists(self.root / "escape-dir"))
        self.assertTrue((self.outside / "secret.txt").exists())

    def test_symlink_inside_root_allowed(self):
        self.write_file("real/a.txt", "実体")
        os.symlink("real", self.root / "alias")
        os.symlink("real/a.txt", self.root / "alias.txt")
        self.assertEqual(
            self.fm.read_text(0, "alias.txt")["content"], "実体")
        self.assertEqual(
            self.fm.read_text(0, "alias/a.txt")["content"], "実体")
        names = [e["name"] for e in self.fm.list(0, "alias")["entries"]]
        self.assertEqual(names, ["a.txt"])
        self.fm.write_text(0, "alias/b.txt", "新規")
        self.assertTrue((self.root / "real" / "b.txt").exists())


if __name__ == "__main__":
    unittest.main()
