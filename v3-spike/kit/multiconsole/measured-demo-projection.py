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


CONSOLE_ARCHIVE = '079801ae93dca9d1efaad5921d0425a6f227da19dc49dafa408a3f8c8d69a883'
CONSOLE_SOURCE = '459032dc5a0c4ee6730b702cf72f646071d36ae4'
CONSOLE_SOURCES = {CONSOLE_ARCHIVE: CONSOLE_SOURCE,
    '7bdc2addc03fe38d018be58cb71128a9462e4ccac1d9376811da9026d8437caa': 'e582cf2cbce253e34354cd3adae120fb8d2079fc'}
CONSOLE_PLAN = (('VCENTER_API_DOWN','RECOVERED'),('NAS_PROTOCOL_UNAVAILABLE','NOT_RECOVERED'))


def project(archive, expected_sha):
    require(sha(archive.read_bytes()) == expected_sha, "archive identity")
    with zipfile.ZipFile(archive) as z:
        require(len(z.namelist()) == len(set(z.namelist())) and z.testzip() is None, "archive inventory")
        console = expected_sha in CONSOLE_SOURCES
        prefix = "business/" if console else "enterprise-runtime/"
        n = len(CONSOLE_PLAN) if console else 6
        status = json.loads(z.read(prefix + "enterprise-cold-runtime-status.json"))
        require(status["result"] == "PASS" and status["production_authorized"] is False
                and status["runtime_qualified"] is True and status["l4_ready"] is False, "LAB receipt")
        if console:
            technical = json.loads(z.read("receipt.json"))
            require(status["classification"] == "V3_ENTERPRISE_CONSOLE_BUSINESS_LAB"
                    and status["campaign_profile"] == "unified-two"
                    and status["source_sha"] == technical["source_sha"] == CONSOLE_SOURCES[expected_sha]
                    and technical["classification"] == "V3_ENTERPRISE_CONSOLE_COLD_RECEIVER"
                    and technical["result"] == "PASS" and technical["production_authorized"] is False
                    and technical["business_campaign_executed"] is False
                    and status["cold_receiver_receipt_sha256"] == "sha256:" + sha(z.read("receipt.json"))
                    and all(status[k] == technical[k] for k in ("bom_sha256","archive_sha256","receiver_daemon")),
                    "signed package receipt binding")
            require(set(status["proof_sha256"]) == {
                "enterprise-worker-report.json","enterprise-restart-report.json",
                "enterprise-gamma-captures/receipt.json","enterprise-owner-mounts.json",
                "enterprise-browser-mounts.json","enterprise-gamma-installed-image.json",
                "enterprise-gamma-installed-readback.json","enterprise-gamma-installed-db-hashes.json"},
                "business proof inventory")
        for name, digest in status["proof_sha256"].items():
            require(sha(z.read(prefix + name)) == digest, "proof member hash")
        report = json.loads(z.read(prefix + "enterprise-worker-report.json"))
        browser = json.loads(z.read(prefix + "enterprise-gamma-captures/receipt.json"))
        require(report["source_sha"] == browser["source_sha"] == status["source_sha"]
                and report["result"] == "PASS_SOURCE_ENTERPRISE_PROXY_WORKER_COMPARISON"
                and report["production_authorized"] is False and browser["result"] == "PASS"
                and report["completed"] == len(report["cases"]) == n, "campaign identity")
        if console:
            require(report["campaign_profile"] == browser["campaign_profile"] == "unified-two"
                    and tuple((c["incident_type"],c["expected"]) for c in report["cases"]) == CONSOLE_PLAN
                    and browser["captures"] == 12*n and len(browser["cases"]) == 4*n, "explicit campaign plan")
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
        require(len({r for c in cases for r in (c["run_id"], c["comparison_run_id"])}) == 2*n, "Run inventory")
        require(len({e["evidence_id"] for c in cases for e in c["original_evidence"] + c["comparison_evidence"]}) == 7*n, "Evidence inventory")
        require(sum(c["verdict"] == "RECOVERED" for c in cases) == n//2, "outcome inventory")
        return {"classification": "V3_HISTORICAL_MEASURED_DEMO_PROJECTION", "source_sha": status["source_sha"],
                "archive_sha256": expected_sha, "campaign_profile": "unified-two" if console else "historical-six",
                "historical_only": True, "live_runtime_bound": False,
                "production_authorized": False, "cases": cases}



def comparison_summary(projection):
    """Read-only presentation data derived from a verified projection, not live NOC metrics."""
    require(projection["classification"] == "V3_HISTORICAL_MEASURED_DEMO_PROJECTION"
            and projection["historical_only"] is True
            and projection["live_runtime_bound"] is False
            and projection["production_authorized"] is False, "historical scope")
    cases = projection["cases"]
    rows = []
    for c in cases:
        phases = {}
        for phase in ("baseline", "incident", "after"):
            m = c["measurements"][phase]
            require(type(m["success"]) is int and type(m["total"]) is int
                    and 0 <= m["success"] <= m["total"] and m["total"] > 0, "probe counts")
            phases[phase] = {"success": m["success"], "total": m["total"],
                             "success_percent": round(100 * m["success"] / m["total"], 2)}
        rows.append({"incident_id": c["incident_id"], "run_id": c["run_id"],
                     "incident_type": c["incident_type"], "verdict": c["verdict"],
                     "phases": phases, "action_status": c["action_status"],
                     "learn_state": c["learn_state"], "operational_decision": c["operational_decision"],
                     "model_receipts": c["model_receipts"],
                     "evidence_refs": {"original": c["original_evidence"],
                                       "comparison": c["comparison_evidence"]},
                     "temporal_ref": {"workflow_id": c["workflow_id"],
                                      "history_sha256": c["history_sha256"],
                                      "history_events": c["history_events"]},
                     "action_receipt_sha256": c["action_receipt_sha256"],
                     "comparison_run_id": c["comparison_run_id"]})
    return {"classification": "V3_HISTORICAL_COMPARISON_SUMMARY",
            "source_sha": projection["source_sha"], "archive_sha256": projection["archive_sha256"],
            "historical_only": True, "live_runtime_bound": False, "production_authorized": False,
            "episode_count": len(rows), "recovered_count": sum(r["verdict"] == "RECOVERED" for r in rows),
            "not_recovered_count": sum(r["verdict"] == "NOT_RECOVERED" for r in rows),
            "rows": rows}


if __name__ == "__main__":
    args = sys.argv[1:]
    summary_only = args[:1] == ["--comparison-summary"]
    archive, digest, output = args[1:] if summary_only else args
    result = project(Path(archive), digest)
    if summary_only:
        result = comparison_summary(result)
    with Path(output).open("x") as f:
        json.dump(result, f, sort_keys=True, indent=2)
