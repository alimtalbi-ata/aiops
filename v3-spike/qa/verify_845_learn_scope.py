"""Cross-check pinned LAB episodes. No service access, new inference or action."""
import json
from pathlib import Path
import sys
from zipfile import ZipFile

from verify_payment_845 import ARCHIVE, KEYS, SOURCE, digest, read, require, verify
from learned_decision_projection import validate_learned_projection

CAPACITY_SOURCE = "2c1eccced86a98290c2aeac2715367a85838b5ee"
PINS = {
    "17358182218": "c7f0e153bd45300eae68971742fc4bd4d714991e271cf5000e3d1a94e2e70e97",
    "17346567410": "196816028cd98d06ac653999aaea4d7332908cf85209366bbae2c6bf270f5306",
    "17371613760": "cb655ad418500b85c58e18ae6aeab886349f08968735f4a38137993038fad0f2",
    "17377569396": "d3cce78ea0e8280c5e57b938ea894c7af3744beb4cd636b9c0f6ad9acd0d5314"
}


def bundle(root, artifact, *suffixes):
    path = root / f"{artifact}.zip"
    from hashlib import sha256
    require(sha256(path.read_bytes()).hexdigest() == PINS[str(artifact)], "wrong archive")
    with ZipFile(path) as z:
        result = []
        for suffix in suffixes:
            name, = [name for name in z.namelist() if name.endswith("/" + suffix + ".json")]
            result.append(json.loads(z.read(name)))
        return result


def inputs(root):
    return (verify(read(root / "17358182218.zip", ARCHIVE, KEYS)),
            *bundle(root, 17346567410, "campaign-failure/summary"),
            *bundle(root, 17371613760, "named-current-multiconsole-result", "named-console-capture"),
            *bundle(root, 17377569396, "capacity-real-ai", "capacity-real-ai-readback"))


def verify_dispute(report):
    require(report["source_sha"] == SOURCE and report["production_authorized"] is False
            and report["completed"] == report["worker_receipts"] == report["temporal_histories"] == 1
            and report["runs"] == len(report["cases"]) == 2, "campaign scope")
    vc, = [c for c in report["cases"] if c["incident_type"] == "VCENTER_API_DOWN"]
    nas, = [c for c in report["cases"] if c["incident_type"] == "NAS_PROTOCOL_UNAVAILABLE"]
    diag = vc["admission_diagnostics"]
    require(nas["result"] == "PASS" and nas["phase"] == "HISTORICAL"
            and vc["result"] == "REFUSED_OR_FAILED" and vc["phase"] == "ADMISSION_MODEL_AGREEMENT"
            and diag["analyst_status"] == diag["critic_status"] == "VALIDATED"
            and diag["expected_model_order"] is True and diag["validated_count"] == 2
            and diag["assessment_state"] == "DISPUTED" and diag["observation_supported"] is False
            and diag["analyst_verdict"] == "SELECT_CANDIDATE"
            and diag["critic_verdict"] == "CHALLENGE_CANDIDATE", "dispute changed")
    return dict(analyst=diag["analyst_verdict"], critic=diag["critic_verdict"],
                admission="BLOCKED", escalation="NOT_PROVEN", cause="UNKNOWN")


def review(case, saved):
    item = case["review"]
    receipt = item["receipt"]
    record = receipt["record"]
    decision = item["handoff"]["decision"]
    rid = case["original_run_id"]
    require(rid == saved["run_id"] and rid in record["run_ids"] == decision["run_ids"]
            and case["incident_type"] == saved["incident_type"] and case["status"] == saved["status"]
            and item["review_id"] == saved["review_id"] == record["review_id"] == decision["review_id"]
            and item["learned_context"]["context_sha256"] == record["context_sha256"] == decision["context_sha256"]
            and decision["analyst"]["verdict"] == "SELECT_CANDIDATE"
            and decision["analyst"]["candidate_id"] == decision["critic"]["candidate_id"]
            and decision["analyst"]["evidence_ids"] == decision["critic"]["evidence_ids"]
            and record["state"] == item["state"] == decision["state"]
            and digest(record) == receipt["receipt_sha256"] == decision["receipt_sha256"]
            and [(i["role"], i["status"]) for i in record["invocations"]] ==
            [("ANALYST", "VALIDATED"), ("CRITIC", "VALIDATED")]
            and decision["action_authorized"] is decision["production_authorized"] is False
            and decision["operational_decision"] == "DENY", "review binding")
    if case["status"] != "ADVISORY_ONLY":
        require(saved["review_sha256"] == receipt["receipt_sha256"], "review changed after restart")
    validate_learned_projection(decision)
    return decision


def verify_source(campaign, restart, reserved):
    require(campaign["source_sha"] == restart["source_sha"] == CAPACITY_SOURCE
            and campaign["classification"] == "V3_CAPACITY_REAL_AI_CAMPAIGN"
            and campaign["fixture_archive_used"] is False and campaign["worker"] == "TEMPORAL"
            and restart["classification"] == "V3_CAPACITY_POST_RESTART_READBACK"
            and restart["result"] == "PASS" and restart["workflow_submissions"] == 0
            and campaign["production_authorized"] is restart["production_authorized"] is False,
            "source scope")
    saved = {c["run_id"]: c for c in restart["cases"]}
    cases = campaign["cases"] + campaign["negative_cases"] + campaign["recurrences"]
    require(len(saved) == len(restart["cases"]) == len(cases) == 9
            and set(saved) == {c["original_run_id"] for c in cases}
            and not reserved.intersection(saved), "episode overlap")
    memory = {}
    for c in campaign["cases"]:
        rid = c["original_run_id"]
        row = saved[rid]
        decision = review(c, row)
        learn = c["learn"]
        ref = learn["record"]
        require(row["learned"] is True and c["status"] == ref["outcome"] == "RECOVERED"
                and decision["state"] == "CANDIDATE_ONLY"
                and ref["source_run_id"] == rid and ref["comparison_run_id"] == c["comparison_run_id"]
                and ref["case_id"] == learn["case_id"] == row["case_id"]
                and digest(ref) == learn["case_sha256"] == row["case_sha256"]
                and ref["action_receipt_sha256"] == c["receipt_sha256"] == row["receipt_sha256"]
                and ref["verification_sha256"] == digest(c["verification"]) == row["verification_sha256"]
                and ref["review_receipt_sha256"] == row["review_sha256"]
                and ref["temporal_history_sha256"] == row["history_sha256"]
                and ref["policy_readback_sha256"] == row["policy_sha256"]
                and ref["action_authorized"] is ref["production_authorized"] is False
                and ref["root_cause"] == "UNKNOWN" and ref["causality_established"] is False,
                "learn binding")
        memory[c["incident_type"]] = row
    require(len(memory) == len(campaign["cases"]) == 3, "memory scope")
    for group, disputed in (("negative_cases", True), ("recurrences", False)):
        require(len(campaign[group]) == 3 and {c["incident_type"] for c in campaign[group]} == set(memory),
                "family scope")
        for c in campaign[group]:
            row = saved[c["original_run_id"]]
            decision = review(c, row)
            original = memory[c["incident_type"]]
            ref, = decision["learned_references"]
            ctx = c["review"]["learned_context"]
            historical, = ctx["references"]
            require({k: historical[k] for k in ref if k != "model_reviews"} ==
                    {k: v for k, v in ref.items() if k != "model_reviews"}
                    and ctx["model_reviews"] == {role: {ref["citation_id"]: value}
                                                 for role, value in ref["model_reviews"].items()},
                    "context mismatch")
            require(ref["reference_id"] == original["case_id"] and ref["sha256"] == original["case_sha256"]
                    and ref["run_id"] == original["run_id"] and row["learned"] is False
                    and c["worker_submissions"] == c["action_attempts"] == 0
                    and c["workflow_readback"] == "NOT_FOUND", "reference reuse")
            if disputed:
                require(c["status"] == "ESCALATED" and c["reason"] == "NO_AGREED_CANDIDATE"
                        and decision["state"] == "DISPUTED"
                        and ref["model_reviews"] == {"ANALYST": "APPLICABLE_CHECK", "CRITIC": "NOT_APPLICABLE"}
                        and decision["critic"]["verdict"] == "CHALLENGE_CANDIDATE", "escalation")
            else:
                require(c["status"] == "ADVISORY_ONLY" and decision["state"] == "CANDIDATE_ONLY"
                        and decision["critic"]["verdict"] == "AGREE_CANDIDATE"
                        and ref["model_reviews"] == {"ANALYST": "APPLICABLE_CHECK", "CRITIC": "APPLICABLE_CHECK"}
                        and row["learned_context"] == c["review"]["learned_context"], "recurrence")
    return dict(source_sha=CAPACITY_SOURCE, persisted=len(memory), escalated=len(campaign["negative_cases"]),
                advisory_only=len(campaign["recurrences"]), transferred_to_oci=False)


def assess(payment, proxy, consoles, capture, campaign, restart):
    require(consoles["source_sha"] == capture["source_sha"] == payment["source_sha"] == SOURCE
            and consoles["producer_run"] == 50549280079
            and consoles["receiver_sha"] == "94651868136448a1106e634d03ca03a2c5254b43"
            and consoles["result"] == capture["result"] == "PASS"
            and consoles["run_id"] == capture["run_id"] and consoles["verification"] == "RECOVERED"
            and consoles["production_authorized"] is capture["production_authorized"] is False
            and consoles["learn_qualified"] is payment["learn_qualified"] is False, "installed scope")
    reserved = {p[k] for p in (payment, capture) for k in ("run_id", "comparison_run_id")}
    require(len(reserved) == 4 and capture["action_receipt_sha256"] != payment["action_receipt_sha256"]
            and capture["temporal_run_id"] != payment["temporal_run_id"], "crossed episode")
    require(payment["offline_without_evidence"] == dict(hypothesis="UNKNOWN", supported=False, decision="DENY"),
            "missing abstention")
    return dict(payment=payment, vcenter=verify_dispute(proxy), source_only=verify_source(campaign, restart, reserved),
                multiconsole_run=consoles["run_id"], installed_learn="NOT_PROVEN",
                new_inference=False, production_authorized=False, l4="HOLD")


if __name__ == "__main__":
    print(json.dumps(assess(*inputs(Path(sys.argv[1]))), indent=2, sort_keys=True))
