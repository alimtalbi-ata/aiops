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


class GlobalTests(unittest.TestCase):
    def test_decision_survives_critic_failure(self):
        from gamma_rollup import summary
        rows, fixtures = {}, {}
        for group, n in (("CONTROL",60),("MISSING",30),("BOTH",30),("CONFLICT",30)):
            for i in range(n):
                key = group + str(i)
                fixtures[key] = dict(condition=group)
                rows[key] = dict(status="ABSTAIN_ANALYST")
        rows["CONTROL0"] = dict(status="INCOMPLETE", ANALYST=dict(guide_match=True))
        rows["MISSING0"] = dict(status="INCOMPLETE")
        source = dict(campaign="ABSTENTION_LAB", root_cause="UNKNOWN", operational_decision="DENY",
                      fixtures=fixtures, results=rows, statuses={"INCOMPLETE":2,"ABSTAIN_ANALYST":148})
        groups = summary("uncertainty", source, "abc")
        self.assertEqual(groups["CONTROL"]["correct"], 1)
        self.assertEqual(groups["CONTROL"]["assessed"], 60)
        self.assertEqual(groups["MISSING"]["assessed"], 29)
        self.assertEqual(groups["MISSING"]["correct"], 29)
        source["revision"] = "other"
        with self.assertRaises(ValueError):
            summary("uncertainty", source, "abc")
