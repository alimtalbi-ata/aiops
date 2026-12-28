"""Integration regression, not an independently annotated RCA benchmark."""
import unittest
from enterprise_context import P, ROOT, digest
from enterprise_parametric import PUBLIC_OBSERVATION_FIELDS
from independent_rca_score import score
from test_enterprise_service_differential import CASES, sample, evaluate
from test_enterprise_datacenter_scenarios import graph


def review_public(rows, twin):
    if any(set(row) != set(PUBLIC_OBSERVATION_FIELDS) for row in rows):
        raise ValueError("private or incomplete observation")
    registry = {"model-observation-" + digest(row)[:32]: digest(row) for row in rows}
    from enterprise_observation_correlation import correlate_observations
    projection = correlate_observations(rows, twin, through_tick=2)
    for signal in projection['signals']:
        event_id = signal['event_id']
        if event_id not in registry:
            raise ValueError('unknown normalized observation')
        registry[event_id] = signal['sha256']
    reports = evaluate(rows, twin)
    output = []
    for report in reports:
        if (report["root_cause"] != "UNKNOWN" or report["causality_established"]
                or report["operational_decision"] != "DENY"
                or report["action_authorized"] is not False
                or report["production_authorized"] is not False):
            raise ValueError("unexpected causal claim or authority")
        refs = [{"id": "model-observation-" + h[:32], "sha256": h}
                for h in report["sample_sha256"]]
        for check in report["checks"]:
            refs.extend({"id": r["event_id"], "sha256": r["sha256"]}
                        for r in check["signal_refs"])
        if any(registry.get(r["id"]) != r["sha256"] for r in refs):
            raise ValueError("unbound evidence")
        output.append(dict(status="UNKNOWN", resource=None, mechanism=None,
                           evidence=refs, operational_decision=report["operational_decision"],
                           action_authorized=report["action_authorized"],
                           production_authorized=report["production_authorized"]))
    return output, registry


class IndependentAdapterTests(unittest.TestCase):
    def test_six_contexts_do_not_establish_causality(self):
        for family, node, metric, unit, high, normal in CASES:
            with self.subTest(family=family):
                rows = [sample(ROOT, "request_timeout_rate", "percent", 41),
                        sample(P+node, metric, unit, high)]
                results, registry = review_public(rows, graph())
                actual, = results
                self.assertTrue(score(dict(status="INDETERMINATE"), actual, registry)["passed"])

    def test_private_label_rejected(self):
        row = sample(ROOT, "request_timeout_rate", "percent", 41)
        row["expected_cause"] = "DNS"
        with self.assertRaises(ValueError):
            review_public([row], graph())

    def test_no_symptom_no_diagnosis(self):
        results, _ = review_public([], graph())
        self.assertEqual(results, [])


if __name__ == "__main__":
    unittest.main()
