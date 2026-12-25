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
        self.assertEqual(result['changed_image_count'],0)
        self.assertEqual(result['unchanged_image_count'],24)
        self.assertFalse(result['image_changes_required'])
        self.assertEqual(result['baseline_source_sha'],self.old['source_sha'])
        self.assertEqual(result['target_source_sha'],'b'*40)
        self.assertFalse(result['production_authorized'])
    def test_gamma_only(self):
        new = json.loads(raw(self.old))
        d = digest(b'new gamma')
        row = new['images']['gamma']
        row.update(manifest_digest=d, reference='127.0.0.1:15080/aiops-v3/gamma@'+d)
        result = self.compare(new)
        self.assertEqual(result['changed_images'], ['gamma'])
        self.assertEqual(len(result['unchanged_images']),23)
        self.assertEqual(result['changed_image_count'],1)
        self.assertEqual(result['unchanged_image_count'],23)
        self.assertTrue(result['image_changes_required'])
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

    def test_activation_preview_running_and_inactive(self):
        from oci_update_plan import activation_preview
        new = json.loads(raw(self.old))
        for role in ("gamma", "mattermost"):
            d = digest(("updated:" + role).encode())
            new["images"][role].update(manifest_digest=d,
                reference="127.0.0.1:15080/aiops-v3/"+role+"@"+d)
        a,b = raw(self.old),raw(new)
        running = {role:self.old["images"][role]["reference"] for role in ("gamma","core")}
        result = activation_preview(a,b,digest(a),digest(b),running)
        self.assertEqual(result["running_changed_roles"], ["gamma"])
        self.assertEqual(result["inactive_changed_roles"], ["mattermost"])
        self.assertEqual(result["running_unchanged_roles"], ["core"])
        self.assertEqual(set(result["candidate_image_replacements"]), {"gamma"})
        self.assertTrue(result["observed_inventory_matches_baseline"])
        self.assertFalse(result["activation_performed"])
        self.assertFalse(result["service_restart_plan_qualified"])
        running["gamma"] = new["images"]["gamma"]["reference"]
        result = activation_preview(a,b,digest(a),digest(b),running)
        self.assertEqual(result["baseline_drift"], ["gamma"])
        self.assertFalse(result["observed_inventory_matches_baseline"])
        self.assertEqual(result["candidate_image_replacements"], {})
        with self.assertRaises(ValueError):
            activation_preview(a,b,digest(a),digest(b),{"unknown":"foreign"})

    def test_missing_role(self):
        new = json.loads(raw(self.old))
        del new['images']['gamma']
        with self.assertRaises(ValueError):
            self.compare(new)
    def test_wrong_digest(self):
        a = raw(self.old)
        with self.assertRaises(ValueError):
            plan(a,a,digest(a),digest(b'wrong'))

class BuildImpactTests(unittest.TestCase):
    def test_gateway(self):
        from oci_core_build_impact import enterprise_preview
        result = enterprise_preview(['integration/n8n/v3/gateway.py'])
        self.assertEqual(result['directly_impacted'], ['n8n-intake'])
        self.assertFalse(result['reuse_authorized'])
        self.assertEqual(len(result['external_image_roles']),12)
    def test_shared(self):
        from oci_core_build_impact import enterprise_preview, ROLES
        result = enterprise_preview(['app/shared/example.py'])
        self.assertTrue(ROLES <= set(result['directly_impacted']))
        self.assertIn('enterprise-browser',result['directly_impacted'])
    def test_vertical(self):
        from oci_core_build_impact import enterprise_preview
        result = enterprise_preview(['v3-spike/vertical/example.py'])
        self.assertEqual(set(result['directly_impacted']),
            {'gamma','e17-target','capacity-client','enterprise-owner','enterprise-browser','mattermost-callback'})
    def test_unknown_never_authorizes_reuse(self):
        from oci_core_build_impact import enterprise_preview
        result = enterprise_preview(['unknown/file'])
        self.assertEqual(result['unresolved_paths'],['unknown/file'])
        self.assertFalse(result['reuse_authorized'])
        self.assertFalse(result['complete_enterprise_plan'])

if __name__ == '__main__':
    unittest.main()
