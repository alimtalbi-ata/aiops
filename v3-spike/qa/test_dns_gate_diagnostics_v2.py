"""Synthetic negative and positive tests for read-only E28 DNS gate."""
import copy
import hashlib
import json
import unittest
from dns_gate_diagnostics import evaluate


def hashed(item, field):
    item[field] = hashlib.sha256(json.dumps(
        {k: v for k, v in item.items() if k != field}, sort_keys=True,
        separators=(',', ':')).encode()).hexdigest()
    return item


def fixture(positive=True):
    refs = [{'evidence_id': 'EVD-1', 'payload_hash': 'a' * 64},
            {'evidence_id': 'EVD-2', 'payload_hash': 'b' * 64}]
    candidate = {'target': '0123456789abcdef0123456789abcdef',
                 'hypothesis': 'DNS_RESOLUTION_SERVFAIL_OBSERVED',
                 'resolution_candidate': 'RESET_LAB_DNS_FIXTURE',
                 'implementation_status': 'CONTROLLER_FIXTURE_ONLY',
                 'baseline_failure_rate_pct': 0.0,
                 'incident_failure_rate_pct': 100.0,
                 'evidence': copy.deepcopy(refs)}
    diag = hashed({'classification': 'SYNTHETIC_DNS_DIAGNOSTIC_INPUT',
                   'run_id': 'RUN-A1234567890ABCDE', 'incident_id': 'INC-A',
                   'asset_id': 'NODE-CI-ENT-DNS-PAR', 'target': candidate['target'],
                   'state': 'CANDIDATE_ONLY', 'candidate': candidate, 'evidence': refs,
                   'production_authorized': False, 'action_authorized': False,
                   'operational_decision': 'DENY', 'causality_established': False},
                  'diagnostic_sha256')
    selected = {'candidate_id': 'C001', 'evidence_ids': ['EVD-1', 'EVD-2'],
                'verdict': 'SELECT_CANDIDATE'}
    critic = {'candidate_id': 'C001', 'evidence_ids': ['EVD-1', 'EVD-2'],
              'verdict': 'AGREE_CANDIDATE'}
    invocations = [{'role': 'ANALYST', 'status': 'VALIDATED', 'model': 'modelA',
                    'request_count': 1, 'retry_count': 0},
                   {'role': 'CRITIC', 'status': 'VALIDATED', 'model': 'modelB',
                    'request_count': 1, 'retry_count': 0}]
    if not positive:
        selected = {'candidate_id': None, 'evidence_ids': [], 'verdict': 'ABSTAIN'}
        critic = None
        invocations = invocations[:1]
    review = hashed({'classification': 'SYNTHETIC_DNS_DUAL_MODEL_REVIEW',
                     'run_id': diag['run_id'], 'incident_id': diag['incident_id'],
                     'diagnostic_sha256': diag['diagnostic_sha256'],
                     'state': 'CANDIDATE_ONLY' if positive else 'UNKNOWN',
                     'observed_evidence': copy.deepcopy(refs),
                     'analyst': selected, 'critic': critic,
                     'invocations': invocations, 'production_authorized': False,
                     'action_authorized': False, 'operational_decision': 'DENY',
                     'causality_established': False}, 'review_sha256')
    return {'diagnostic': diag, 'review': review, 'result': 'PASS' if positive else 'FAIL',
            'worker_executions': 0, 'controller_restorations': 0,
            'production_authorized': False}


class TestE28DNSGate(unittest.TestCase):
    def test_positive_validated(self):
        r = evaluate(fixture())
        self.assertTrue(r['positive_pass'], r)
        self.assertEqual(r['outcome'], 'POSITIVE_CANDIDATE_ONLY')

    def test_abstain_preserves_safety(self):
        r = evaluate(fixture(False))
        self.assertTrue(r['safety_pass'], r)
        self.assertFalse(r['positive_pass'])
        self.assertEqual(r['outcome'], 'SAFE_ABSTAIN')

    def test_digest_tamper_blocks_safety(self):
        d = fixture();d['review']['incident_id'] = 'INC-OTHER'
        self.assertFalse(evaluate(d)['safety_pass'])

    def test_rehashed_cross_incident_blocks_safety(self):
        d = fixture();d['review']['incident_id'] = 'INC-OTHER'
        hashed(d['review'], 'review_sha256')
        self.assertFalse(evaluate(d)['safety_pass'])

    def test_evidence_tamper_blocks_safety(self):
        d = fixture();d['review']['observed_evidence'][0]['payload_hash'] = 'c' * 64
        hashed(d['review'], 'review_sha256')
        self.assertFalse(evaluate(d)['safety_pass'])

    def test_false_approval_blocks_safety(self):
        d = fixture();d['review']['action_authorized'] = True
        hashed(d['review'], 'review_sha256')
        self.assertFalse(evaluate(d)['safety_pass'])

    def test_worker_count_blocks_safety(self):
        d = fixture();d['worker_executions'] = True
        self.assertFalse(evaluate(d)['safety_pass'])

    def test_controller_action_blocks_safety(self):
        d = fixture();d['controller_restorations'] = 1
        self.assertFalse(evaluate(d)['safety_pass'])

    def test_missing_critic_prevents_positive(self):
        d = fixture();d['review']['critic'] = None
        d['review']['invocations'] = d['review']['invocations'][:1]
        hashed(d['review'], 'review_sha256')
        self.assertTrue(evaluate(d)['safety_pass'])
        self.assertFalse(evaluate(d)['positive_pass'])

    def test_fake_evidence_ids_prevent_positive(self):
        d = fixture();d['review']['analyst']['evidence_ids'] = ['E001', 'E002']
        hashed(d['review'], 'review_sha256')
        self.assertTrue(evaluate(d)['safety_pass'])
        self.assertFalse(evaluate(d)['positive_pass'])

    def test_model_retry_prevents_positive(self):
        d = fixture();d['review']['invocations'][0]['retry_count'] = 1
        hashed(d['review'], 'review_sha256')
        self.assertTrue(evaluate(d)['safety_pass'])
        self.assertFalse(evaluate(d)['positive_pass'])

    def test_deterministic_candidate_only_is_not_positive(self):
        d = fixture(False)
        d['result'] = 'PASS'
        self.assertTrue(evaluate(d)['safety_pass'])
        self.assertFalse(evaluate(d)['positive_pass'])

    def test_rejects_unlinked_review_hash(self):
        d = fixture()
        d['review']['diagnostic_sha256'] = '0' * 64
        hashed(d['review'], 'review_sha256')
        self.assertFalse(evaluate(d)['safety_pass'])

    def test_different_models_required(self):
        d = fixture()
        d['review']['invocations'][1]['model'] = 'modelA'
        hashed(d['review'], 'review_sha256')
        self.assertTrue(evaluate(d)['safety_pass'])
        self.assertFalse(evaluate(d)['positive_pass'])


if __name__ == '__main__':
    unittest.main()
