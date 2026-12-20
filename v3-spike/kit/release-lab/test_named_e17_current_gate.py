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

class CurrentRuntimeReceiptTests(unittest.TestCase):
    def setUp(self):
        pins = gate.read_json(gate.PINS_PATH)
        self.daemon = "f4166fb3-7a50-4757-b5d7-37a419c603a1"
        self.cold = {
            "classification": "V3_FULL_ENTERPRISE_COLD_OCI_READBACK_ONLY",
            "result": "PASS", "source_sha": gate.SOURCE, "producer_run": gate.RUN,
            "producer_daemon": pins["producer_daemon_id"], "receiver_daemon": self.daemon,
            "archive_sha256": pins["content_tar_sha256"], "bom_sha256": pins["bom_sha256"],
            "images": 24, "restored_manifests": 24, "application_containers_started": 0,
            "signature_verified": True, "support_verified": True, "sbom_verified": True,
            "product_build": False, "cold_install_qualified": False,
            "runtime_qualified": False, "production_authorized": False,
        }
        self.sealed = {
            "classification": "V3_E17_SIGNED_NAMED_RENDER_ONLY", "result": "PASS",
            "source_sha": gate.SOURCE, "bom_sha256": pins["bom_sha256"],
            "profile_sha256": gate.PROFILE_SHA256, "cold_install_qualified": False,
            "runtime_qualified": False, "production_authorized": False,
        }

    def check(self, cold=None, sealed=None, daemon=None):
        return gate.verify_current_runtime_receipts(
            self.cold if cold is None else cold, self.sealed if sealed is None else sealed,
            self.daemon if daemon is None else daemon)

    def test_exact_pins(self):
        self.assertIsNone(self.check())

    def test_forged_cold_tuple(self):
        for key, value in (("source_sha", "foreign"), ("producer_run", 48478999083),
                           ("producer_daemon", self.daemon), ("archive_sha256", "sha256:" + "0"*64),
                           ("bom_sha256", "sha256:" + "1"*64)):
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.check(cold={**self.cold, key: value})
        with self.assertRaises(ValueError):
            self.check(daemon="different-receiver")

    def test_consistent_but_foreign_bom(self):
        fake = "sha256:" + "2"*64
        with self.assertRaises(ValueError):
            self.check(cold={**self.cold, "bom_sha256": fake},
                       sealed={**self.sealed, "bom_sha256": fake})

    def test_profile_digest_changed(self):
        with self.assertRaises(ValueError):
            self.check(sealed={**self.sealed, "profile_sha256": "sha256:" + "3"*64})

    def test_scope_and_type_substitutions(self):
        for row, keys in ((self.cold, ("product_build", "cold_install_qualified",
                                      "runtime_qualified", "production_authorized")),
                          (self.sealed, ("cold_install_qualified", "runtime_qualified",
                                         "production_authorized"))):
            for key in keys:
                for bad in (True, 0, None):
                    with self.subTest(key=key, bad=bad), self.assertRaises(ValueError):
                        if row is self.cold:
                            self.check(cold={**row, key: bad})
                        else:
                            self.check(sealed={**row, key: bad})
        for key, value in (("images", 24.0), ("restored_manifests", 23),
                           ("application_containers_started", False),
                           ("signature_verified", 1), ("support_verified", False),
                           ("sbom_verified", None)):
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.check(cold={**self.cold, key: value})

    def test_missing_fields(self):
        for row in (self.cold, self.sealed):
            for key in row:
                changed = dict(row)
                del changed[key]
                with self.subTest(key=key), self.assertRaises(ValueError):
                    if row is self.cold:
                        self.check(cold=changed)
                    else:
                        self.check(sealed=changed)


if __name__ == "__main__":
    unittest.main()
