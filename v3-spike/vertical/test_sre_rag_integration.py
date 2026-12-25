import unittest
from unittest.mock import Mock, patch
from enterprise_context import digest
from enterprise_hybrid import METHOD
from historical_rag_context import build
from sre_skill_candidate import candidate

class SreRagIntegrationTests(unittest.TestCase):
    def test_opt_in_and_collision(self):
        resource="NODE-CI-ENT-K8S-PAR"
        rid="RUN-"+"A"*16
        row=candidate(resource)
        history={"groups":[{"resource":resource,"signals":[{"evidence_refs":[{"run_id":rid,"evidence_id":"EV-1"}]}]}],"run_ids":[rid],"undated":[]}
        baseline={"analyst":{"candidates_truncated":False,"correlation_sha256":"a"*64,"graph_sha256":"b"*64}}
        query=" ".join(resource.lower().split("-")[3:])+" triage runbook"
        retrieval={"classification":"SYNTHETIC_HYBRID_RETRIEVAL_E9","method":METHOD,"logical_tick":3,"query_sha256":digest(query),"operational_decision":"DENY","production_authorized":False,"llm_inference_performed":False,"citations":[]}
        clock=Mock()
        clock.historical_documents.return_value={"state":"HISTORICAL_LOGICAL_VERSION","logical_tick":3,"catalog_sha256":"c"*64,"hybrid_retrieval":retrieval,"case_retrieval":retrieval}
        ref={"reference_id":row["id"],"version":1,"sha256":row["sha256"],"approval_effective_tick":3,"approved_excerpt":row["text"],"observed_evidence":False}
        with patch("historical_rag_context.assess",return_value=baseline), patch("sre_catalog_activation.approved_excerpts",return_value={"references":[ref]}) as approval:
            original=build(history,clock,approved_excerpts=True)
            self.assertEqual(original,build(history,clock,approved_excerpts=True,include_sre=False))
            approval.assert_not_called()
            enabled=build(history,clock,approved_excerpts=True,include_sre=True)
            self.assertEqual(enabled["reference_count"],1)
            self.assertFalse(enabled["runs"][0]["references"][0]["observed_evidence"])
            self.assertEqual(enabled["operational_decision"],"DENY")
            approval.assert_called_once_with(clock,resource,3)
            ref["reference_id"]="EV-1"
            with self.assertRaises(ValueError):
                build(history,clock,approved_excerpts=True,include_sre=True)
        with self.assertRaises(ValueError):
            build(history,clock,include_sre=True)
