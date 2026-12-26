import unittest

from oci_impact import analyze, QA_ROLES
from oci_transport import FULL_ENTERPRISE_SERVICES


class OCIImpactTests(unittest.TestCase):

    def test_empty_change(self):
        r = analyze([])
        self.assertEqual(r["affected_images"], [])
        self.assertEqual(
            len(r["potentially_reusable_images"]), 24
        )

    def test_browser_qa_current_context(self):
        r = analyze([
            "v3-spike/qa/enterprise_proxy_gamma_product_browser.py",
            "v3-spike/qa/test_enterprise_proxy_gamma_browser.py",
        ])
        self.assertEqual(
            set(r["affected_images"]), QA_ROLES
        )
        self.assertEqual(
            r["affected_runtime_candidates"], []
        )
        self.assertEqual(
            len(r["potentially_reusable_images"]), 21
        )

    def test_gamma_container(self):
        r = analyze([
            "v3-spike/kit/gamma-container.py"
        ])
        self.assertEqual(r["affected_images"], ["gamma"])

    def test_evidence(self):
        r = analyze(["app/evidence/main.py"])
        self.assertEqual(
            r["affected_images"], ["evidence"]
        )

    def test_worker_transitive_dependencies(self):
        r = analyze(["app/worker/main.py"])
        self.assertTrue(
            QA_ROLES | {"worker", "e17-target"}
            <= set(r["affected_images"])
        )

    def test_unknown_blocks_reuse(self):
        r = analyze(["unknown/build-input.py"])
        self.assertTrue(r["automatic_reuse_blocked"])
        self.assertEqual(
            r["potentially_reusable_images"], []
        )

    def test_mixed_unknown_blocks_reuse(self):
        r = analyze([
            "app/evidence/main.py",
            "unknown/build-input.py",
        ])
        self.assertTrue(r["automatic_reuse_blocked"])
        self.assertEqual(
            r["potentially_reusable_images"], []
        )

    def test_inventory_partition(self):
        r = analyze(["app/worker/main.py"])
        affected = set(r["affected_images"])
        reusable = set(r["potentially_reusable_images"])
        self.assertFalse(affected & reusable)
        self.assertEqual(
            affected | reusable,
            FULL_ENTERPRISE_SERVICES,
        )

    def test_no_execution_authority(self):
        r = analyze([])
        self.assertFalse(
            r["automatic_execution_authorized"]
        )
        self.assertFalse(r["production_authorized"])
        self.assertFalse(
            r["dependency_inventory_complete"]
        )

    def test_incomplete_inventory_blocks_automatic_reuse(self):
        for paths in ([], ["app/evidence/main.py"]):
            r = analyze(paths)
            self.assertTrue(r["automatic_reuse_blocked"])
            self.assertFalse(r["unknown_paths_blocked"])
            self.assertFalse(r["dependency_inventory_complete"])

    def test_deterministic(self):
        a = "app/evidence/main.py"
        b = "app/worker/main.py"
        self.assertEqual(
            analyze([a, b, a]),
            analyze([b, a]),
        )


if __name__ == "__main__":
    unittest.main()
