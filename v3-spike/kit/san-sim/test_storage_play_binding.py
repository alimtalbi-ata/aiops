import copy
import unittest
from storage_play_binding import bind_play_receipt


class BindingTests(unittest.TestCase):
    def setUp(self):
        self.receipt = {'schema': 'aiops.demo.storage-play-receipt.v1',
                        'scenario_id': 'storage.block.ontap.path-loss',
                        'sim_run_id': 'RUN-1234567890ABCDEF', 'complete': True,
                        'simulator_instance': '1f278901-c463-4441-8e2f-7f9f53e4762d',
                        'simulator_scenario': 'path-loss',
                        'final_phase': 'RESTORED',
                        'phases': [{'phase': phase, 'revision': revision}
                                   for revision, phase in enumerate(('BASELINE', 'DEGRADED', 'RESTORED'), 1)],

                        'enterprise_ingested': False, 'canonical_incident_admitted': False,
                        'production_authorized': False, 'physical_io_verified': False}
        for revision, phase in enumerate(self.receipt['phases'], 1):
            phase['draft'] = {
                'result': 'STORAGE_EVIDENCE_DRAFT_ONLY',
                'submitted': False, 'core_written': False, 'evidence_written': False,
                'action_authorized': False, 'physical_io_verified': False,
                'production_authorized': False,
                'evidence_request': {'payload': {
                    'schema': 'aiops-storage-evidence-draft/v1',
                    'sim_run_id': self.receipt['sim_run_id'],
                    'simulator_instance': self.receipt['simulator_instance'],
                    'profile': 'ontap',
                    'scenario': 'path-loss', 'revision': revision,
                    'production_authorized': False, 'physical_io_verified': False,
                    'signals': {'active_paths': (2, 1, 2)[revision - 1]}}}}

    def test_valid_receipt_is_offline_binding_only(self):
        out = bind_play_receipt(self.receipt, self.receipt['scenario_id'])
        self.assertFalse(out['enterprise_publication_performed'])
        self.assertEqual(len(out['play_receipt_sha256']), 64)
        self.assertEqual(out, bind_play_receipt(self.receipt, self.receipt['scenario_id']))

    def test_rejects_forged_observations(self):
        for mutation in ('run', 'instance', 'revision', 'symptom', 'written'):
            with self.subTest(mutation=mutation):
                doc = copy.deepcopy(self.receipt)
                draft = doc['phases'][1]['draft']
                payload = draft['evidence_request']['payload']
                if mutation == 'run':
                    payload['sim_run_id'] = 'RUN-0000000000000000'
                elif mutation == 'instance':
                    payload['simulator_instance'] = '00000000-0000-0000-0000-000000000000'
                elif mutation == 'revision':
                    payload['revision'] = 1
                elif mutation == 'symptom':
                    payload['signals']['active_paths'] = 2
                else:
                    draft['evidence_written'] = True
                with self.assertRaises(ValueError):
                    bind_play_receipt(doc, doc['scenario_id'])

    def test_rejects_non_object_phases_with_value_error(self):
        for invalid in (None, "DEGRADED", 7, ["DEGRADED"]):
            with self.subTest(invalid=invalid):
                doc = copy.deepcopy(self.receipt)
                doc['phases'][1] = invalid
                with self.assertRaisesRegex(ValueError, 'unexpected phase sequence'):
                    bind_play_receipt(doc, doc['scenario_id'])

    def test_rejects_boolean_revision_spoofing(self):
        doc = copy.deepcopy(self.receipt)
        doc['phases'][0]['revision'] = True
        with self.assertRaisesRegex(ValueError, 'unexpected revision sequence'):
            bind_play_receipt(doc, doc['scenario_id'])

    def test_rejects_boolean_observation_fields(self):
        for field in ('revision', 'active_paths'):
            with self.subTest(field=field):
                doc = copy.deepcopy(self.receipt)
                payload = doc['phases'][1]['draft']['evidence_request']['payload']
                if field == 'revision':
                    payload['revision'] = True
                else:
                    payload['signals']['active_paths'] = True
                with self.assertRaises(ValueError):
                    bind_play_receipt(doc, doc['scenario_id'])

    def test_rejects_foreign_vendor_or_simulator_scenario(self):
        for field, value in (('profile', 'powermax'), ('scenario', 'capacity')):
            with self.subTest(field=field):
                doc = copy.deepcopy(self.receipt)
                if field == 'profile':
                    doc['phases'][1]['draft']['evidence_request']['payload']['profile'] = value
                else:
                    doc['simulator_scenario'] = value
                    for phase in doc['phases']:
                        phase['draft']['evidence_request']['payload']['scenario'] = value
                with self.assertRaises(ValueError):
                    bind_play_receipt(doc, doc['scenario_id'])

    def test_rejects_mismatches_and_incomplete_play(self):
        for field, value in [('complete', False), ('final_phase', 'DEGRADED'),
                             ('sim_run_id', 'RUN-FOREIGN'), ('enterprise_ingested', True),
                             ('production_authorized', True)]:
            with self.subTest(field=field):
                doc = copy.deepcopy(self.receipt)
                doc[field] = value
                with self.assertRaises(ValueError):
                    bind_play_receipt(doc, doc['scenario_id'])
        with self.assertRaises(ValueError):
            bind_play_receipt(self.receipt, 'storage.block.powermax.path-loss')
        doc = copy.deepcopy(self.receipt)
        doc['scenario_id'] = 'storage.block.powermax.path-loss'
        with self.assertRaises(ValueError):
            bind_play_receipt(doc, doc['scenario_id'])
        doc = copy.deepcopy(self.receipt)
        doc['physical_io_verified'] = True
        with self.assertRaises(ValueError):
            bind_play_receipt(doc, doc['scenario_id'])
        doc = copy.deepcopy(self.receipt)
        doc['phases'][1]['revision'] = 7
        with self.assertRaises(ValueError):
            bind_play_receipt(doc, doc['scenario_id'])


if __name__ == '__main__':
    unittest.main()
