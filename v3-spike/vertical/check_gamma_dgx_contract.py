"""Offline cross-branch checks. Run each source tree in a separate interpreter."""
from pathlib import Path
import sys
import unittest

SHARED = dict(model="qwen3.5:9b", endpoint="http://llm-critic:11434/v1/chat/completions")


class Enterprise(unittest.TestCase):
    def test_shared_provider_excluded_from_numerical_review(self):
        from test_enterprise_comparison import campaign
        from unittest.mock import patch
        with patch("dual_model_advisory.call", side_effect=AssertionError("unexpected inference")):
            with self.assertRaises(ValueError):
                next(campaign(dict(analyst=SHARED, critic=SHARED)))


class Routed(unittest.TestCase):
    def setUp(self):
        from dgx_fallback_router import DGXFallbackRouter, lab_pair, DGX_MODEL
        from dgx_circuit_breaker import DGXCircuitBreaker
        self.now = 0
        self.primary = DGX_MODEL
        self.assertIn("Nemotron", self.primary)
        pair = lab_pair("qwen35-9b-shared")
        self.assertEqual(pair, (SHARED, SHARED))
        self.router = DGXFallbackRouter(*pair, breaker=DGXCircuitBreaker(clock=lambda: self.now))
        self.calls = []

    def invoke(self, role, primary_status="UNAVAILABLE_OR_INVALID", local_status="VALIDATED"):
        def transport(provider, seconds):
            model = provider["model"]
            self.calls.append((role, model, seconds))
            status = primary_status if model == self.primary else local_status
            output = {"verdict": "ABSTAIN"} if status == "VALIDATED" else None
            return output, dict(role=role, model=model, status=status)
        return self.router.invoke(role, transport)

    def test_profile_isolation(self):
        from dgx_fallback_router import DGXFallbackRouter, lab_pair
        from dual_model_advisory import config
        self.assertNotEqual(*lab_pair())
        self.assertIs(self.router.fallback_deadlines["ANALYST"], self.router.fallback_deadlines["CRITIC"])
        with self.assertRaises(ValueError):
            config(SHARED)
        for pair in [(SHARED, lab_pair()[1]), (lab_pair()[0], SHARED)]:
            with self.assertRaises(ValueError):
                DGXFallbackRouter(*pair)

    def test_failover_then_recovery(self):
        for role in ("ANALYST", "CRITIC", "ANALYST"):
            _, final, attempts = self.invoke(role)
            self.assertEqual(self.calls[-2:], [(role, self.primary, 60), (role, SHARED["model"], 120)])
            self.assertEqual([a["role"] for a in attempts], [role, role])
            self.assertEqual(final, attempts[-1])
        self.now = 59
        self.assertEqual(self.router.breaker.snapshot()["state"], "OPEN")
        _, _, attempts = self.invoke("CRITIC")
        self.assertEqual([a["model"] for a in attempts], [SHARED["model"]])
        self.now = 60
        self.assertEqual(self.router.breaker.snapshot()["state"], "HALF_OPEN")
        output, _, attempts = self.invoke("ANALYST", "VALIDATED")
        self.assertEqual(output["verdict"], "ABSTAIN")
        self.assertEqual([a["model"] for a in attempts], [self.primary])
        self.assertEqual(self.router.breaker.snapshot()["state"], "CLOSED")

    def test_rejection_not_retried_locally(self):
        output, final, attempts = self.invoke("CRITIC", "REJECTED")
        self.assertIsNone(output)
        self.assertEqual(final["status"], "REJECTED")
        self.assertEqual(len(attempts), 1)

    def test_double_failure_is_not_abstention(self):
        output, final, attempts = self.invoke("ANALYST", local_status="UNAVAILABLE_OR_INVALID")
        self.assertIsNone(output)
        self.assertEqual(final["status"], "UNAVAILABLE_OR_INVALID")
        self.assertEqual(len(attempts), 2)


if __name__ == "__main__":
    sys.path.insert(0, str(Path(sys.argv.pop(1)).resolve()))
    unittest.main()
