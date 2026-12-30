import unittest
from unittest.mock import patch
import e36_isolated_models as lab


class PairGuard(unittest.TestCase):
    def test_incomplete_or_extra_roles_never_invoke(self):
        pair = lab.lab_pair("qwen35-9b-shared")
        with patch.object(lab, "invoke") as invoke:
            for bad in ((), pair[:1], pair + pair[:1]):
                self.assertIs(lab.check(bad), False)
            invoke.assert_not_called()

    def test_shared_model_requires_critic(self):
        pair = lab.lab_pair("qwen35-9b-shared")
        self.assertEqual([p["model"] for p in pair], ["qwen3.5:9b"]*2)
        def reply(provider, role, body, candidates, *args, **kwargs):
            selection = dict(candidate_id="C001", evidence_ids=["E001", "E002"],
                             reference_ids=[], verdict="SELECT_CANDIDATE" if role=="ANALYST" else "ABSTAIN")
            return [selection], dict(status="VALIDATED", latency_ms=1)
        with patch.object(lab, "invoke", side_effect=reply) as invoke:
            self.assertIs(lab.check(pair), False)
            self.assertEqual([call.args[1] for call in invoke.call_args_list], ["ANALYST", "CRITIC"])


class FallbackTrial(unittest.TestCase):
    def run_trial(self, verdict="CHALLENGE_CANDIDATE", pins=(True, True), model="qwen3.5:9b"):
        def reply(provider, role, body, candidates, seconds, *, strict_transport):
            self.assertEqual(provider, lab.lab_pair("qwen35-9b-shared")[0])
            self.assertTrue(strict_transport)
            self.assertEqual(seconds, 120)
            if role == "CRITIC":
                self.assertEqual(body["analyst_selection"]["candidate_id"], "C001")
            item = dict(candidate_id="C001", evidence_ids=["E001", "E002"],
                        reference_ids=[], verdict="SELECT_CANDIDATE" if role == "ANALYST" else verdict)
            return [item], dict(role=role, model=model, status="VALIDATED", latency_ms=1)
        with patch.object(lab, "inventory_qwen", side_effect=pins), \
                patch("rag_model_advisory.invoke", side_effect=reply) as invoke:
            code = lab.fallback_trial()
            return code, [call.args[1] for call in invoke.call_args_list]

    def test_timeout_each_role_preserves_challenge(self):
        self.assertEqual(self.run_trial(), (0, ["ANALYST", "CRITIC"]))

    def test_critic_abstention_fails(self):
        self.assertEqual(self.run_trial("ABSTAIN"), (1, ["ANALYST", "CRITIC"]))

    def test_pin_before_and_after(self):
        self.assertEqual(self.run_trial(pins=(False,)), (1, []))
        self.assertEqual(self.run_trial(pins=(True, False)), (1, ["ANALYST", "CRITIC"]))

    def test_wrong_receipt_fails(self):
        self.assertEqual(self.run_trial(model="different")[0], 1)
