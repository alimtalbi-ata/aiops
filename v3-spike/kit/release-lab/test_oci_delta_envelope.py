import gzip
import io
import tarfile
import unittest
from unittest.mock import patch

from distribution_manifest import sha
from oci_delta_envelope import inspect_archive


class DeltaEnvelopeTests(unittest.TestCase):

    def setUp(self):
        self.payload = b"delta-content"
        self.blob = "blobs/" + sha(self.payload)[7:]

        self.members = [
            ("partial-bom.json", b"{}"),
            ("composite-candidate.json", b"{}"),
            ("receipt.json", b"{}"),
            (self.blob, self.payload),
        ]

    def archive(self, members, special=None):
        out = io.BytesIO()

        with tarfile.open(
            fileobj=out,
            mode="w",
            format=tarfile.USTAR_FORMAT,
        ) as tar:
            for name, data in members:
                info = tarfile.TarInfo(name)
                info.size = len(data)
                tar.addfile(info, io.BytesIO(data))

            if special is not None:
                tar.addfile(special)

        return gzip.compress(out.getvalue())

    def check(self, members, special=None):
        raw = self.archive(members, special)
        return inspect_archive(raw, sha(raw))

    def test_valid(self):
        files = self.check(self.members)
        self.assertEqual(files[self.blob], self.payload)

    def test_wrong_archive_digest(self):
        raw = self.archive(self.members)
        with self.assertRaises(ValueError):
            inspect_archive(raw, "sha256:" + "0"*64)

    def test_corrupted_blob(self):
        members = self.members[:-1] + [
            (self.blob, b"corrupted")
        ]
        with self.assertRaises(ValueError):
            self.check(members)

    def test_duplicate_member(self):
        with self.assertRaises(ValueError):
            self.check(self.members + [self.members[0]])

    def test_missing_metadata(self):
        with self.assertRaises(ValueError):
            self.check(self.members[1:])

    def test_unexpected_paths(self):
        for name in (
            "../escape",
            "/etc/escape",
            "blobs/../../escape",
            "unexpected.json",
            "blobs/not-a-digest",
        ):
            with self.subTest(name=name):
                with self.assertRaises(ValueError):
                    self.check(self.members + [(name, b"x")])

    def test_symlink_refused(self):
        info = tarfile.TarInfo("blobs/link")
        info.type = tarfile.SYMTYPE
        info.linkname = "/etc/passwd"

        with self.assertRaises(ValueError):
            self.check(self.members, info)

    def test_hardlink_refused(self):
        info = tarfile.TarInfo("blobs/link")
        info.type = tarfile.LNKTYPE
        info.linkname = self.blob

        with self.assertRaises(ValueError):
            self.check(self.members, info)

    def test_fifo_refused(self):
        info = tarfile.TarInfo("blobs/pipe")
        info.type = tarfile.FIFOTYPE

        with self.assertRaises(ValueError):
            self.check(self.members, info)

    def test_empty_member(self):
        members = self.members[:-1] + [
            ("blobs/" + sha(b"")[7:], b"")
        ]
        with self.assertRaises(ValueError):
            self.check(members)

    def test_compressed_limit(self):
        raw = self.archive(self.members)

        with patch(
            "oci_delta_envelope.MAX_COMPRESSED", 10
        ):
            with self.assertRaises(ValueError):
                inspect_archive(raw, sha(raw))

    def test_expanded_limit(self):
        raw = self.archive(self.members)

        with patch(
            "oci_delta_envelope.MAX_EXPANDED", 100
        ):
            with self.assertRaises(ValueError):
                inspect_archive(raw, sha(raw))

    def test_member_limit(self):
        with patch(
            "oci_delta_envelope.MAX_MEMBERS", 2
        ):
            with self.assertRaises(ValueError):
                self.check(self.members)


if __name__ == "__main__":
    unittest.main()
