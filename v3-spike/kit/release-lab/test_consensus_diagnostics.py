import ast
import unittest
from pathlib import Path

class ConsensusDiagnosticsTests(unittest.TestCase):
    def setUp(self):
        source = Path(__file__).with_name("full_enterprise_campaign_execute.py").read_text()
        tree = ast.parse(source)
        node = next(n for n in ast.walk(tree) if isinstance(n, ast.For)
                    and isinstance(n.target, ast.Tuple)
                    and [x.id for x in n.target.elts if isinstance(x, ast.Name)] == ["row", "case"])
        self.export = compile(ast.Module(body=[node], type_ignores=[]), "<diagnostics>", "exec")

    def export_case(self, diagnostics):
        summary = {"cases": [{}]}
        exec(self.export, {"summary": summary, "doc": {"cases": [{"admission_diagnostics": diagnostics}]}})
        return summary["cases"][0]["admission_diagnostics"]

    def test_disputed(self):
        self.assertEqual(self.export_case({"assessment_state": "DISPUTED", "critic_verdict": "CHALLENGE_CANDIDATE", "observation_supported": False}),
                         {"assessment_state": "DISPUTED", "critic_verdict": "CHALLENGE_CANDIDATE", "observation_supported": False})

    def test_abstain(self):
        self.assertEqual(self.export_case({"assessment_state": "UNKNOWN", "critic_verdict": "ABSTAIN"}),
                         {"assessment_state": "UNKNOWN", "critic_verdict": "ABSTAIN"})

    def test_agree(self):
        self.assertEqual(self.export_case({"assessment_state": "OBSERVATION_SUPPORTED", "critic_verdict": "AGREE_CANDIDATE"}),
                         {"assessment_state": "OBSERVATION_SUPPORTED", "critic_verdict": "AGREE_CANDIDATE"})

    def test_reject_unlisted(self):
        self.assertEqual(self.export_case({"assessment_state": "secret", "critic_verdict": ["secret"], "prompt": "secret", "invocation_count": True}), {})

if __name__ == "__main__":
    unittest.main()
