"""Exercise the preflight with the actual locked source tree."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

RESOURCES = Path(__file__).resolve().parent
REPO = RESOURCES.parents[2]


class ImportPreflightTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        directory = Path(temporary.name)
        self.lock = directory / "lock.json"
        shutil.copyfile(RESOURCES / "n8n-measurement-source-lock.json", self.lock)
        self.mount = directory / "modules"
        self.mount.mkdir()
        for row in json.loads(self.lock.read_bytes())["modules"]:
            path = REPO / row["path"]
            shutil.copyfile(path, self.mount / path.name)

    def invoke(self):
        return subprocess.run(
            [sys.executable, "-I", "-B", "-O",
             str(RESOURCES / "n8n_measurement_import_preflight.py"),
             "--lock", str(self.lock), "--modules", str(self.mount)],
            capture_output=True, text=True, timeout=10,
        )

    def refused(self, reason):
        result = self.invoke()
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")
        self.assertIn(reason, result.stderr)

    def test_exact_mount_imports_all_modules_without_network(self):
        result = self.invoke()
        self.assertEqual(result.returncode, 0, result.stderr)
        receipt = json.loads(result.stdout)
        self.assertEqual(receipt["imported_modules"], 15)
        self.assertFalse(receipt["network_contacted"])
        self.assertFalse(receipt["evidence_written"])

    def test_reject_substituted_module_before_import(self):
        self.target.write_text("raise RuntimeError('executed foreign module')\n")
        self.refused("changed module bytes")

    def test_reject_extra_module(self):
        (self.mount / "foreign.py").write_text("raise RuntimeError('unexpected import')\n")
        self.refused("module inventory differs")

    def test_reject_missing_module(self):
        self.target.unlink()
        self.refused("module inventory differs")

    def test_reject_symlink_even_for_exact_bytes(self):
        same = self.target.parent.parent / "same.py"
        self.target.rename(same)
        self.target.symlink_to(same)
        self.refused("not a regular input file")

    def test_reject_changed_lock(self):
        self.lock.write_bytes(self.lock.read_bytes() + b"\n")
        self.refused("changed source lock")

    @property
    def target(self):
        return self.mount / "n8n_measured_handoff.py"
