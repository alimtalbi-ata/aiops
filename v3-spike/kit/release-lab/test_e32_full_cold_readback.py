"""Fake daemon adapter tests; no Docker or runtime qualification."""
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from test_e32_full_cold_metadata_preflight import fixture

spec = spec_from_file_location("e32_readback", Path(__file__).with_name("e32-full-cold-readback.py"))
readback = module_from_spec(spec)
spec.loader.exec_module(readback)


class TestReadback(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        out = self.root / "full-receiver-proof"
        out.mkdir()
        self.f = fixture()
        self.args = SimpleNamespace(producer_daemon="producer", bom_sha=self.f["bom_digest"],
                                    archive_sha=self.f["archive_digest"], key_sha="unit-test")
        for file, key in (("receipt.json", "receipt"), ("cold-images.json", "sealed")):
            (out/file).write_text(json.dumps(self.f[key]))
        self.requests = []
        self.daemons = iter(["cold", "cold"])
        self.containers = iter(["",""])
        self.cold = SimpleNamespace(ROOT=self.root, SOURCE=self.f["source"],
                                   PRODUCER_RUN=self.f["producer_run"], admit=self.admit,
                                   docker=self.docker)

    def admit(self, root, args):
        self.assertEqual(root, self.root)
        self.assertIs(args, self.args)
        self.requests.append("ADMIT")
        return None, None, self.f["admitted_bom"], None

    def docker(self, *args):
        self.requests.append(args)
        if args == ("info", "--format", "{{.ID}}"):
            return next(self.daemons)
        if args == ("container", "ls", "-aq"):
            return next(self.containers)
        if args == ("volume", "ls", "-q"):
            return ""
        if args[:2] == ("image", "inspect"):
            role, = [r for r,item in self.f["admitted_bom"]["images"].items()
                     if item["reference"] == args[2]]
            return json.dumps([self.f["live_images"][role]])
        self.fail(f"unexpected Docker command: {args[:2]}")

    @patch.object(readback, "require_isolated_ci")
    def test_only_read_after_admit(self, guard):
        result = readback.readback(self.args, self.cold)
        guard.assert_called_once()
        self.assertEqual(self.requests[1], "ADMIT")
        self.assertEqual(sum(r[:2] == ("image", "inspect") for r in self.requests), 24)
        self.assertEqual(self.requests[-1], ("info", "--format", "{{.ID}}"))
        self.assertIs(result["action_authorized"], False)
        self.assertIs(result["runtime_qualified"], False)

    @patch.object(readback, "require_isolated_ci")
    def test_changed_daemon_or_new_container_is_refused(self, _guard):
        self.daemons = iter(["cold","other"])
        with self.assertRaisesRegex(ValueError, "cold daemon"):
            readback.readback(self.args, self.cold)
        self.daemons = iter(["cold","cold"])
        self.containers = iter(["","new-container"])
        with self.assertRaisesRegex(ValueError, "fresh application"):
            readback.readback(self.args, self.cold)

    @patch.object(readback, "require_isolated_ci")
    def test_duplicate_key_does_not_read_images(self, _guard):
        (self.root/"full-receiver-proof"/"receipt.json").write_text('{"result":"FAIL","result":"PASS"}')
        with self.assertRaisesRegex(ValueError, "duplicate JSON key"):
            readback.readback(self.args, self.cold)
        self.assertEqual(self.requests, [("info", "--format", "{{.ID}}"), "ADMIT"])

if __name__ == "__main__":
    unittest.main()
