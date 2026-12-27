"""E35 compatibility tests for stored advisory references only."""
from copy import deepcopy
import unittest

from enterprise_context import digest
from learned_decision_projection import validate_sre_projection
from sre_skill_candidate import candidate


class StoredSreTests(unittest.TestCase):
    def setUp(self):
        run = 'RUN-6E6A59E17DBB29A1'
        resource = 'NODE-CI-ENT-K8S-PAR'
        skill = candidate(resource)
        data = dict(run_id=run, reference_id=skill['id'], sha256=skill['sha256'])
        cid = 'REF-' + digest(data)
        self.ref = dict(data, citation_id=cid, resource=resource, version=1,
                        observed_evidence=False, model_reviews={
                            'ANALYST': 'APPLICABLE_CHECK', 'CRITIC': 'UNCERTAIN'})
        self.decision = dict(run_ids=[run], sre_references=[self.ref],
                             analyst=dict(candidate_id='C1', reference_ids=[cid]),
                             critic=dict(candidate_id='C1', reference_ids=[]))

    def test_legacy(self):
        validate_sre_projection({})

    def test_preserve_disagreement(self):
        before = deepcopy(self.decision)
        validate_sre_projection(self.decision)
        self.assertEqual(self.decision, before)

    def test_non_citing_candidate_requires_explicit_review(self):
        for verdict in ('UNCERTAIN', 'NOT_APPLICABLE'):
            with self.subTest(verdict=verdict):
                self.ref['model_reviews']['CRITIC'] = verdict
                validate_sre_projection(self.decision)
                del self.ref['model_reviews']['CRITIC']
                with self.assertRaises(ValueError):
                    validate_sre_projection(self.decision)
        self.decision['critic']['candidate_id'] = None
        validate_sre_projection(self.decision)
        self.decision['critic'] = None
        validate_sre_projection(self.decision)

    def test_invalid_claims(self):
        for key, value in [('observed_evidence', True), ('action_authorized', True),
                           ('run_id', 'RUN-0000000000000000'), ('version', True),
                           ('model_reviews', {'ANALYST': 'UNCERTAIN'}),
                           ('resource', 'NODE-CI-ENT-POD-PAY')]:
            with self.subTest(key=key):
                bad = deepcopy(self.decision)
                bad['sre_references'][0][key] = value
                with self.assertRaises(ValueError):
                    validate_sre_projection(bad)

    def test_duplicate_reference(self):
        self.decision['sre_references'].append(self.ref)
        with self.assertRaises(ValueError):
            validate_sre_projection(self.decision)

    def test_substituted_hash_with_matching_citation(self):
        self.ref['sha256'] = '0' * 64
        cid = 'REF-' + digest({k: self.ref[k] for k in ('run_id', 'reference_id', 'sha256')})
        self.ref['citation_id'] = cid
        self.decision['analyst']['reference_ids'] = [cid]
        with self.assertRaises(ValueError):
            validate_sre_projection(self.decision)

    def test_sqlite_readback_rejects_rehashed_invalid_reference(self):
        import json
        import sqlite3
        import tempfile
        from contextlib import closing
        from pathlib import Path
        from types import SimpleNamespace
        from gamma_ai_telemetry import decision_snapshot

        ids = ['RUN-' + c * 16 for c in 'AB']
        key = 'AI-' + 'a' * 32
        common = dict(review_id=key, run_ids=ids, state='UNKNOWN',
                      context_sha256='1' * 64, production_authorized=False,
                      operational_decision='DENY')
        record = dict(common, classification='SYNTHETIC_AI_INVOCATION_LEDGER_E23',
                      recorded_at='2026-12-26T19:39:48+00:00',
                      correlation_sha256='2' * 64, invocations=[])
        decision = dict(common, classification='SYNTHETIC_AI_DECISION_HANDOFF',
                        receipt_sha256=digest(record), action_authorized=False)
        with tempfile.TemporaryDirectory() as root:
            clock = SimpleNamespace(path=Path(root) / 'world.sqlite3')
            with closing(sqlite3.connect(clock.path)) as db:
                for table, obj in [('ai_invocation_reviews', record),
                                   ('ai_decision_handoffs', decision)]:
                    db.execute(f'CREATE TABLE {table}(review_id,payload,payload_hash)')
                    db.execute(f'INSERT INTO {table} VALUES (?,?,?)',
                               (key, json.dumps(obj), digest(obj)))
                db.commit()
                snapshot = decision_snapshot(clock, key, ids)
                self.assertFalse(snapshot['inference_performed'])
                self.assertFalse(snapshot['action_authorized'])
                decision['sre_references'] = [{'observed_evidence': True}]
                db.execute('UPDATE ai_decision_handoffs SET payload=?,payload_hash=?',
                           (json.dumps(decision), digest(decision)))
                db.commit()
                with self.assertRaises(ValueError):
                    decision_snapshot(clock, key, ids)
