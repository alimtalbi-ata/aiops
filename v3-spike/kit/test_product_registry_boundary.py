"""Structural boundary only: no registry connection or release claim."""
import json
from pathlib import Path
import tempfile
import unittest
from test_product_preflight import valid
from verify_product_provenance import verify


class ProductRegistryBoundary(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.bom = valid()
        self.provenance = {"images": {name: {"image": row["image"], "license": "TEST",
                            "source": "synthetic", "registry_receipt": "synthetic"}
                            for name, row in self.bom["services"].items()}}

    def write(self):
        b, p = self.root / "bom.json", self.root / "provenance.json"
        b.write_text(json.dumps(self.bom))
        p.write_text(json.dumps(self.provenance))
        return b, p

    def change_registry(self, registry):
        image = registry + "/aiops-v3/core@sha256:" + "a" * 64
        self.bom["services"]["core"]["image"] = image
        self.provenance["images"]["core"]["image"] = image

    def test_exact_lab_reference_rejected(self):
        self.change_registry("127.0.0.1:15080")
        with self.assertRaisesRegex(ValueError, "local LAB registry"):
            verify(*self.write())

    def test_other_local_addresses_rejected(self):
        for registry in ("127.8.9.10:5000", "0.0.0.0:5000", "169.254.1.1:5000",
                         "224.1.2.3:5000", "localhost:5000", "ci.localhost:5000"):
            with self.subTest(registry=registry):
                self.change_registry(registry)
                with self.assertRaisesRegex(ValueError, "local LAB registry"):
                    verify(*self.write())

    def test_private_enterprise_registry_structurally_allowed(self):
        for registry in ("10.0.0.15:5000", "registry.corp.example:443"):
            with self.subTest(registry=registry):
                self.change_registry(registry)
                self.assertTrue(verify(*self.write()))

    def test_implicit_registry_rejected(self):
        self.change_registry("aiops")
        with self.assertRaisesRegex(ValueError, "explicit product registry"):
            verify(*self.write())

    def test_invalid_port_rejected(self):
        self.change_registry("registry.example:65536")
        with self.assertRaisesRegex(ValueError, "invalid product registry port"):
            verify(*self.write())

    def test_ambiguous_numeric_host_rejected(self):
        self.change_registry("127.1:5000")
        with self.assertRaisesRegex(ValueError, "ambiguous product registry"):
            verify(*self.write())

    def test_duplicate_bom_key_rejected(self):
        b, p = self.write()
        b.write_text(b.read_text().replace('"schema": 1', '"schema": 2, "schema": 1'))
        with self.assertRaisesRegex(ValueError, "duplicate JSON key"):
            verify(b, p)

    def test_duplicate_provenance_key_rejected(self):
        b, p = self.write()
        p.write_text(p.read_text().replace('"license": "TEST"', '"license": "X", "license": "TEST"', 1))
        with self.assertRaisesRegex(ValueError, "duplicate JSON key"):
            verify(b, p)

    def test_service_attestation_claim_rejected(self):
        self.provenance["images"]["core"]["independently_verified"] = True
        with self.assertRaisesRegex(ValueError, "untrusted attestation"):
            verify(*self.write())


if __name__ == "__main__":
    unittest.main()
