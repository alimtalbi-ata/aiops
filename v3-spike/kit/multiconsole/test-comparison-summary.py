"""Focused regression for the historical comparison presentation, no runtime required."""
import copy
import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location("projection", Path(__file__).with_name("measured-demo-projection.py"))
projection = importlib.util.module_from_spec(spec)
spec.loader.exec_module(projection)


def fixture():
    cases = []
    for i, verdict in enumerate(("RECOVERED", "NOT_RECOVERED")):
        cases.append({
            "incident_id": f"INC-TEST-{i}", "run_id": f"RUN-TEST-{i}",
            "incident_type": ("VCENTER_API_DOWN", "NAS_PROTOCOL_UNAVAILABLE")[i],
            "verdict": verdict,
            "measurements": {k: {"success": v, "total": 5} for k, v in
                             zip(("baseline", "incident", "after"), (5, 0, 5 if i == 0 else 0))},
            "action_status": "FIXTURE_ACTION_COMPLETED",
            "learn_state": "REFERENCES_ONLY" if i == 0 else "NO_LOCAL_REFERENCE",
            "operational_decision": "DENY", "model_receipts": [],
        })
    return {"classification": "V3_HISTORICAL_MEASURED_DEMO_PROJECTION",
            "source_sha": "synthetic", "archive_sha256": "synthetic",
            "historical_only": True, "live_runtime_bound": False,
            "production_authorized": False, "cases": cases}


class ComparisonTests(unittest.TestCase):
    def test_summary(self):
        p = fixture()
        before = copy.deepcopy(p)
        s = projection.comparison_summary(p)
        self.assertEqual(p, before)
        self.assertEqual((s["episode_count"], s["recovered_count"], s["not_recovered_count"]), (2, 1, 1))
        self.assertEqual([[r["phases"][k]["success_percent"] for k in ("baseline", "incident", "after")]
                          for r in s["rows"]], [[100, 0, 100], [100, 0, 0]])
        self.assertIs(s["production_authorized"], False)
        self.assertIs(s["live_runtime_bound"], False)

    def test_scope(self):
        for key, value in (("production_authorized", True), ("live_runtime_bound", True),
                           ("historical_only", False), ("classification", "OTHER")):
            with self.subTest(key=key):
                p = fixture()
                p[key] = value
                with self.assertRaises(ValueError):
                    projection.comparison_summary(p)

    def test_probe_counts(self):
        for key, value in (("total", 0), ("success", 6), ("success", -1),
                           ("success", True), ("total", 5.0)):
            with self.subTest(key=key, value=value):
                p = fixture()
                p["cases"][0]["measurements"]["baseline"][key] = value
                with self.assertRaises(ValueError):
                    projection.comparison_summary(p)


if __name__ == "__main__":
    unittest.main()
