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
