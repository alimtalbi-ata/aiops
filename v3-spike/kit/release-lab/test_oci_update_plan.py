import json
import unittest
from oci_transport import digest, FULL_ENTERPRISE_PROFILE, FULL_ENTERPRISE_SERVICES
from oci_update_plan import plan
from test_full_enterprise_support_receiver import bom

def raw(doc):
    return json.dumps(doc, sort_keys=True).encode()

class UpdatePlanTests(unittest.TestCase):
    def setUp(self):
        self.old = bom(FULL_ENTERPRISE_PROFILE, FULL_ENTERPRISE_SERVICES)
    def compare(self, new):
        a,b = raw(self.old),raw(new)
        return plan(a,b,digest(a),digest(b))
    def test_identical_images_new_source(self):
        new = json.loads(raw(self.old))
        new['source_sha'] = 'b'*40
        result = self.compare(new)
        self.assertEqual(result['changed_images'], [])
        self.assertEqual(len(result['unchanged_images']),24)
        self.assertFalse(result['production_authorized'])
    def test_gamma_only(self):
        new = json.loads(raw(self.old))
        d = digest(b'new gamma')
        row = new['images']['gamma']
        row.update(manifest_digest=d, reference='127.0.0.1:15080/aiops-v3/gamma@'+d)
        result = self.compare(new)
        self.assertEqual(result['changed_images'], ['gamma'])
        self.assertEqual(len(result['unchanged_images']),23)
        self.assertFalse(result['service_restart_plan_qualified'])
    def test_lineage_no_fabricated_attestation(self):
        from oci_image_lineage import lineage
        new = json.loads(raw(self.old))
        new['source_sha'] = 'b'*40
        d = digest(b'new gamma')
        new['images']['gamma'].update(manifest_digest=d,
            reference='127.0.0.1:15080/aiops-v3/gamma@'+d)
        a,b = raw(self.old),raw(new)
        result = lineage(a,b,digest(a),digest(b))
        self.assertEqual(len(result['images']),24)
        self.assertEqual(result['images']['gamma']['identity_status'],'CHANGED')
        self.assertEqual(result['images']['core']['identity_status'],'IDENTICAL_TO_BASELINE')
        for row in result['images'].values():
            self.assertIsNone(row['build_source_sha'])
            self.assertFalse(row['build_attested'])
        self.assertFalse(result['baseline_signature_verified'])
        self.assertFalse(result['target_signature_verified'])
        self.assertFalse(result['production_authorized'])

    def test_missing_role(self):
        new = json.loads(raw(self.old))
        del new['images']['gamma']
        with self.assertRaises(ValueError):
            self.compare(new)
    def test_wrong_digest(self):
        a = raw(self.old)
        with self.assertRaises(ValueError):
            plan(a,a,digest(a),digest(b'wrong'))

if __name__ == '__main__':
    unittest.main()
