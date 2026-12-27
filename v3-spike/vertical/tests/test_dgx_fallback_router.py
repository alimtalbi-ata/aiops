import unittest
from unittest.mock import patch
from dgx_fallback_router import DGXFallbackRouter
from dual_model_advisory import DGX_MODEL

A = {"endpoint": "http://127.0.0.1:19000/v1/chat/completions", "model": "qwen2.5:0.5b-instruct"}
C = {"endpoint": "http://127.0.0.1:19001/v1/chat/completions", "model": "qwen2.5:7b-instruct"}


class TestFallbackRouter(unittest.TestCase):
    def setUp(self):
        self.router = DGXFallbackRouter(A, C)
        self.calls = []

    def transport(self, provider, timeout):
        self.calls.append((provider["model"], timeout))
        status = "UNAVAILABLE_OR_INVALID" if provider["model"] == DGX_MODEL else "RECEIVED"
        return None, {"status": status, "model": provider["model"]}

    def test_role_routing_and_open_circuit(self):
        for role, expected in (("ANALYST", A), ("CRITIC", C), ("ANALYST", A)):
            _, receipt, attempts = self.router.invoke(role, self.transport)
            self.assertEqual(receipt["model"], expected["model"])
            self.assertEqual(len(attempts), 2)
            self.assertEqual(self.calls[-2], (DGX_MODEL, 60))
        _, receipt, attempts = self.router.invoke("CRITIC", self.transport)
        self.assertEqual(receipt["model"], C["model"])
        self.assertEqual(len(attempts), 1)
        self.assertEqual(self.router.breaker.snapshot()["state"], "OPEN")

    def test_valid_verdicts_do_not_trigger_fallback(self):
        for verdict in ("ABSTAIN", "CHALLENGE_CANDIDATE"):
            def transport(provider, timeout):
                self.assertEqual(provider["model"], DGX_MODEL)
                return {"verdict": verdict}, {"status": "VALIDATED"}
            output, _, attempts = self.router.invoke("CRITIC", transport)
            self.assertEqual(output["verdict"], verdict)
            self.assertEqual(len(attempts), 1)

    def test_unexpected_error_propagates(self):
        def transport(provider, timeout):
            raise RuntimeError("unexpected")
        with self.assertRaises(RuntimeError):
            self.router.invoke("ANALYST", transport)
        self.assertFalse(self.router.breaker.snapshot()["in_flight"])

    def test_deadline_failure_routes_to_fallback(self):
        with patch.object(self.router.deadline, "run", side_effect=TimeoutError):
            for _ in range(3):
                _, receipt, attempts = self.router.invoke("ANALYST", self.transport)
                self.assertEqual(receipt["model"], A["model"])
                self.assertEqual(attempts[0]["reason"], "CALLER_DEADLINE_OR_BUSY")
                self.assertEqual(len(attempts), 2)
            _, receipt, attempts = self.router.invoke("CRITIC", self.transport)
            self.assertEqual(receipt["model"], C["model"])
            self.assertEqual(len(attempts), 1)
            self.assertEqual(self.router.breaker.snapshot()["state"], "OPEN")

    def test_fallback_deadline_is_role_specific(self):
        with patch.object(self.router.fallback_deadlines["ANALYST"], "run", side_effect=TimeoutError):
            output, receipt, attempts = self.router.invoke("ANALYST", self.transport)
            self.assertIsNone(output)
            self.assertEqual(receipt["model"], A["model"])
            self.assertEqual(receipt["status"], "UNAVAILABLE_OR_INVALID")
            self.assertEqual(receipt["reason"], "CALLER_DEADLINE_OR_BUSY")
            self.assertEqual(len(attempts), 2)
            _, receipt, attempts = self.router.invoke("CRITIC", self.transport)
            self.assertEqual(receipt["model"], C["model"])
            self.assertEqual(receipt["status"], "RECEIVED")
            self.assertEqual(len(attempts), 2)

    def test_exact_container_pair(self):
        from ai_runtime import provider_pair
        a = dict(A, endpoint="http://llm-analyst:11434/v1/chat/completions")
        c = dict(C, endpoint="http://llm-critic:11434/v1/chat/completions")
        self.assertEqual(provider_pair({"analyst": a, "critic": c}), (a, c))
        with self.assertRaises(ValueError):
            provider_pair({"analyst": c, "critic": a})
        with self.assertRaises(ValueError):
            provider_pair({"analyst": a, "critic": c}, (11434,))
        DGXFallbackRouter(a, c)

    def test_shared_qwen_lab_pair_only_and_single_slot(self):
        from dgx_fallback_router import lab_pair
        from ai_runtime import provider_pair
        a, c = lab_pair("qwen35-9b-shared")
        self.assertEqual(a, c)
        self.assertEqual(a["model"], "qwen3.5:9b")
        self.assertEqual(a["endpoint"], "http://llm-critic:11434/v1/chat/completions")
        router = DGXFallbackRouter(a, c)
        self.assertIs(router.fallback_deadlines["ANALYST"], router.fallback_deadlines["CRITIC"])
        with self.assertRaises(ValueError):
            provider_pair({"analyst": a, "critic": c})
        with self.assertRaises(ValueError):
            DGXFallbackRouter(C, C)
        with self.assertRaises(ValueError):
            lab_pair("arbitrary")
        for role in ("ANALYST", "CRITIC"):
            _, receipt, _ = router.invoke(role, self.transport)
            self.assertEqual(receipt["model"], "qwen3.5:9b")
        with self.assertRaises(ValueError):
            DGXFallbackRouter(A, c)

    def test_duplicate_provider_rejected(self):
        with self.assertRaises(ValueError):
            DGXFallbackRouter(A, A)


if __name__ == "__main__":
    unittest.main()
