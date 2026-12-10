"""Exercise context checks with product Core projection and controlled readers."""
import asyncio
from copy import deepcopy
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock, patch

from core.v3_n8n_admission import project_admission
from e33_verify_core_evidence_readback import check_context, read_verify_context
from lab_enterprise_component_proxies import digest

RUN = "RUN-" + "A" * 16
FAMILY = "VCENTER_API_DOWN"
TARGET = "1" * 32
EXTERNAL = "N8N-LAB-VCENTER_API_DOWN-CONTEXT1"
INCIDENT = "INC-" + EXTERNAL


class CoreEvidenceReadback(unittest.TestCase):
    def setUp(self):
        self.core = project_admission(RUN, (RUN, INCIDENT, "DEMO", "N8N-SYNTHETIC-INTAKE",
            "CREATED", 1, True, "n8n-lab", "P3", EXTERNAL,
            {"tenant":"synthetic-demo","family":FAMILY,"event_id":"CONTEXT1"},0,0,0))
        observation_sha = "2" * 64
        r = {"run_id":RUN, "incident_id":INCIDENT, "family":FAMILY, "state":"OBSERVATION_SUPPORTED",
             "core_admission_sha256":digest(self.core),"observation":{"observation_sha256":observation_sha}}
        self.review = {"classification":"V3_N8N_HISTORICAL_REVIEW_LEDGER_ONLY",
                       "run_id":RUN,"incident_id":INCIDENT,"record_sha256":digest(r),"review":r}
        refs = [{"evidence_id":f"EVD-{i:016X}","payload_hash":str(i)*64} for i in range(1,5)]
        c = {"classification":"V3_N8N_GUARDED_EVIDENCE_BINDING_ONLY","run_id":RUN,"incident_id":INCIDENT,
             "family":FAMILY,"core_admission_sha256":digest(self.core),"observation_sha256":observation_sha,
             "review_state":"OBSERVATION_SUPPORTED","target_id":TARGET,"persisted_evidence_count":4,
             "metadata":refs[0],"bindings":dict(zip(("O001","O002","O003"),refs[1:]))}
        record = {"classification":"V3_N8N_DURABLE_EVIDENCE_JOURNAL_ONLY","run_id":RUN,
                  "incident_id":INCIDENT, "review_record_sha256":self.review["record_sha256"],
                  "binding":{**c,"binding_sha256":digest(c)}}
        self.evidence = {"record":record,"record_sha256":digest(record)}
        self.action = {"args":{"admission_id":"LAB-"+"a"*32},"policy_readback_sha256":"a"*64,
                       "effect_invoked_at":"2026-12-10T18:00:00+00:00",
                       "binding":{"run_id":RUN,"workflow_id":RUN,"incident_id":INCIDENT,
                                  "lab_action":{"target_id":TARGET},"incident_type":FAMILY,
                                  "review_receipt_sha256":self.review["record_sha256"],
                                  "evidence_record_sha256":self.evidence["record_sha256"],
                                  "context_sha256":digest(c),"observation_sha256":observation_sha}}
        self.proof = {"classification":"V3_E33_DISPOSABLE_VERIFY_INPUT_ONLY","run_id":RUN,"incident_id":INCIDENT,
                      "target_id":TARGET,"admission_id":self.action["args"]["admission_id"],
                      "action_sha256":digest(self.action),"policy_consumption_sha256":"a"*64,
                      "effect_invoked_at":self.action["effect_invoked_at"],"measured_verdict":"NOT_RECOVERED",
                      "core_written":False,"canonical_verify":False,"production_authorized":False}
        self.expected_refs = refs

    def reader(self, doc):
        def read(run):
            self.assertEqual(run,RUN)
            return deepcopy(doc)
        return read

    def check(self, **readers):
        return check_context(self.action,self.proof, **{
            "read_core":self.reader(self.core),"read_review":self.reader(self.review),
            "read_evidence":self.reader(self.evidence),**readers})

    def test_scoped_context_keeps_original_proofs_and_no_verdict_promotion(self):
        joined = self.check()
        self.assertEqual(joined["original_evidence"],self.expected_refs)
        self.assertEqual(joined["measured_verdict"],"NOT_RECOVERED")
        self.assertEqual((joined["core_status"],joined["core_version"]),("CREATED",1))
        self.assertFalse(joined["canonical_verify"])
        self.assertFalse(joined["post_action_evidence_published"])
        self.assertFalse(joined["core_written"])

    def test_foreign_incident_and_advanced_core_are_rejected(self):
        for delta in ({"incident_id":INCIDENT+"X"},{"version":2},{"core_status":"RESOLVED"}):
            with self.subTest(delta=delta),self.assertRaisesRegex(ValueError,"Core admission"):
                self.check(read_core=self.reader(self.core | delta))

    def test_mixed_review_evidence_and_unqualified_receipt_are_rejected(self):
        review = deepcopy(self.review)
        review["review"]["core_admission_sha256"] = "b" * 64
        with self.assertRaisesRegex(ValueError,"durable review"):
            self.check(read_review=self.reader(review))
        evidence = deepcopy(self.evidence)
        evidence["record"]["binding"]["metadata"]["payload_hash"] = "b" * 64
        evidence["record_sha256"] = digest(evidence["record"])
        with self.assertRaisesRegex(ValueError,"guarded Evidence"):
            self.check(read_evidence=self.reader(evidence))
        self.proof["canonical_verify"] = True
        with self.assertRaisesRegex(ValueError,"unqualified measurement"):
            self.check()

    def test_core_change_during_evidence_readback_is_rejected(self):
        replies = iter([self.core,{**self.core,"version":2}])
        with self.assertRaisesRegex(ValueError,"changed during"):
            self.check(read_core=lambda run: next(replies))

    def test_composition_passes_exact_scope_to_all_private_readers(self):
        claimed = {"effect":self.action}
        temporal = AsyncMock(return_value=deepcopy(claimed))
        journals = Mock(return_value=deepcopy(self.proof))
        core = Mock(side_effect=lambda port, token, rid: self.reader(self.core)(rid))
        review = Mock(side_effect=lambda clock, rid: self.reader(self.review)(rid))
        evidence = Mock(side_effect=lambda clock, rid, guard, port, token, ev: self.reader(self.evidence)(rid))
        modules = {
            "e33_verify_temporal_history":SimpleNamespace(read_exact_history=temporal),
            "e33_verify_policy_readback":SimpleNamespace(bind_from_journals=journals),
            "n8n_measured_handoff":SimpleNamespace(read_admission=core),
            "ai_invocation_ledger":SimpleNamespace(InvocationLedger=SimpleNamespace(
                n8n_review_snapshot=review,n8n_evidence_snapshot=evidence)),
        }
        client, clock, guard = object(), object(), object()
        temporal_id = "7b7e2dfc-8e6a-445e-bc84-44db52813a82"
        args = self.action["args"]
        with patch.dict(sys.modules, modules):
            doc = asyncio.run(read_verify_context(client, namespace="e33-private", run_id=RUN, target_id=TARGET,
                temporal_run_id=temporal_id,args=args,journal="action",policy_journal="policy",
                clock=clock,guard=guard,core_port=18110,token="fixture",evidence_port=18112))
        temporal.assert_awaited_once_with(client, namespace="e33-private", run_id=RUN,
                                          temporal_run_id=temporal_id,args=args)
        journals.assert_called_once_with(claimed,journal="action",policy_journal="policy",run_id=RUN,
                                         target_id=TARGET,admission_id=args["admission_id"],temporal_run_id=temporal_id)
        evidence.assert_called_once_with(clock,RUN,guard,18110,"fixture",18112)
        self.assertEqual((core.call_count,review.call_count),(2,2))
        self.assertEqual(doc["original_evidence"],self.expected_refs)
