"""E35 LAB regression: real RAG preparation, simulated provider transport."""
import io
import json
import os
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

from ai_runtime import AdvisoryRuntime
from ai_invocation_ledger import InvocationLedger
from dual_model_advisory import DGX_ENDPOINT, DGX_MODEL
import test_rag_model_advisory as rag_fixture
import test_historical_analyst_critic as historical_fixture


class SharedQwenRagTests(unittest.TestCase):
    def setUp(self):
        self.root = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.dict(os.environ, {
            "AIOPS_V3_GAMMA_CONTAINER_LAB": "1",
            "AIOPS_V3_GAMMA_DGX_LAB": "1",
            "AIOPS_V3_GAMMA_DGX_FALLBACK_LAB": "1",
            "AIOPS_V3_GAMMA_DGX_LOCAL_PROFILE": "qwen35-9b-shared",
        }))
        clock = InvocationLedger(self.root).clock
        self.enterContext(patch("enterprise_clock.EnterpriseClock.historical_documents",
                                side_effect=rag_fixture.RagModelTest().docs))
        self.runtime = AdvisoryRuntime(clock, {
            "analyst": {"endpoint": "http://127.0.0.1:19091/v1/chat/completions",
                        "model": "enterprise-analyst"},
            "critic": {"endpoint": "http://127.0.0.1:19092/v1/chat/completions",
                       "model": "enterprise-critic"},
        })
        self.history = historical_fixture.HistoricalAnalystCriticTest().history()
        self.calls = []
        self.enterContext(patch("rag_model_advisory.build_opener")).return_value.open.side_effect = self.respond

    def respond(self, request, timeout):
        body = json.loads(request.data)
        context = json.loads(body["messages"][1]["content"])
        model = body["model"]
        role = "CRITIC" if "analyst_selection" in context else "ANALYST"
        self.calls.append((request.full_url, model, role, context))
        verdict = next(self.answers)
        if verdict == "offline":
            raise HTTPError(request.full_url, 503, "fixture unavailable", {}, None)
        candidate = context["candidates"][0]
        self.assertTrue(candidate["reference_context"])
        self.assertTrue(all(not r["observed_evidence"] for r in candidate["reference_context"]))
        refs = {r["citation_id"]: "APPLICABLE_CHECK" if role == "ANALYST" else "UNCERTAIN"
                for r in candidate["reference_context"]}
        output = {"candidate_id": candidate["candidate_id"], "evidence_ids": candidate["evidence_ids"],
                  "reference_reviews": refs, "verdict": verdict}
        if verdict == "ABSTAIN":
            output.update(candidate_id=None, evidence_ids=[], reference_reviews={})
        return io.BytesIO(json.dumps({"model": model, "choices": [{"finish_reason": "stop",
            "message": {"content": json.dumps(output)}}]}).encode())

    def review(self, *answers):
        self.answers = iter(answers)
        result = self.runtime.execute(lambda: self.history)
        self.assertEqual(result["operational_decision"], "DENY")
        self.assertFalse(result["production_authorized"])
        self.assertFalse(result["assessment"]["model_independence_attested"])
        reopened = InvocationLedger(self.root)
        receipt = reopened.read(result["review_id"])
        self.assertEqual(receipt["receipt_sha256"], result["receipt_sha256"])
        self.assertEqual(receipt["record"]["invocations"], result["assessment"]["invocations"])
        decision = reopened.read_decision(result["review_id"])["decision"]
        self.assertEqual(decision["state"], result["assessment"]["state"])
        self.assertFalse(decision["action_authorized"])
        return result["assessment"]

    def test_shared_fallback_preserves_rag_critic_veto(self):
        out = self.review("offline", "SELECT_CANDIDATE", "offline", "CHALLENGE_CANDIDATE")
        self.assertEqual(out["state"], "DISPUTED")
        self.assertEqual([(m, r) for _, m, r, _ in self.calls],
                         [(DGX_MODEL, "ANALYST"), ("qwen3.5:9b", "ANALYST"),
                          (DGX_MODEL, "CRITIC"), ("qwen3.5:9b", "CRITIC")])
        self.assertEqual(self.calls[1][0], self.calls[3][0])
        self.assertEqual(self.calls[0][3], self.calls[1][3])
        self.assertEqual(self.calls[2][3], self.calls[3][3])
        analyst = out["reference_reviews"]["ANALYST"]
        critic = out["reference_reviews"]["CRITIC"]
        self.assertTrue(analyst)
        self.assertEqual(set(analyst), set(critic))
        self.assertEqual(set(analyst.values()), {"APPLICABLE_CHECK"})
        self.assertEqual(set(critic.values()), {"UNCERTAIN"})
        self.assertEqual(set(out["analyst"]["evidence_ids"]), {"E1", "E2"})
        self.assertTrue(set(analyst).isdisjoint(out["analyst"]["evidence_ids"]))
        self.assertNotIn("verdict", self.calls[3][3]["analyst_selection"])

    def test_valid_primary_abstention_does_not_invoke_backup(self):
        out = self.review("ABSTAIN")
        self.assertEqual(out["state"], "UNKNOWN")
        self.assertEqual([(u, m, r) for u, m, r, _ in self.calls],
                         [(DGX_ENDPOINT, DGX_MODEL, "ANALYST")])
        self.assertIsNone(out["critic"])
        self.assertEqual(out["invocations"][0]["status"], "VALIDATED")

    def test_valid_primary_critic_veto_does_not_invoke_backup(self):
        out = self.review("offline", "SELECT_CANDIDATE", "CHALLENGE_CANDIDATE")
        self.assertEqual(out["state"], "DISPUTED")
        self.assertEqual([(m, r) for _, m, r, _ in self.calls],
                         [(DGX_MODEL, "ANALYST"), ("qwen3.5:9b", "ANALYST"),
                          (DGX_MODEL, "CRITIC")])
        self.assertEqual(out["critic"]["verdict"], "CHALLENGE_CANDIDATE")
