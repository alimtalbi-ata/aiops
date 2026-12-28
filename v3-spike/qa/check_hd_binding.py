"""Check E28 inputs after Policy readback and before the Chromium step.

PYTHONPATH=app python3 v3-spike/qa/check_hd_binding.py "$RUNNER_TEMP/e28"
This checks consistency only. Policy must first verify the restored journal.
"""
import json
from pathlib import Path
import sys
from policy.lab_autonomy import digest


def check(reports, pair, audit, positive, negative):
    if (audit["classification"] != "V3_LAB_AUTONOMOUS_TRIPLET_READBACK"
            or audit["result"] != "PASS" or audit["production_authorized"] is not False
            or audit["operational_decision"] != "DENY"
            or (audit["admission_count"], audit["distinct_runs"], audit["distinct_evidence"]) != (3, 9, 33)
            or len(audit["episodes"]) != 3 or audit["episodes"][:2] != pair["episodes"]
            or len(reports) != 3 or reports[0] != positive or reports[2] != negative):
        raise ValueError("HD reports differ from audited triplet")
    seen = set()
    admissions = set()
    for report, proof, status in zip(reports, audit["episodes"],
                                     ("RECOVERED", "RECOVERED", "NOT_RECOVERED"), strict=True):
        verify = report["verification"]
        run = report["workflow_id"]
        action = report["action_receipt"]
        if (report["classification"] != "V3_E17_AUTONOMOUS_CAMPAIGN"
                or report["result"] != "PASS" or report["production_authorized"] is not False
                or report["operational_decision"] != "DENY"
                or action["admission_id"] in admissions
                or action["binding"]["run_id"] != run
                or action["admission_sha256"] != proof["admission_sha256"]
                or run in seen or run != proof["run_id"] or run != verify["original_run_id"]
                or proof["result"] != "PASS" or proof["production_authorized"] is not False
                or proof["operational_decision"] != "DENY" or verify["status"] != status
                or action["admission_id"] != proof["admission_id"]
                or not (digest(action) == verify["action_receipt_sha256"]
                        == report["action_receipt_sha256"] == proof["action_receipt_sha256"])):
            raise ValueError("Run, verdict or receipt mismatch")
        seen.add(run)
        admissions.add(action["admission_id"])
    if negative["verification"]["measurements"]["within_baseline_tolerance"] is not False:
        raise ValueError("Expected a negative measurement")


if __name__ == "__main__":
    root = Path(sys.argv[1])
    check(*(json.loads((root / ("autonomous-" + name + ".json")).read_text())
            for name in ("triplet", "pair-readback", "triplet-readback", "campaign", "not-recovered")))
    print("E28 Policy to GAMMA input binding PASS")
