"""Archive extraction preflight and compatibility."""
import os
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch
from scripts.pack_pyz import _archive_parts, pack_plugins, unpack_plugins


class ArchiveSafetyTests(unittest.TestCase):
    def test_round_trip_and_existing_hardlinked_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src, dst, bundle = root / "src", root / "dst", root / "roundtrip.pyz"
            (src / "pkg").mkdir(parents=True)
            (src / "pkg" / "module.py").write_bytes(b"value = 1\r\n")
            pack_plugins(src, bundle)
            (dst / "pkg").mkdir(parents=True)
            old = root / "original.txt"
            old.write_bytes(b"prior content")
            os.link(old, dst / "pkg" / "module.py")
            self.assertEqual(unpack_plugins(bundle, dst)["extracted"], 1)
            self.assertEqual((dst / "pkg" / "module.py").read_bytes(), b"value = 1\n")
            self.assertEqual(old.read_bytes(), b"prior content")

    def test_ambiguous_names_rejected_before_creating_destination(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for names in (("writehub/a.py", "a.py"), ("A.py", "a.py"), ("x.py/y.py", "x.py")):
                bundle = root / "ambiguous.pyz"
                with zipfile.ZipFile(bundle, "w") as archive:
                    for name in names:
                        archive.writestr(name, "pass\n")
                with self.subTest(names=names), self.assertRaises(ValueError):
                    unpack_plugins(bundle, root / "dst")
                self.assertFalse((root / "dst").exists())

    def test_unreadable_member_preserves_existing_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            dst = root / "dst"
            dst.mkdir()
            first = dst / "first.py"
            first.write_bytes(b"old")
            bundle = root / "files.pyz"
            with zipfile.ZipFile(bundle, "w") as archive:
                archive.writestr("first.py", b"new")
                archive.writestr("second.py", b"new")
            original_open = zipfile.ZipFile.open

            def read_member(archive, member):
                if member.filename == "second.py":
                    raise zipfile.BadZipFile("Unreadable member")
                return original_open(archive, member)

            with patch.object(zipfile.ZipFile, "open", read_member), self.assertRaises(zipfile.BadZipFile):
                unpack_plugins(bundle, dst)
            self.assertEqual(list(dst.iterdir()), [first])
            self.assertEqual(first.read_bytes(), b"old")

    def test_components_must_be_portable(self):
        for part in ("", ".", "..", "C:tag", "CON", "one\\two", "part.", "NAME~1.py"):
            with self.subTest(part=part), self.assertRaises(ValueError):
                _archive_parts(part)

    def test_existing_links_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            dst = root / "dst"
            dst.mkdir()
            real = dst / "real"
            real.mkdir()
            if os.name == "nt":
                import _winapi
                _winapi.CreateJunction(str(real), str(dst / "alias"))
            else:
                (dst / "alias").symlink_to(real, target_is_directory=True)
            bundle = root / "normal.pyz"
            with zipfile.ZipFile(bundle, "w") as archive:
                archive.writestr("one.py", "pass\n")
                archive.writestr("alias/normal.py", "pass\n")
            with self.assertRaises(ValueError):
                unpack_plugins(bundle, dst)
            self.assertFalse((dst / "one.py").exists())
