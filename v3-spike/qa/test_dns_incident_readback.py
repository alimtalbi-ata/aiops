"""Readback tests with actual DNS/contract validators; only readers are fakes."""
import copy
from datetime import datetime, timezone
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "vertical"))
from dns_incident_adapter import observe, readback_policy_candidate, bind_live_review
from enterprise_context import digest
from test_dns_incident_adapter_real_modules import (
    LabGraph, canonical_context, model_review, NOW, RUN, TENANT,
)


class DNSReadbackTests(unittest.TestCase):
    def setUp(self):
        self.core, self.context = canonical_context()
        _, diagnostic, _ = observe(
            lambda _rid: (self.core, self.context),
            LabGraph(), run_id=RUN, tenant_id=TENANT, now=NOW)
        self.review = model_review(diagnostic)

    def call(self, read_context=None, read_review=None, now=NOW):
        context_reader = read_context or (lambda _rid: (self.core, self.context))
        review_reader = read_review or (lambda _rid: self.review)
        return readback_policy_candidate(
            context_reader, review_reader, LabGraph(),
            run_id=RUN, tenant_id=TENANT, now=now)

    def test_normalized_persisted_signal_has_no_explicit_tenant(self):
        from ingestion_demo import ingest
        from dns_measurement import ROOT,record
        from dns_incident_adapter import bind_live_review
        rows=[]
        for row in self.context['verified_signals']:
            scope=row['signal']['enterprise']
            m=scope['dns_measurement']
            rows.append(record(m['target'],m['phase'],m['window'],scope['occurred_at']))
        signals=ingest(rows)['incidents'][0]['evidence']
        self.assertTrue(all('tenant' not in s and 'sha256' in s for s in signals))
        self.context['verified_signals']=[
            {'evidence_id':'EV-CANONICAL-'+str(i),'payload_hash':digest(s),'signal':s}
            for i,s in enumerate(signals)]
        self.context['evidence']=[{k:r[k] for k in ('evidence_id','payload_hash')}
                                  for r in self.context['verified_signals']]
        def read(rid):
            self.assertEqual(rid,RUN)
            return self.core,self.context
        first,diag,_=observe(read,LabGraph(),run_id=RUN,tenant_id=TENANT,now=NOW)
        review=model_review(diag)
        bridge=bind_live_review(first,diag,review,read,LabGraph(),run_id=RUN,tenant_id=TENANT,now=NOW)
        self.assertEqual(bridge['handoff']['state'],'CANDIDATE_ONLY')
        self.assertIsNone(bridge['handoff']['worker_submission'])
        with self.assertRaises(ValueError):
            observe(read,LabGraph(),run_id=RUN,tenant_id='foreign-tenant',now=NOW)
        original=copy.deepcopy(self.context)
        for mutation in (lambda s:s.update(sha256='f'*64),
                         lambda s:s.pop('sha256'),
                         lambda s:s.update(tenant='foreign-tenant')):
            self.context=copy.deepcopy(original)
            mutation(self.context['verified_signals'][0]['signal'])
            with self.assertRaises(ValueError):
                observe(read,LabGraph(),run_id=RUN,tenant_id=TENANT,now=NOW)

    def test_live_review_bridge_rechecks_canonical_scope(self):
        def read(rid):
            self.assertEqual(rid, RUN)
            return self.core, self.context
        first, diag, wire = observe(read, LabGraph(), run_id=RUN, tenant_id=TENANT, now=NOW)
        bridge = bind_live_review(first, diag, self.review, read, LabGraph(),
                                  run_id=RUN, tenant_id=TENANT, now=NOW)
        self.assertEqual(bridge['observation'], wire)
        self.assertEqual(bridge['handoff']['state'], 'CANDIDATE_ONLY')
        self.assertEqual(bridge['handoff']['resolution_candidate'], 'RESET_LAB_DNS_FIXTURE')
        self.assertEqual(bridge['handoff']['observation_sha256'], wire['observation_sha256'])
        self.assertEqual(bridge['handoff']['advice_sha256'], bridge['advice_sha256'])
        self.assertIs(bridge['review_persistence_attested'], False)
        self.assertIs(bridge['handoff']['action_authorized'], False)
        self.assertIsNone(bridge['handoff']['worker_submission'])
        for state in ('UNKNOWN', 'DISPUTED'):
            with self.subTest(state=state):
                x = bind_live_review(first, diag, model_review(diag, state), read, LabGraph(),
                                     run_id=RUN, tenant_id=TENANT, now=NOW)
                self.assertIsNone(x['handoff']['resolution_candidate'])
        with self.assertRaises(ValueError):
            bind_live_review(first, diag, self.review, read, LabGraph(),
                             run_id=RUN, tenant_id='foreign-tenant', now=NOW)
        with self.assertRaises(ValueError):
            bind_live_review(first, diag, self.review, read, LabGraph(),
                             run_id=RUN, tenant_id=TENANT,
                             now=datetime(2026, 11, 29, 20, 20, tzinfo=timezone.utc))
        # Change the complete canonical Evidence inventory consistently:
        # even a freshly valid envelope must not bind to the earlier review.
        self.context['evidence'][0]['payload_hash'] = 'c' * 64
        self.context['verified_signals'][0]['payload_hash'] = 'c' * 64
        with self.assertRaisesRegex(ValueError, 'changed during model review'):
            bind_live_review(first, diag, self.review, read, LabGraph(),
                             run_id=RUN, tenant_id=TENANT, now=NOW)

    def test_positive_is_non_executable(self):
        advice, handoff = self.call()
        self.assertEqual(advice.state, "CANDIDATE_ONLY")
        self.assertEqual(handoff["resolution_candidate"], "RESET_LAB_DNS_FIXTURE")
        self.assertIs(handoff["action_authorized"], False)
        self.assertIs(handoff["production_authorized"], False)
        self.assertEqual(handoff["operational_decision"], "DENY")
        self.assertIsNone(handoff["worker_submission"])

    def test_abstention_remains_non_executable(self):
        self.review = model_review({
            "diagnostic_sha256": self.review["diagnostic_sha256"],
            "run_id": RUN, "incident_id": self.review["incident_id"],
            "evidence": self.review["observed_evidence"]}, "UNKNOWN")
        advice, handoff = self.call()
        self.assertEqual(advice.state, "UNKNOWN")
        self.assertIsNone(handoff["resolution_candidate"])

    def test_dissent_remains_non_executable(self):
        self.review = model_review({
            "diagnostic_sha256": self.review["diagnostic_sha256"],
            "run_id": RUN, "incident_id": self.review["incident_id"],
            "evidence": self.review["observed_evidence"]}, "DISPUTED")
        advice, handoff = self.call()
        self.assertEqual(advice.state, "DISPUTED")
        self.assertIsNone(handoff["resolution_candidate"])

    def test_reads_context_and_review_twice(self):
        reads = {"context": 0, "review": 0}
        def context_reader(_rid):
            reads["context"] += 1
            return self.core, self.context
        def review_reader(_rid):
            reads["review"] += 1
            return self.review
        self.call(context_reader, review_reader)
        self.assertEqual(reads, {"context": 2, "review": 2})

    def test_rejects_changed_evidence_between_reads(self):
        calls = 0
        def context_reader(_rid):
            nonlocal calls
            calls += 1
            if calls == 2:
                self.context["evidence"][0]["payload_hash"] = "c" * 64
                self.context["verified_signals"][0]["payload_hash"] = "c" * 64
            return self.core, self.context
        with self.assertRaisesRegex(ValueError, "changed during readback"):
            self.call(read_context=context_reader)

    def test_rejects_changed_review_between_reads(self):
        calls = 0
        def review_reader(_rid):
            nonlocal calls
            calls += 1
            altered = copy.deepcopy(self.review)
            if calls == 2:
                altered["state"] = "UNKNOWN"
                altered["review_sha256"] = digest({
                    k: v for k, v in altered.items() if k != "review_sha256"})
            return altered
        with self.assertRaisesRegex(ValueError, "changed during readback"):
            self.call(read_review=review_reader)

    def test_rejects_stale_context(self):
        future = datetime(2026, 11, 29, 20, 20, 0, tzinfo=timezone.utc)
        with self.assertRaises(ValueError):
            self.call(now=future)

    def test_rejects_changed_run_identity(self):
        calls = 0
        def reader(_rid):
            nonlocal calls
            calls += 1
            if calls == 2:
                self.context["run_id"] = "RUN-OTHER"
            return self.core, self.context
        with self.assertRaises(ValueError):
            self.call(read_context=reader)

    def test_does_not_mutate_canonical_sources(self):
        before = copy.deepcopy((self.core, self.context, self.review))
        self.call()
        self.assertEqual(before, (self.core, self.context, self.review))


if __name__ == "__main__":
    unittest.main()
