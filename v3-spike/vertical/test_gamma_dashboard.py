import unittest
from gamma_dashboard import combine, snapshot


class Dashboard(unittest.TestCase):
    def test_bindings(self):
        base = snapshot("0"*40)
        cases = [r for r in base["rows"] if r["expected_checks"]]
        binding = {str(i): r["input_sha256"] for i, r in enumerate(cases)}
        report = dict(root_cause="UNKNOWN", operational_decision="DENY",
                      input_by_context=binding, results={k: dict(status="NOT_RUN") for k in reversed(binding)})
        values = combine(base, e25=report)["evaluations"]["E25"]
        self.assertEqual(values[binding["0"]]["context"], "0")
        binding["0"] = binding["1"]
        with self.assertRaises(ValueError):
            combine(base, e25=report)
        report["operational_decision"] = "ALLOW"
        with self.assertRaises(ValueError):
            combine(base, e25=report)
