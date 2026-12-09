"""Only the four signature-bound read-only SQL inputs get container-readable modes."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from e32_full_launch_context import prepare_signed_sql_binds, _SQL_BIND_INPUTS
from oci_transport import digest


class SignedSQLBindsTest(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.bundle = Path(temp.name).resolve()
        files = {}
        for name in (*_SQL_BIND_INPUTS, "sql/unrelated.sql"):
            p = self.bundle / name
            p.parent.mkdir(exist_ok=True, mode=0o700)
            raw = b"-- fixture " + name.encode()
            p.write_bytes(raw)
            p.chmod(0o600)
            files[name] = digest(raw)[7:]
        raw = json.dumps({"files":files}).encode()
        (self.bundle/"console-distribution-manifest.json").write_bytes(raw)
        self.pin = digest(raw)

    def test_exact_inputs_only_and_unchanged_bytes(self):
        original = {name:(self.bundle/name).read_bytes() for name in _SQL_BIND_INPUTS}
        prepare_signed_sql_binds(self.bundle,self.pin)
        self.assertEqual((self.bundle/"sql").stat().st_mode & 0o777, 0o700)
        self.assertEqual((self.bundle/"sql/unrelated.sql").stat().st_mode & 0o777, 0o600)
        for name, raw in original.items():
            p=self.bundle/name
            self.assertEqual(p.stat().st_mode & 0o777,0o644)
            self.assertEqual(p.read_bytes(),raw)

    def test_tampered_fourth_file_fails_before_any_chmod(self):
        (self.bundle/_SQL_BIND_INPUTS[-1]).write_bytes(b"tampered")
        with self.assertRaisesRegex(ValueError,"signed SQL digest"):
            prepare_signed_sql_binds(self.bundle,self.pin)
        for name in _SQL_BIND_INPUTS:
            self.assertEqual((self.bundle/name).stat().st_mode & 0o777,0o600)

    def test_symlink_is_not_a_signed_file(self):
        p=self.bundle/_SQL_BIND_INPUTS[-1]
        p.unlink()
        p.symlink_to(self.bundle/"sql/unrelated.sql")
        with self.assertRaisesRegex(ValueError,"signed SQL path"):
            prepare_signed_sql_binds(self.bundle,self.pin)
        self.assertEqual((self.bundle/"sql/unrelated.sql").stat().st_mode & 0o777,0o600)
