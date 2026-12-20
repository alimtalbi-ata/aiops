"""LAB-only regression coverage of the existing Enterprise archive extractor."""
import stat
import tempfile
import unittest
import zipfile
from pathlib import Path

from full_enterprise_receiver_stage import extract


class ArchiveBoundaryTests(unittest.TestCase):
    def test_content_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            archive = root / "content.zip"
            with zipfile.ZipFile(archive, "w") as z:
                z.writestr("content.tar", b"fixture")
            extract(archive, root / "out", oci=True)
            self.assertEqual((root / "out/content.tar").read_bytes(), b"fixture")

    def test_reject_unexpected_members_before_extraction(self):
        for name in ("../content.tar", "/content.tar", "other.tar", "nested/content.tar"):
            with self.subTest(name=name), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                archive = root / "content.zip"
                with zipfile.ZipFile(archive, "w") as z:
                    z.writestr(name, b"fixture")
                with self.assertRaises(ValueError):
                    extract(archive, root / "out", oci=True)
                self.assertFalse((root / "out").exists())

    def test_reject_symlink(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            archive = root / "content.zip"
            member = zipfile.ZipInfo("content.tar")
            member.create_system = 3
            member.external_attr = (stat.S_IFLNK | 0o777) << 16
            with zipfile.ZipFile(archive, "w") as z:
                z.writestr(member, "outside")
            with self.assertRaises(ValueError):
                extract(archive, root / "out", oci=True)
            self.assertFalse((root / "out").exists())

    def test_reject_incomplete_metadata(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            archive = root / "metadata.zip"
            with zipfile.ZipFile(archive, "w") as z:
                z.writestr("proof/auth/manifest.json", "{}")
            with self.assertRaises(ValueError):
                extract(archive, root / "out", oci=False)
            self.assertFalse((root / "out").exists())


if __name__ == "__main__":
    unittest.main()
