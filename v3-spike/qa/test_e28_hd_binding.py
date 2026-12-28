"""PYTHONPATH=app python3 v3-spike/qa/test_e28_hd_binding.py"""
from copy import deepcopy
import unittest

from check_hd_binding import check, digest


def inputs():
    reports, proofs = [], []
    for index in range(3):
        run = f"RUN-{index:016X}"
        admission = dict(admission_id=str(index), admission_sha256=digest(index))
        action = dict(admission, binding={"run_id": run})
        common = dict(result="PASS", production_authorized=False,
                      operational_decision="DENY", action_receipt_sha256=digest(action))
        verify = dict(original_run_id=run, action_receipt_sha256=digest(action),
                      status="RECOVERED" if index < 2 else "NOT_RECOVERED",
                      measurements={"within_baseline_tolerance": index < 2})
        reports.append(dict(common, classification="V3_E17_AUTONOMOUS_CAMPAIGN",
                            workflow_id=run, action_receipt=action, verification=verify))
        proofs.append(dict(common, **admission, run_id=run))
    audit = dict(classification="V3_LAB_AUTONOMOUS_TRIPLET_READBACK", result="PASS",
                 operational_decision="DENY", production_authorized=False, episodes=proofs,
                 admission_count=3, distinct_runs=9, distinct_evidence=33)
    return reports, dict(episodes=deepcopy(proofs[:2])), audit, deepcopy(reports[0]), deepcopy(reports[2])


class Binding(unittest.TestCase):
    def test_valid(self):
        check(*inputs())

    def test_reject_substitutions(self):
        for name in ("positive", "negative", "pair", "receipt", "admission", "run",
                     "production", "tolerance", "verdict", "decision"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                reports, pair, audit, positive, negative = inputs()
                proof = audit["episodes"][2]
                if name == "positive":
                    positive = reports[1]
                elif name == "negative":
                    negative = reports[1]
                elif name == "pair":
                    pair["episodes"].reverse()
                elif name == "receipt":
                    reports[1]["action_receipt"]["changed"] = True
                elif name == "admission":
                    proof["admission_sha256"] = digest("foreign")
                elif name == "run":
                    proof["run_id"] = reports[0]["workflow_id"]
                elif name == "production":
                    audit["production_authorized"] = True
                elif name == "tolerance":
                    for report in (reports[2], negative):
                        report["verification"]["measurements"]["within_baseline_tolerance"] = True
                elif name == "verdict":
                    reports[1]["verification"]["status"] = "NOT_RECOVERED"
                elif name == "decision":
                    reports[1]["operational_decision"] = "ALLOW"
                check(reports, pair, audit, positive, negative)


if __name__ == "__main__":
    unittest.main()
