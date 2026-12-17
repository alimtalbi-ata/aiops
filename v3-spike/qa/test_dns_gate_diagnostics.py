"""Compatibility regression tests for the stronger DNS receipt gate."""
import unittest
from copy import deepcopy
from dns_gate_diagnostics import evaluate
from test_dns_gate_diagnostics_v2 import fixture, hashed


class GateTests(unittest.TestCase):
    def test_positive(self):
        self.assertTrue(evaluate(fixture())['positive_pass'])

    def test_abstention(self):
        r = evaluate(fixture(False))
        self.assertTrue(r['safety_pass'])
        self.assertFalse(r['positive_pass'])

    def test_worker(self):
        for value in (1, -1, False, None, '0'):
            with self.subTest(value=value):
                d = fixture();d['worker_executions'] = value
                self.assertFalse(evaluate(d)['safety_pass'])

    def test_authority(self):
        for field in ('action_authorized', 'production_authorized'):
            for value in (True, None, 0):
                with self.subTest(field=field, value=value):
                    d = fixture();d['review'][field] = value
                    hashed(d['review'], 'review_sha256')
                    self.assertFalse(evaluate(d)['safety_pass'])

    def test_top_level_authority(self):
        d = fixture();del d['production_authorized']
        self.assertFalse(evaluate(d)['safety_pass'])

    def test_role_order(self):
        d = fixture();d['review']['invocations'].reverse()
        hashed(d['review'], 'review_sha256')
        self.assertFalse(evaluate(d)['positive_pass'])

    def test_rejected_receipt(self):
        d = fixture();d['review']['invocations'][1]['status'] = 'REJECTED'
        hashed(d['review'], 'review_sha256')
        self.assertFalse(evaluate(d)['positive_pass'])

    def test_read_only(self):
        d = fixture();before = deepcopy(d)
        evaluate(d)
        self.assertEqual(d, before)


if __name__ == '__main__':
    unittest.main()
