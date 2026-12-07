import os
import stat
import tempfile
import unittest
import warnings
import zipfile
from pathlib import Path
from unittest.mock import patch

from e32_cache_producer_pins import NAMES
from e32_cache_receiver_stage import extract, stage

META = ("proof/auth/manifest.json", "proof/auth/manifest.sig", "proof/auth/public.der",
        "proof/receipt.json", "bundle/enterprise-console-bom.json",
        "bundle/console-distribution-manifest.json")


class StageTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.zips = self.root / "zips"
        self.zips.mkdir(mode=0o700)
        self.meta = self.zips / (NAMES[0] + ".zip")
        self.oci = self.zips / (NAMES[1] + ".zip")

    def build(self, path, names):
        with warnings.catch_warnings(), zipfile.ZipFile(path, "w") as archive:
            warnings.simplefilter("ignore", UserWarning)
            for name in names:
                archive.writestr(name, b"simulated bytes")

    def test_exact_two_destination_layout_once(self):
        self.build(self.meta, META)
        self.build(self.oci, ["content.tar"])
        r = {"stage": "ZIP_BYTES_VERIFIED", "signature_verified": False}
        with patch("e32_cache_receiver_stage.verify", return_value=r) as v:
            self.assertEqual(stage({}, {}, {}, self.zips, self.root), r)
            v.assert_called_once_with({}, {}, {}, zip_dir=self.zips)
            self.assertEqual((self.root / "receiver-archive/content.tar").read_bytes(),
                             b"simulated bytes")
            self.assertTrue((self.root / "receiver-inbox/proof/auth/manifest.sig").exists())
            with self.assertRaisesRegex(ValueError, "already staged"):
                stage({}, {}, {}, self.zips, self.root)

    def test_bytes_refused_before_any_extract(self):
        with patch("e32_cache_receiver_stage.verify", side_effect=ValueError("bytes refused")),              patch("e32_cache_receiver_stage.extract") as spy:
            with self.assertRaisesRegex(ValueError, "bytes refused"):
                stage({}, {}, {}, self.zips, self.root)
            spy.assert_not_called()

    def test_traversal_absolute_and_backslash_paths_fail_before_writing(self):
        for name in ("proof/../foreign", "/proof/foreign", r"proof\foreign"):
            with self.subTest(name=name):
                self.build(self.meta, [*META, name])
                with self.assertRaisesRegex(ValueError, "ZIP path"):
                    extract(self.meta, self.root / "out", oci=False)
                self.assertFalse((self.root / "out").exists())

    def test_duplicate_and_file_ancestor_refused(self):
        for names in ([*META, META[0]], [*META, META[0]+"/child"]):
            self.build(self.meta, names)
            with self.assertRaisesRegex(ValueError, "duplicate member|reused as directory"):
                extract(self.meta, self.root / "out", oci=False)

    def test_symlink_entry_and_incomplete_inbox_refused(self):
        self.build(self.meta, META[:-1])
        with self.assertRaisesRegex(ValueError, "incomplete"):
            extract(self.meta, self.root / "out", oci=False)
        self.build(self.meta, META)
        bad = zipfile.ZipInfo("proof/link")
        bad.create_system = 3
        bad.external_attr = (stat.S_IFLNK | 0o777) << 16
        with zipfile.ZipFile(self.meta, "a") as z:
            z.writestr(bad, b"/etc/passwd")
        with self.assertRaisesRegex(ValueError, "ZIP special file"):
            extract(self.meta, self.root / "out", oci=False)

    def test_failed_oci_stage_does_not_publish_metadata_directory(self):
        self.build(self.meta, META)
        self.build(self.oci, ["content.tar", "other.tar"])
        with patch("e32_cache_receiver_stage.verify", return_value={"stage": "ZIP_BYTES_VERIFIED"}):
            with self.assertRaisesRegex(ValueError, "unexpected OCI"):
                stage({}, {}, {}, self.zips, self.root)
        self.assertFalse((self.root / "receiver-inbox").exists())

    def test_non_private_receiver_root_refused(self):
        os.chmod(self.root, 0o755)
        with self.assertRaisesRegex(ValueError, "private absolute"):
            stage({}, {}, {}, self.zips, self.root)


if __name__ == "__main__":
    unittest.main()
