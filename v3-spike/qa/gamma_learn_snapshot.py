"""Build the allowlisted GAMMA projection from both retained LAB audits."""
import hashlib
import json
from pathlib import Path
import sys

from novashop_learn_lookup import RetainedLearn, NOVASHOP, NOVASHOP_REDIS
from novashop_retained_learn_audit import audit as audit_s3
from enterprise_context import digest


def check(ok):
    if not ok:
        raise ValueError("unbound GAMMA Learn projection")


def build(s3, redis):
    catalog = RetainedLearn(s3, redis)
    def read(root, name):
        return json.loads((root / name).read_bytes())
    original = read(s3, "e34.json")
    native = read(redis, "native-readback.json")
    result = []
    for row in catalog.index():
        if row["scope"] == NOVASHOP:
            case = original["private_learn"]["case"]
            review = original["review"]["review"]
            history = original["temporal_history"]
            availability = audit_s3(s3)["demo_projection"]["s3_availability"]
            attempt = history["activity_attempt"]
            check(original["policy_admission_consumed"] is True)
        else:
            check(row["scope"] == NOVASHOP_REDIS)
            case = read(redis, "redis-learn.json")["case"]
            review = native["model_review"]
            history = native["native_authority"]["native_temporal_history"]
            availability = [case["measurements"]["redis_"+phase]["value"]
                            for phase in ("before", "during", "after")]
            attempt = history["attempt"]
            check(native["native_authority"]["readback"]["consumed_at"])
        check(row["case_sha256"] == digest(case) and availability == [1, 0, 1])
        check(catalog.by_run(row["comparison_run_id"]) == row)
        check(row["source_run_id"] == history["workflow_id"] == review["run_id"])
        check(review["state"] == "OBSERVATION_SUPPORTED" and attempt == 1)
        calls = [{k: c[k] for k in ("role", "model", "total_tokens", "latency_ms", "status")}
                 for c in review["invocations"]]
        check([c["role"] for c in calls] == ["ANALYST", "CRITIC"]
              and all(c["status"] == "VALIDATED" for c in calls))
        result.append(dict(row, calls=calls, availability=availability, attempts=attempt,
                           history_sha256=case["temporal_history_sha256"],
                           evidence=[e["evidence_id"] for e in case["original_evidence"]],
                           comparison=[e["evidence_id"] for e in case["comparison_evidence"]]))
    return json.dumps(result, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


if __name__ == "__main__":
    data = build(Path(sys.argv[1]), Path(sys.argv[2]))
    if len(sys.argv) == 3:
        print(data)
    else:
        html = Path(sys.argv[3]).read_text()
        check(html.count('<script id="learn-data" type="application/json">'+data+'</script>') == 1)
        check(hashlib.sha256(data.encode()).hexdigest() in html)
        print("GAMMA Learn projection matches both retained audits")
