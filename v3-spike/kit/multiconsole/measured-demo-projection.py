"""Offline projection of a verified historical cold LAB receipt, never live authorization."""
import hashlib
import json
from pathlib import Path
import sys
import zipfile


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def project(archive, expected_sha):
    require(sha(archive.read_bytes()) == expected_sha, "archive identity")
    with zipfile.ZipFile(archive) as z:
        prefix = "enterprise-runtime/"
        status = json.loads(z.read(prefix + "enterprise-cold-runtime-status.json"))
        require(status["result"] == "PASS" and status["production_authorized"] is False
                and status["runtime_qualified"] is True and status["l4_ready"] is False, "LAB receipt")
        for name, digest in status["proof_sha256"].items():
            require(sha(z.read(prefix + name)) == digest, "proof member hash")
        report = json.loads(z.read(prefix + "enterprise-worker-report.json"))
        browser = json.loads(z.read(prefix + "enterprise-gamma-captures/receipt.json"))
        require(report["source_sha"] == browser["source_sha"] == status["source_sha"]
                and report["result"] == "PASS_SOURCE_ENTERPRISE_PROXY_WORKER_COMPARISON"
                and report["production_authorized"] is False and browser["result"] == "PASS"
                and report["completed"] == len(report["cases"]) == 6, "campaign identity")
        cases = []
        for c in report["cases"]:
            x, v, a, h = c["comparison"], c["verify"]["record"]["verification"], c["action"], c["temporal_history"]
            rid, verdict = c["run_id"], x["component_verdict"]
            require(c["result"] == "PASS" and rid == x["original_run_id"] == v["run_id"] == a["binding"]["run_id"]
                    and x["original_incident_id"] == v["incident_id"] == a["binding"]["incident_id"]
                    and verdict == v["component_verdict"] == c["expected"] and verdict in ("RECOVERED", "NOT_RECOVERED")
                    and all(q["production_authorized"] is False for q in (x, v, a, h)), "case binding")
            inv = c["review"]["assessment"]["invocations"]
            require(len(inv) == 2 and {i["role"] for i in inv} == {"ANALYST", "CRITIC"}
                    and all(i["status"] == "VALIDATED" for i in inv), "model receipts")
            measures = {k: {"success": sum(s["status"] == "SUCCESS" for s in p["samples"]), "total": len(p["samples"])}
                        for k, p in v["measurements"].items()}
            require(measures == {"baseline": {"success": 5, "total": 5}, "incident": {"success": 0, "total": 5},
                                 "after": {"success": 5 if verdict == "RECOVERED" else 0, "total": 5}}, "measured verdict")
            require(a["status"] == "FIXTURE_ACTION_COMPLETED" and h["workflow_id"] == a["binding"]["workflow_id"], "action history")
            require((c["learn"]["state"] == "REFERENCES_ONLY") == (verdict == "RECOVERED"), "Learn scope")
            frames = []
            for b in browser["cases"]:
                if b["run_id"] != rid:
                    continue
                require(b["verdict"] == verdict, "browser verdict")
                for f in b["captures"]:
                    name = f["file"]
                    require(Path(name).name == name and sha(z.read(prefix + "enterprise-gamma-captures/" + name)) == f["sha256"], "capture hash")
                    frames.append({"file": name, "sha256": f["sha256"], "viewport": b["viewport"]})
            require(len(frames) == 12, "case capture inventory")
            cases.append({"run_id": rid, "incident_id": x["original_incident_id"], "incident_type": c["incident_type"],
                          "comparison_run_id": x["comparison_run_id"], "verdict": verdict, "measurements": measures,
                          "model_receipts": [{k: i[k] for k in ("role", "model", "status", "latency_ms", "total_tokens")} for i in inv],
                          "workflow_id": h["workflow_id"], "history_sha256": h["history_sha256"], "history_events": h["history_event_count"],
                          "action_status": a["status"], "action_receipt_sha256": x["action_receipt_sha256"],
                          "original_evidence": x["original_evidence"], "comparison_evidence": x["comparison_evidence"],
                          "learn_state": c["learn"]["state"], "captures": frames, "operational_decision": "DENY"})
        require(len({r for c in cases for r in (c["run_id"], c["comparison_run_id"])}) == 12, "Run inventory")
        require(len({e["evidence_id"] for c in cases for e in c["original_evidence"] + c["comparison_evidence"]}) == 42, "Evidence inventory")
        require(sum(c["verdict"] == "RECOVERED" for c in cases) == 3, "outcome inventory")
        return {"classification": "V3_HISTORICAL_MEASURED_DEMO_PROJECTION", "source_sha": status["source_sha"],
                "archive_sha256": expected_sha, "historical_only": True, "live_runtime_bound": False,
                "production_authorized": False, "cases": cases}


if __name__ == "__main__":
    archive, digest, output = sys.argv[1:]
    result = project(Path(archive), digest)
    with Path(output).open("x") as f:
        json.dump(result, f, sort_keys=True, indent=2)
