import unittest
from full_enterprise_campaign_execute import model_diagnostics


class ModelDiagnostics(unittest.TestCase):
    def test_validated_refusals_remain_distinct(self):
        for state, verdict in (("DISPUTED", "CHALLENGE_CANDIDATE"), ("UNKNOWN", "ABSTAIN")):
            assessment = {"state": state, "analyst": {"verdict": "SELECT_CANDIDATE"},
                          "critic": {"verdict": verdict, "raw": "private"}}
            self.assertEqual(model_diagnostics({"review": {"assessment": assessment}}),
                             {"assessment_state": state, "analyst_verdict": "SELECT_CANDIDATE",
                              "critic_verdict": verdict})

    def test_missing_and_foreign_values_are_omitted(self):
        for assessment in (None, {}, {"state": [], "analyst": {"verdict": "AGREE_CANDIDATE"},
                                     "critic": {"verdict": "private"}}):
            self.assertEqual(model_diagnostics({"review": {"assessment": assessment}}), {})

    def test_only_bounded_invocation_diagnostics(self):
        for status, code in (("REJECTED", "CITATION_SET_MISMATCH"),
                             ("UNAVAILABLE_OR_INVALID", "TRANSPORT_OR_ENVELOPE_INVALID")):
            calls = [{"role": "ANALYST", "status": "VALIDATED", "rejection_code": code},
                     {"role": "CRITIC", "status": status, "rejection_code": code, "raw": "private"}]
            case = {"review": {"assessment": {"invocations": calls}}}
            self.assertEqual(model_diagnostics(case), {"analyst_status": "VALIDATED",
                             "critic_status": status, "critic_rejection_code": code})
            calls[1]["rejection_code"] = "private"
            self.assertNotIn("critic_rejection_code", model_diagnostics(case))
            calls.reverse()
            self.assertEqual(model_diagnostics(case), {})
