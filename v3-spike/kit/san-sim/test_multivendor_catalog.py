"""Minimal catalog contract tests; no Docker, network or Enterprise runtime."""
import unittest
from multivendor_catalog import catalog, BLOCK, NAS, SAN

class MultivendorCatalogTests(unittest.TestCase):
    def test_exact_profiles_and_scenarios(self):
        doc = catalog()
        rows = doc["scenarios"]
        self.assertEqual(len(rows), 42)
        self.assertEqual(len({r["id"] for r in rows}), 42)
        self.assertEqual({r["profile"] for r in rows}, set(BLOCK) | set(NAS))
        self.assertEqual(sum(r["family"] == "block" for r in rows), 24)
        self.assertEqual(sum(r["family"] == "nas" for r in rows), 18)
        self.assertEqual(doc["san_profiles"], list(SAN))

    def test_never_claims_physical_or_enterprise_qualification(self):
        doc = catalog()
        self.assertEqual(doc["schema"], "aiops.demo.storage-catalog.v1")
        self.assertEqual(doc["classification"], "MODEL_GENERATED")
        self.assertFalse(doc["production_authorized"])
        self.assertFalse(doc["enterprise_dependency"])
        self.assertFalse(doc["san_scenarios_qualified"])
        for row in doc["scenarios"]:
            self.assertEqual(row["simulation_level"], "LOGICAL_MODEL")
            for key in ("real_io_qualified", "enterprise_evidence_qualified",
                        "enterprise_verify_qualified", "gamma_readback_qualified"):
                self.assertIs(row[key], False)

if __name__ == "__main__":
    unittest.main()
