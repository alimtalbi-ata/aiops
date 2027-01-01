import tempfile
import unittest
from pathlib import Path
from test_oci_delta_inventory import fixture
from oci_update_plan import plan
from oci_image_lineage import lineage
from oci_core_build_impact import enterprise_preview


class OfflinePlanTests(unittest.TestCase):
    def test_pinned_delta_and_lineage(self):
        with tempfile.TemporaryDirectory() as tmp:
            a, b = Path(tmp)/'a', Path(tmp)/'b'
            old, new = fixture(a, 'old'), fixture(b, 'new')
            ar, br = (a/'image-bom.json').read_bytes(), (b/'image-bom.json').read_bytes()
            report = plan(ar, br, old, new)
            self.assertEqual(report['changed_images'], ['gamma'])
            self.assertEqual(report['unchanged_image_count'], 23)
            self.assertFalse(report['production_authorized'])
            self.assertFalse(report['service_restart_plan_qualified'])
            rows = lineage(ar, br, old, new)['images']
            self.assertEqual(rows['gamma']['identity_status'], 'CHANGED')
            self.assertEqual(rows['core']['identity_status'], 'IDENTICAL_TO_BASELINE')
            self.assertTrue(all(not r['build_attested'] and r['build_source_sha'] is None for r in rows.values()))
            with self.assertRaises(ValueError):
                plan(ar, br, new, new)

    def test_impact_never_authorizes_reuse(self):
        report = enterprise_preview(['app/shared/example.py', 'unknown.txt'])
        self.assertIn('core', report['directly_impacted'])
        self.assertIn('unknown.txt', report['unresolved_paths'])
        self.assertFalse(report['reuse_authorized'])
        self.assertFalse(report['production_authorized'])
        with self.assertRaises(ValueError):
            enterprise_preview(['../outside'])


if __name__ == '__main__':
    unittest.main()
