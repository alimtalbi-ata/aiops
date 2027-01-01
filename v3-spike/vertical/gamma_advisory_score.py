"""LAB alignment with an expected investigation target, never causal accuracy."""
import argparse
from collections import Counter
import json

from test_enterprise_comparison import campaign


def assess(row):
    """Use only the in-process campaign output after provider validation."""
    targets = row["expected_checks"]
    if not targets:
        return "NO_TARGET"
    target, = targets
    if tuple(target[:2]) not in row["alerts"]:
        return "TARGET_UNAVAILABLE"
    review = row["advisory"]
    if review is None:
        return "NOT_RUN"
    if review["projection_sha256"] != row["projection_sha256"]:
        return "PROJECTION_MISMATCH"
    reason = review["reason"]
    if reason != "THRESHOLD_COMPATIBILITY_ONLY":
        return reason
    checks = [c for c in row["checks"] if (c["resource"], c["metric"], c["family"]) == tuple(target)]
    if len(checks) != 1 or not checks[0]["signal_refs"]:
        return "MISSING_REFERENCE"
    expected = sorted((s["event_id"], s["sha256"]) for s in checks[0]["signal_refs"])
    for role, verdict in (("analyst", "SELECT_CANDIDATE"), ("critic", "AGREE_CANDIDATE")):
        choice = review[role]
        if not choice or choice["verdict"] != verdict:
            return "MODEL_REVIEW_INCOMPLETE"
        if (choice["resource"], choice["metric"]) != tuple(target[:2]):
            return "OTHER_ALERT"
        if sorted((s["event_id"], s["sha256"]) for s in choice["observation_refs"]) != expected:
            return "REFERENCE_MISMATCH"
    return "ALIGNED"


def report(rows):
    results = [dict(scenario=r["scenario"], variant=r["variant"], outcome=assess(r),
                    projection_sha256=r["projection_sha256"], target=r["expected_checks"],
                    review=r["advisory"]) for r in rows if r["expected_checks"]]
    counts = Counter(r["outcome"] for r in results)
    agreements = counts["ALIGNED"] + counts["OTHER_ALERT"]
    return dict(targets=len(results), outcomes=counts, comparable_agreements=agreements,
                alignment_among_comparable=counts["ALIGNED"]/agreements if agreements else None,
                root_cause="UNKNOWN", operational_decision="DENY", results=results)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--providers", type=argparse.FileType("r"))
    config = parser.parse_args().providers
    print(json.dumps(report(campaign(json.load(config) if config else None)), sort_keys=True))
