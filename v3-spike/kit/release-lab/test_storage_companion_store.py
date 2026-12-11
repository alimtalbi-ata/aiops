import contextlib
import importlib.util
import io
import json
from pathlib import Path
import subprocess
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location(
    "storage_import", Path(__file__).with_name("storage-companion-import.py"))
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

TAG = "aiops-storage/san-sim:" + "a" * 40
DIGEST = "sha256:" + "b" * 64
ARCHIVE = Path("/tmp/signed-storage-test.tar")
ARGV = ["import", ".", "--source", "a" * 40, "--manifest-sha256", "c" * 64,
        "--authorized-lab"]
INFO = ("info", "--format", "{{json .DriverStatus}}")


class StorageStore(unittest.TestCase):
    def attempt(self, driver_report, *, conflict=False, read_only=False):
        calls = []
        def docker(*cmd):
            calls.append(cmd)
            if cmd == INFO:
                if isinstance(driver_report, Exception):
                    raise driver_report
                return driver_report
            if cmd[:2] == ("image", "ls"):
                repo, tag = TAG.split(":")
                return json.dumps({"Repository": repo, "Tag": tag}) if conflict else ""
            if cmd[:3] == ("image", "inspect", "--format"):
                return "sha256:" + "d" * 64
            if cmd[:2] == ("image", "inspect"):
                return json.dumps([{"Id": DIGEST, "Config": {"User": "1000:1000"},
                                    "Architecture": "amd64", "Os": "linux"}])
            if cmd == ("load", "--input", str(ARCHIVE)):
                return ""
            self.fail(f"unexpected call: {cmd}")
        try:
            with patch.object(mod, "docker", docker), patch.object(
                    mod, "validate", return_value=(ARCHIVE, {TAG: DIGEST})), patch(
                    "sys.argv", ARGV + ([] if read_only else ["--import-images"])), \
                    contextlib.redirect_stdout(io.StringIO()):
                mod.main()
        finally:
            self.calls = calls

    def test_containerd_refuses_before_load_or_tag_check(self):
        with self.assertRaisesRegex(SystemExit, "Containerd was detected"):
            self.attempt('[["driver-type","io.containerd.snapshotter.v1"]]')
        self.assertEqual(self.calls, [INFO])

    def test_invalid_engine_report_refuses_without_load(self):
        for report in ("false", '[["bad"]]', subprocess.CalledProcessError(1, ["docker"])):
            with self.subTest(report=report), self.assertRaises(SystemExit):
                self.attempt(report)
            self.assertEqual(self.calls, [INFO])

    def test_classic_still_compares_loaded_config_id(self):
        self.attempt('[["Backing Filesystem","extfs"]]')
        self.assertEqual(self.calls[0], INFO)
        self.assertIn(("load", "--input", str(ARCHIVE)), self.calls)
        self.assertEqual(self.calls[-1], ("image", "inspect", TAG))

    def test_existing_tag_conflict_still_refuses_before_load(self):
        with self.assertRaisesRegex(ValueError, "existing tag conflict"):
            self.attempt("null", conflict=True)
        self.assertFalse(any(c[0] == "load" for c in self.calls))

    def test_archive_only_does_not_contact_docker(self):
        self.attempt(None, read_only=True)
        self.assertEqual(self.calls, [])


if __name__ == "__main__":
    unittest.main()
