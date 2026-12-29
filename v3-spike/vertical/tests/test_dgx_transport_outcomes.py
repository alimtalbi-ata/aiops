"""E36: transport accounting cannot turn semantic refusal into fallback."""
import io
import json
import unittest
from unittest.mock import patch
from urllib.error import URLError

from dgx_circuit_breaker import DGXCircuitBreaker
from dgx_fallback_router import DGXFallbackRouter, lab_pair
from dual_model_advisory import DGX_MODEL
from rag_model_advisory import routed_invoke

CANDIDATE = dict(candidate_id="C001", evidence_ids=["E001", "E002"],
                 reference_context=[], temporal_order="DEPENDENT_OBSERVED_FIRST",
                 dependency_resource="lab-db", dependent_resource="lab-app")
PAYLOAD = dict(classification="SYNTHETIC_RAG_WIRE_ALIASES_E25",
               production_authorized=False, candidates=[CANDIDATE])


class TestTransportOutcomes(unittest.TestCase):
    def setUp(self):
        self.now = 0
        self.router = DGXFallbackRouter(*lab_pair("qwen35-9b-shared"),
                                        breaker=DGXCircuitBreaker(clock=lambda: self.now))
        self.calls = []
        self.primary = "valid"
        self.role = "CRITIC"

    def send(self, req, *, timeout):
        model = json.loads(req.data)["model"]
        self.calls.append((self.role, model, timeout))
        mode = self.primary if model == DGX_MODEL else "valid"
        if mode == "transport":
            raise URLError(ConnectionRefusedError(111, "fixture"))
        if mode == "unexpected":
            raise RuntimeError("fixture local programming error")
        verdict = "CHALLENGE_CANDIDATE" if self.role == "CRITIC" else "SELECT_CANDIDATE"
        answer = dict(verdict=verdict, candidate_id="C001", evidence_ids=["E001", "E002"],
                      reference_reviews={})
        if mode == "abstain":
            answer = dict(verdict="ABSTAIN", candidate_id=None, evidence_ids=[], reference_reviews={})
        if mode == "bad-citation":
            answer["evidence_ids"] = ["E999"]
        choice = dict(finish_reason="stop", message=dict(content=json.dumps(answer)))
        if mode == "refusal":
            choice["message"]["refusal"] = "fixture"
        if mode == "wrong-model":
            model = "unexpected-model"
        return io.BytesIO(json.dumps(dict(model=model, choices=[choice])).encode())

    def call(self, mode, role="CRITIC"):
        self.primary, self.role = mode, role
        with patch("urllib.request.OpenerDirector.open", side_effect=self.send):
            return routed_invoke(self.router, role, PAYLOAD, [CANDIDATE], 120)

    def test_three_semantic_rejections_do_not_open_transport_breaker(self):
        for mode in ("bad-citation", "wrong-model", "refusal"):
            output, receipt = self.call(mode)
            self.assertIsNone(output)
            self.assertEqual(receipt["status"], "REJECTED")
            self.assertEqual(receipt["model"], DGX_MODEL)
            self.assertNotIn("dgx_attempt", receipt)
        output, receipt = self.call("valid")
        self.assertEqual(receipt["model"], DGX_MODEL)
        self.assertEqual(output[0]["verdict"], "CHALLENGE_CANDIDATE")
        self.assertEqual(self.calls, [("CRITIC", DGX_MODEL, 60)] * 4)
        self.assertEqual(self.router.breaker.snapshot(), dict(state="CLOSED",consecutive_failures=0,in_flight=False))

    def test_semantic_refusal_interrupts_consecutive_transport_failures(self):
        for role in ("ANALYST", "CRITIC"):
            _, receipt = self.call("transport", role)
            self.assertEqual(receipt["model"], "qwen3.5:9b")
            self.assertEqual(receipt["role"], role)
            self.assertEqual(receipt["dgx_attempt"]["status"], "UNAVAILABLE_OR_INVALID")
        _, receipt = self.call("bad-citation")
        self.assertEqual(receipt["status"], "REJECTED")
        self.assertEqual(self.router.breaker.snapshot()["consecutive_failures"], 0)
        _, receipt = self.call("transport")
        self.assertEqual(receipt["dgx_attempt"]["model"], DGX_MODEL)
        self.assertEqual(self.router.breaker.snapshot()["consecutive_failures"], 1)

    def test_three_transport_failures_open_and_retry_at_sixty_seconds(self):
        for role in ("ANALYST", "CRITIC", "ANALYST"):
            _, receipt = self.call("transport", role)
            self.assertEqual(receipt["role"], role)
            self.assertEqual(receipt["model"], "qwen3.5:9b")
            self.assertEqual(receipt["dgx_attempt"]["role"], role)
        self.assertEqual(self.router.breaker.snapshot()["state"], "OPEN")
        self.now = 59.999
        _, receipt = self.call("valid")
        self.assertIsNone(receipt["dgx_attempt"])
        self.assertEqual(receipt["model"], "qwen3.5:9b")
        self.now = 60
        output, receipt = self.call("abstain")
        self.assertEqual(receipt["model"], DGX_MODEL)
        self.assertEqual(output[0]["verdict"], "ABSTAIN")
        self.assertEqual(self.router.breaker.snapshot()["state"], "CLOSED")
        self.assertIs(self.router.fallback_deadlines["ANALYST"], self.router.fallback_deadlines["CRITIC"])
        self.assertEqual([x[2] for x in self.calls if x[1] == DGX_MODEL], [60]*4)

    def test_busy_primary_is_not_an_attempt(self):
        self.assertTrue(self.router.deadline._slot.acquire(blocking=False))
        try:
            receipts = [self.call("valid", role)[1] for role in ("ANALYST","CRITIC","ANALYST")]
        finally:
            self.router.deadline._slot.release()
        self.assertEqual([r["dgx_attempt"] for r in receipts], [None]*3)
        self.assertEqual(self.router.breaker.snapshot()["consecutive_failures"], 0)
        self.assertEqual([x[1] for x in self.calls], ["qwen3.5:9b"]*3)

    def test_unexpected_error_is_not_transport_failure(self):
        for _ in range(3):
            with self.assertRaises(RuntimeError):
                self.call("unexpected")
        self.assertEqual(self.router.breaker.snapshot(),dict(state="CLOSED",consecutive_failures=0,in_flight=False))
        self.assertEqual([x[1] for x in self.calls], [DGX_MODEL]*3)


if __name__ == "__main__":
    unittest.main()
