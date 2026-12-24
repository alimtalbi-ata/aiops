import base64
import copy
import hashlib
import json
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
            packet = {'run_id': self.receipt['sim_run_id'],
                      'simulator_instance': self.receipt['simulator_instance'],
                      'revision': revision, 'profile': 'ontap', 'scenario': 'path-loss',
                      'data': {'paths': {'active_paths': (2, 1, 2)[revision - 1],
                                         'path_a_available': True,
                                         'path_b_available': revision != 2}},
                      'api_version': 'aiops-storage-mock/v1', 'resource': 'bundle',
                      'vendor_api_compatible': False, 'simulated': True,
                      'physical_io_verified': False, 'production_authorized': False}
            raw = json.dumps(packet, sort_keys=True).encode()
            digest = hashlib.sha256(raw).hexdigest()
            phase['draft'] = {
                'result': 'STORAGE_EVIDENCE_DRAFT_ONLY',
                'submitted': False, 'core_written': False, 'evidence_written': False,
                'action_authorized': False, 'physical_io_verified': False,
                'production_authorized': False,
                'evidence_request': {
                    'source': 'aiops-storage-sim-lab/v1',
                    'external_id': f"{self.receipt['sim_run_id']}:{self.receipt['simulator_instance']}:{revision}",
                    'provenance': {'source_contract': 'aiops-storage-mock/v1',
                                   'synthetic': True, 'scope': 'LAB',
                                   'sim_run_id': self.receipt['sim_run_id'],
                                   'simulator_instance': self.receipt['simulator_instance'],
                                   'revision': revision, 'profile': 'ontap',
                                   'input_sha256': digest},
                    'payload': {
                    'source_packet_base64': base64.b64encode(raw).decode(),
                    'input_sha256': digest,
                    'schema': 'aiops-storage-evidence-draft/v1',
                    'sim_run_id': self.receipt['sim_run_id'],
                    'simulator_instance': self.receipt['simulator_instance'],
                    'profile': 'ontap',
                    'scenario': 'path-loss', 'revision': revision,
                    'production_authorized': False, 'physical_io_verified': False,
                    'signals': {'active_paths': (2, 1, 2)[revision - 1]}}}}

    def test_rejects_overflowing_json_float_even_with_valid_digest(self):
        doc = copy.deepcopy(self.receipt)
        request = doc["phases"][0]["draft"]["evidence_request"]
        raw = base64.b64decode(request["payload"]["source_packet_base64"])
        forged = raw[:-1] + b', "unexpected_metric": 1e999}'
        digest = hashlib.sha256(forged).hexdigest()
        request["payload"]["source_packet_base64"] = base64.b64encode(forged).decode()
        request["payload"]["input_sha256"] = digest
        request["provenance"]["input_sha256"] = digest
        with self.assertRaisesRegex(ValueError, "nonfinite source packet"):
            bind_play_receipt(doc, doc["scenario_id"])

    def test_rejects_duplicate_source_packet_json_keys(self):
        doc = copy.deepcopy(self.receipt)
        request = doc["phases"][0]["draft"]["evidence_request"]
        raw = base64.b64decode(request["payload"]["source_packet_base64"])
        forged = raw[:-1] + b', "revision": 1}'
        digest = hashlib.sha256(forged).hexdigest()
        request["payload"]["source_packet_base64"] = base64.b64encode(forged).decode()
        request["payload"]["input_sha256"] = digest
        request["provenance"]["input_sha256"] = digest
        with self.assertRaisesRegex(ValueError, "duplicate source packet"):
            bind_play_receipt(doc, doc["scenario_id"])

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

    def test_rejects_observed_path_signal_not_in_source_packet(self):
        doc = copy.deepcopy(self.receipt)
        request = doc['phases'][1]['draft']['evidence_request']
        request['payload']['signals']['active_paths'] = 2
        with self.assertRaises(ValueError):
            bind_play_receipt(doc, doc['scenario_id'])

    def test_rejects_oversized_packet_before_decode(self):
        doc = copy.deepcopy(self.receipt)
        doc['phases'][1]['draft']['evidence_request']['payload']['source_packet_base64'] = 'A' * 87388
        with self.assertRaisesRegex(ValueError, 'oversized source packet'):
            bind_play_receipt(doc, doc['scenario_id'])

    def test_rejects_missing_or_tampered_packet_provenance(self):
        for mutation in ('packet', 'digest', 'provenance', 'external_id', 'source'):
            with self.subTest(mutation=mutation):
                doc = copy.deepcopy(self.receipt)
                request = doc['phases'][1]['draft']['evidence_request']
                if mutation == 'packet':
                    request['payload']['source_packet_base64'] = 'not-base64!'
                elif mutation == 'digest':
                    request['payload']['input_sha256'] = '0' * 64
                elif mutation == 'provenance':
                    request['provenance']['scope'] = 'PROD'
                elif mutation == 'external_id':
                    request['external_id'] = 'foreign'
                else:
                    request['source'] = 'foreign'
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
