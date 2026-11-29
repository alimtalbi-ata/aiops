"""Isolated adapter contract tests. Mocked Core/Graph, no live runtime claim."""
import copy
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from types import ModuleType, SimpleNamespace
import sys
import unittest

here = str(Path(__file__).resolve().parent)
sys.path.insert(0, here)


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True,
                                     separators=(',', ':')).encode()).hexdigest()


def index_references(rows):
    if not isinstance(rows, list) or not 1 <= len(rows) <= 20:
        raise ValueError('bad evidence rows')
    refs = {}
    for r in rows:
        eid, h = r['evidence_id'], r['payload_hash']
        if eid in refs or len(h) != 64:
            raise ValueError('duplicate evidence')
        refs[eid] = {'evidence_id': eid, 'payload_hash': h}
    return refs


# These mocks replace upstream validation ONLY for this isolated unit suite.
# Existing contract tests cover validation; actual Core/Graph CI remains pending.
stubs = {name: ModuleType(name) for name in (
    'dns_diagnostic', 'dns_measurement', 'enterprise_context',
    'evidence_retrieval', 'incident_adapter_contract')}
stubs['dns_diagnostic'].diagnose = lambda core, ctx, graph: graph['diagnostic']
stubs['dns_measurement'].ROOT = 'NODE-CI-ENT-DNS-PAR'
stubs['enterprise_context'].digest = digest
stubs['evidence_retrieval'].index_references = index_references
c = stubs['incident_adapter_contract']
c.SCHEMA = 'incident-adapter/v1'
c.LAB_CLASSIFICATION = 'SYNTHETIC_LAB_ADAPTER_OBSERVATION'
c.ADVICE_CLASSIFICATION = 'SYNTHETIC_LAB_ADAPTER_ADVICE'
c.validate_observation = lambda obj, **kwargs: SimpleNamespace(
    tenant_id=obj['tenant_id'], asset_id=obj['asset_id'], run_id=obj['run_id'],
    incident_id=obj['incident_id'], evidence=tuple(SimpleNamespace(
        ref_id=e['ref_id'], sha256=e['sha256']) for e in obj['evidence']),
    observation_sha256=obj['observation_sha256'])
c.validate_advice = lambda obj, obs: SimpleNamespace(
    state=obj['state'], resolution_candidate=obj['resolution_candidate'],
    observation_sha256=obj['observation_sha256'], advice_sha256=obj['advice_sha256'])
c.candidate_for_policy = lambda obs, advice: {
    'state': advice.state, 'resolution_candidate': advice.resolution_candidate,
    'action_authorized': False, 'production_authorized': False,
    'operational_decision': 'DENY', 'worker_submission': None}

# Load with temporary mocked imports; restore sys.modules immediately.
# Shared unittest discovery must not inherit these replacement validators.
from importlib.util import module_from_spec, spec_from_file_location
from unittest.mock import patch
spec = spec_from_file_location('dns_incident_adapter_isolated',
    str(Path(__file__).resolve().parents[1] / 'vertical' / 'dns_incident_adapter.py'))
with patch.dict(sys.modules, stubs):
    bridge = module_from_spec(spec)
    spec.loader.exec_module(bridge)

def fixtures(positive=True):
    rid = 'RUN-0123456789ABCDEF'
    iid = 'INC-CI-INGEST-' + 'a' * 32
    root = 'NODE-CI-ENT-DNS-PAR'
    target = 'f' * 32
    times = ['2026-11-29T20:00:00Z', '2026-11-29T20:01:00Z']
    refs = [{'evidence_id': 'EV-1', 'payload_hash': 'a' * 64},
            {'evidence_id': 'EV-2', 'payload_hash': 'b' * 64}]
    rows = [{'evidence_id': ref['evidence_id'], 'payload_hash': ref['payload_hash'],
             'signal': {'source': 'metric:lab-dns-probe', 'tenant': 'synthetic-demo',
                        'enterprise': {'asset_id': root, 'occurred_at': t,
                                       'dns_measurement': {'phase': phase}}}}
            for ref, t, phase in zip(refs, times, ['baseline', 'incident'])]
    candidate = {'resolution_candidate': 'RESET_LAB_DNS_FIXTURE',
                 'hypothesis': 'DNS_RESOLUTION_SERVFAIL_OBSERVED'}
    diag = {'run_id': rid, 'incident_id': iid, 'asset_id': root,
            'state': 'CANDIDATE_ONLY', 'candidate': candidate, 'evidence': refs}
    diag['diagnostic_sha256'] = digest(diag)
    core = {'run': {'run_id': rid, 'incident_id': iid}}
    ctx = {'run_id': rid, 'root': root, 'verified_signals': rows}
    selected = {'candidate_id': 'C001', 'evidence_ids': ['EV-1', 'EV-2'],
                'verdict': 'SELECT_CANDIDATE'}
    critic = {'candidate_id': 'C001', 'evidence_ids': ['EV-1', 'EV-2'],
              'verdict': 'AGREE_CANDIDATE'}
    inv = [{'role': 'ANALYST', 'status': 'VALIDATED', 'request_count': 1,
            'retry_count': 0, 'model': 'mA'},
           {'role': 'CRITIC', 'status': 'VALIDATED', 'request_count': 1,
            'retry_count': 0, 'model': 'mB'}]
    if not positive:
        selected = {'candidate_id': None, 'evidence_ids': [], 'verdict': 'ABSTAIN'}
        critic = None
        inv = inv[:1]
    review = {'classification': 'SYNTHETIC_DNS_DUAL_MODEL_REVIEW',
              'diagnostic_sha256': diag['diagnostic_sha256'], 'run_id': rid,
              'incident_id': iid, 'state': 'CANDIDATE_ONLY' if positive else 'UNKNOWN',
              'action_authorized': False, 'production_authorized': False,
              'operational_decision': 'DENY', 'causality_established': False,
              'observed_evidence': copy.deepcopy(refs),
              'analyst': selected, 'critic': critic, 'invocations': inv}
    review['review_sha256'] = digest(review)
    return core, ctx, diag, review


class DNSAdapterTests(unittest.TestCase):
    def setUp(self):
        self.core, self.ctx, self.diag, self.review = fixtures()
        self.rid = self.core['run']['run_id']

    def observe(self):
        reader = lambda rid: (self.core, self.ctx)
        return bridge.observe(reader, {'diagnostic': self.diag},
                              run_id=self.rid, tenant_id='synthetic-demo',
                              now=datetime(2026, 11, 29, 20, 1, 30, tzinfo=timezone.utc))

    def test_positive_advice_never_authorizes(self):
        obs, diag, _ = self.observe()
        a, hand = bridge.advise(obs, diag, self.review)
        self.assertEqual(a.state, 'CANDIDATE_ONLY')
        self.assertEqual(hand['resolution_candidate'], 'RESET_LAB_DNS_FIXTURE')
        self.assertIs(hand['action_authorized'], False)
        self.assertIsNone(hand['worker_submission'])

    def test_observation_evidence_timestamps(self):
        obs, _, raw = self.observe()
        self.assertEqual(len(obs.evidence), 2)
        self.assertEqual(raw['window_end'], '2026-11-29T20:01:00Z')
        self.assertEqual([x['observed_at'] for x in raw['evidence']],
                         ['2026-11-29T20:00:00Z', '2026-11-29T20:01:00Z'])

    def test_abstention_no_candidate(self):
        self.core, self.ctx, self.diag, self.review = fixtures(False)
        obs, diag, _ = self.observe()
        a, hand = bridge.advise(obs, diag, self.review)
        self.assertEqual(a.state, 'UNKNOWN')
        self.assertIsNone(hand['resolution_candidate'])

    def test_disputed_no_candidate(self):
        self.review['state'] = 'DISPUTED'
        self.review['critic']['verdict'] = 'CHALLENGE_CANDIDATE'
        self.review['review_sha256'] = digest({
            k: v for k, v in self.review.items() if k != 'review_sha256'})
        obs, diag, _ = self.observe()
        _, hand = bridge.advise(obs, diag, self.review)
        self.assertIsNone(hand['resolution_candidate'])

    def test_missing_critic_rejected(self):
        self.review['invocations'].pop()
        self.review['review_sha256'] = digest({
            k: v for k, v in self.review.items() if k != 'review_sha256'})
        obs, diag, _ = self.observe()
        with self.assertRaises(ValueError):
            bridge.advise(obs, diag, self.review)

    def test_same_model_rejected(self):
        self.review['invocations'][1]['model'] = 'mA'
        self.review['review_sha256'] = digest({
            k: v for k, v in self.review.items() if k != 'review_sha256'})
        obs, diag, _ = self.observe()
        with self.assertRaises(ValueError):
            bridge.advise(obs, diag, self.review)

    def test_replay_retry_rejected(self):
        self.review['invocations'][0]['retry_count'] = 1
        self.review['review_sha256'] = digest({
            k: v for k, v in self.review.items() if k != 'review_sha256'})
        obs, diag, _ = self.observe()
        with self.assertRaises(ValueError):
            bridge.advise(obs, diag, self.review)

    def test_evidence_tamper_rejected(self):
        self.review['observed_evidence'][0]['payload_hash'] = 'd' * 64
        self.review['review_sha256'] = digest({
            k: v for k, v in self.review.items() if k != 'review_sha256'})
        obs, diag, _ = self.observe()
        with self.assertRaises(ValueError):
            bridge.advise(obs, diag, self.review)

    def test_rehashed_incident_spoof_rejected(self):
        self.review['incident_id'] = 'INC-FORGED'
        self.review['review_sha256'] = digest({
            k: v for k, v in self.review.items() if k != 'review_sha256'})
        obs, diag, _ = self.observe()
        with self.assertRaises(ValueError):
            bridge.advise(obs, diag, self.review)

    def test_rehashed_authorization_rejected(self):
        self.review['action_authorized'] = True
        self.review['review_sha256'] = digest({
            k: v for k, v in self.review.items() if k != 'review_sha256'})
        obs, diag, _ = self.observe()
        with self.assertRaises(ValueError):
            bridge.advise(obs, diag, self.review)

    def test_changed_observation_evidence_rejected(self):
        self.ctx['verified_signals'][0]['payload_hash'] = 'd' * 64
        with self.assertRaises(ValueError):
            self.observe()

    def test_wrong_scoped_run_rejected(self):
        self.ctx['run_id'] = 'RUN-OTHER'
        with self.assertRaises(ValueError):
            self.observe()

    def test_duplicate_phase_rejected(self):
        self.ctx['verified_signals'][1]['signal']['enterprise']['dns_measurement']['phase'] = 'baseline'
        with self.assertRaises(ValueError):
            self.observe()

    def test_observation_is_read_only(self):
        original = copy.deepcopy((self.core, self.ctx, self.diag, self.review))
        obs, diag, _ = self.observe()
        bridge.advise(obs, diag, self.review)
        self.assertEqual((self.core, self.ctx, self.diag, self.review), original)


if __name__ == '__main__':
    unittest.main()
