import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import named_e17_current_gate as gate


class CurrentGateTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.directory = Path(self.tmp.name)
        self.pins = {"source_sha": gate.SOURCE, "producer_run": gate.RUN}
        self.run = {}
        self.listing = {}

    def check(self, receiver=gate.RECEIVER, directory=None):
        return gate.verify(self.pins, self.run, self.listing,
                           zip_dir=self.directory if directory is None else directory,
                           receiver=receiver)

    @patch.object(gate, "verify_qualified_gamma_oci")
    def test_exact_profile_delegates(self, delegate):
        delegate.return_value = {"stage": "ZIP_BYTES_VERIFIED",
                                 "production_authorized": False}
        result = self.check()
        delegate.assert_called_once_with(self.pins, self.run, self.listing,
                                         zip_dir=self.directory)
        self.assertEqual(result["profile"], "E17_CURRENT_LAB")
        self.assertIs(result["runtime_authorized"], False)

    @patch.object(gate, "verify_qualified_gamma_oci")
    def test_foreign_receiver(self, delegate):
        with self.assertRaises(ValueError):
            self.check(receiver="foreign")
        delegate.assert_not_called()

    @patch.object(gate, "verify_qualified_gamma_oci")
    def test_crossed_source(self, delegate):
        self.pins["source_sha"] = "ab91c2c9e84a390145c46cb45c00e7cd3ccccb3f"
        with self.assertRaises(ValueError):
            self.check()
        delegate.assert_not_called()

    @patch.object(gate, "verify_qualified_gamma_oci")
    def test_crossed_run(self, delegate):
        self.pins["producer_run"] = 48478999083
        with self.assertRaises(ValueError):
            self.check()
        delegate.assert_not_called()

    @patch.object(gate, "verify_qualified_gamma_oci")
    def test_missing_directory(self, delegate):
        with self.assertRaises(ValueError):
            self.check(directory=self.directory / "missing")
        delegate.assert_not_called()

    @patch.object(gate, "verify_qualified_gamma_oci")
    def test_metadata_only_rejected(self, delegate):
        delegate.return_value = {"stage": "METADATA_VERIFIED_ONLY",
                                 "production_authorized": False}
        with self.assertRaises(ValueError):
            self.check()

    @patch.object(gate, "verify_qualified_gamma_oci")
    def test_production_rejected(self, delegate):
        delegate.return_value = {"stage": "ZIP_BYTES_VERIFIED",
                                 "production_authorized": True}
        with self.assertRaises(ValueError):
            self.check()

    @patch.object(gate, "verify_qualified_gamma_oci")
    def test_delegate_failure_propagates(self, delegate):
        delegate.side_effect = ValueError("ZIP digest")
        with self.assertRaises(ValueError):
            self.check()


class RuntimeProfileTests(unittest.TestCase):
    def test_reviewed_receiver_before_download(self):
        pins = gate.read_json(Path(__file__).resolve().parents[3] / ".github/lab-pins/full-enterprise-7b3b9c0b.json")
        gate.check_identity(pins, "lab/e17-1140-receiver-20261221")
        for wrong in (dict(pins, producer_run=50549280079),
                      dict(pins, source_sha="2c1eccced86a98290c2aeac2715367a85838b5ee")):
            with self.assertRaisesRegex(ValueError, "foreign E17 producer"):
                gate.check_identity(wrong, gate.RECEIVER)
        with self.assertRaisesRegex(ValueError, "foreign receiver"):
            gate.check_identity(pins, "lab/e17-current-pin-gate-20261220")

    def test_current(self):
        self.assertEqual(gate.select_runtime_tuple("current", gate.RECEIVER),
                         (gate.SOURCE, gate.RUN, gate.RECEIVER))

    def test_historical(self):
        from full_enterprise_producer_pins import NAMED_SOURCE, NAMED_RUN, NAMED_RECEIVER
        self.assertEqual(gate.select_runtime_tuple("historical", NAMED_RECEIVER),
                         (NAMED_SOURCE, NAMED_RUN, NAMED_RECEIVER))

    def test_crossed_profiles(self):
        from full_enterprise_producer_pins import NAMED_RECEIVER
        for profile, receiver in (("current", NAMED_RECEIVER), ("historical", gate.RECEIVER)):
            with self.subTest(profile=profile), self.assertRaises(ValueError):
                gate.select_runtime_tuple(profile, receiver)

    def test_unknown_profile(self):
        with self.assertRaises(ValueError):
            gate.select_runtime_tuple("auto", gate.RECEIVER)

    def test_missing_receiver(self):
        with self.assertRaises(ValueError):
            gate.select_runtime_tuple("current", None)


class ConvergedProfileTests(unittest.TestCase):
    def test_exact_converged_identity(self):
        pins = gate.read_json(Path(__file__).resolve().parents[3] / ".github/lab-pins/full-enterprise-628ff586.json")
        gate.check_identity(pins, gate.CONVERGED_RECEIVER)
        self.assertEqual(gate.select_runtime_tuple("converged", gate.CONVERGED_RECEIVER),
                         (gate.CONVERGED_SOURCE, gate.CONVERGED_RUN, gate.CONVERGED_RECEIVER))
        for wrong in (dict(pins, producer_run=gate.RUN), dict(pins, source_sha=gate.SOURCE)):
            with self.assertRaises(ValueError):
                gate.check_identity(wrong, gate.CONVERGED_RECEIVER)
        with self.assertRaises(ValueError):
            gate.check_identity(pins, gate.RECEIVER)
        with self.assertRaises(ValueError):
            gate.select_runtime_tuple("current", gate.CONVERGED_RECEIVER)


if __name__ == "__main__":
    unittest.main()
