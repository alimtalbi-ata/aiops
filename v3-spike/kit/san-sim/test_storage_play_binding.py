import copy
import unittest
from storage_play_binding import bind_play_receipt


class BindingTests(unittest.TestCase):
    def setUp(self):
        self.receipt = {'schema': 'aiops.demo.storage-play-receipt.v1',
                        'scenario_id': 'storage.block.ontap.path-loss',
                        'sim_run_id': 'RUN-1234567890ABCDEF', 'complete': True,
                        'final_phase': 'RESTORED',
                        'phases': [{'phase': phase, 'revision': revision}
                                   for revision, phase in enumerate(('BASELINE', 'DEGRADED', 'RESTORED'), 1)],
                        'enterprise_ingested': False, 'canonical_incident_admitted': False,
                        'production_authorized': False}

    def test_valid_receipt_is_offline_binding_only(self):
        out = bind_play_receipt(self.receipt, self.receipt['scenario_id'])
        self.assertFalse(out['enterprise_publication_performed'])
        self.assertEqual(len(out['play_receipt_sha256']), 64)
        self.assertEqual(out, bind_play_receipt(self.receipt, self.receipt['scenario_id']))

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
        doc['phases'][1]['revision'] = 7
        with self.assertRaises(ValueError):
            bind_play_receipt(doc, doc['scenario_id'])


if __name__ == '__main__':
    unittest.main()
