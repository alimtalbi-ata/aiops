"""Minimal negative fixtures for optional GAMMA storage view contract."""
import copy
import unittest
from gamma_storage_catalog import view
from multivendor_catalog import catalog

class GammaStorageCatalogTests(unittest.TestCase):
    def test_exact_read_only_view(self):
        result = view(catalog())
        self.assertEqual(len(result["scenarios"]), 42)
        self.assertTrue(result["read_only"])
        self.assertFalse(result["connected_to_enterprise"])
        self.assertFalse(result["real_io_qualified"])

    def test_legacy_catalog_derives_engine_key(self):
        doc = catalog()
        for row in doc["scenarios"]:
            del row["simulator_scenario"]
        rows = view(doc)["scenarios"]
        aliases = [r for r in rows if r["scenario"] != r["simulator_scenario"]]
        self.assertEqual(len(aliases), 3)
        self.assertTrue(all(r["simulator_scenario"] == "quota-exhaustion" for r in aliases))

    def test_rejects_untrusted_catalogs(self):
        changes = (
            lambda d: d.update(schema="aiops.demo.storage-catalog.v2"),
            lambda d: d.update(production_authorized=True),
            lambda d: d.update(enterprise_dependency=True),
            lambda d: d.update(source_blob_sha="not-a-sha"),
            lambda d: d.update(source_blob_sha="0" * 40),
            lambda d: d["scenarios"].pop(),
            lambda d: d["scenarios"][0].update(id=d["scenarios"][1]["id"]),
            lambda d: d["scenarios"][0].update(simulator_scenario="invalid"),
            lambda d: d["scenarios"][0].update(real_io_qualified=True),
            lambda d: d["scenarios"][0].update(gamma_readback_qualified=True),
            lambda d: d["scenarios"][0].update(profile="hitachi-vsp"),
            lambda d: d.update(san_scenarios_qualified=True),
        )
        for mutate in changes:
            with self.subTest(mutate=changes.index(mutate)):
                doc = copy.deepcopy(catalog())
                mutate(doc)
                with self.assertRaises(ValueError):
                    view(doc)

if __name__ == "__main__":
    unittest.main()
