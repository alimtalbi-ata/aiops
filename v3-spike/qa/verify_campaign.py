"""Offline reconciliation of the measured E17/E28 test book with its CI archive."""
import argparse
import csv
import hashlib
import json
import re
import zipfile
from datetime import datetime
from pathlib import Path

def digest(data):
    return hashlib.sha256(json.dumps(data,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()

def require(condition,message):
    if not condition:raise ValueError(message)

def verify(archive,table,sha256,source_sha):
    require(re.fullmatch(r"[a-f0-9]{64}",sha256) and re.fullmatch(r"[a-f0-9]{40}",source_sha),"invalid expected hashes")
    with open(archive,"rb") as f:
        require(hashlib.file_digest(f,"sha256").hexdigest()==sha256,"archive SHA mismatch")
    with zipfile.ZipFile(archive) as z,open(table,encoding="utf-8",newline="") as f:
        names=z.namelist()
        require(len(names)==len(set(names)) and len(names)<=1000,"ambiguous archive")
        require(sum(x.file_size for x in z.infolist())<=500_000_000,"archive too large")
        require(z.testzip() is None,"archive CRC failure")
        require(z.read("source-sha.txt").decode().strip()==source_sha,"source SHA mismatch")
        def read(name):
            require(z.getinfo(name).file_size<=5_000_000,"oversized report")
            return json.loads(z.read(name))
        rows=list(csv.DictReader(f))
        require([r["test_id"] for r in rows]==["AUTO-01","AUTO-02","HITL-01","HITL-02"],"scenario roster mismatch")
        auto=[read("autonomous-campaign.json"),read("autonomous-campaign-2.json")]
        pair=read("autonomous-pair-readback.json")
        learns=[read("autonomous-learn.json"),read("autonomous-learn-2.json")]
        hitl=read("linked-worker-campaign.json")["episodes"]
        require(len(hitl)==2 and pair["result"]=="PASS" and pair["admission_count"]==2
                and pair["distinct_runs"]==6 and pair["distinct_evidence"]==22,"pair proof mismatch")
        all_runs=[];all_evidence=[];compared=0
        for i,(r,d) in enumerate(zip(rows,auto+hitl)):
            autonomous=i<2
            v=d["verification"];m=v["measurements"];a=d["action_receipt"]
            p=d.get("application_probe")
            review=d.get("review") if autonomous else p.get("pre_action_review") if p else None
            expected={"original_run":v["original_run_id"],"comparison_run":v["comparison_run_id"],
                "baseline_ms":m["baseline_ms"],"incident_ms":m["incident_ms"],"recovery_ms":m["recovery_ms"],
                "http_requests":d["http_requests"],"original_evidence":len(v["original_evidence"]),
                "comparison_evidence":len(v["comparison_evidence"]),"worker_executions":d["worker_submissions"] if autonomous else d["activities_completed"],
                "hitl_decision_receipts":d["hitl_receipts"] if autonomous else d["target_audit"]["decision_count"],
                "temporal_history_events":d["history_events"],"expected_verdict":v["status"],"test_status":d["result"],
                "application_run":p["run_id"] if p else "N/A","application_ms":p["median_ms"] if p else "N/A",
                "application_evidence":len(p["evidence"]) if p else 0}
            require(digest(a)==d["action_receipt_sha256"]==v["action_receipt_sha256"],"action receipt mismatch")
            require(d["production_authorized"] is False and v["causality_established"] is False,"unsafe claim")
            if review:
                inv={x["role"]:x for x in review["invocations"]}
                require(set(inv)=={"ANALYST","CRITIC"} and all(x["status"]=="VALIDATED" for x in inv.values()),"IA review mismatch")
                expected.update(analyst_latency_ms=inv["ANALYST"]["latency_ms"],critic_latency_ms=inv["CRITIC"]["latency_ms"],
                    analyst_total_tokens=inv["ANALYST"]["total_tokens"],critic_total_tokens=inv["CRITIC"]["total_tokens"],
                    retry_count=sum(x["retry_count"] for x in inv.values()),rag_reference_count=review["rag_reference_count"])
                require(digest(review["plan"])==review["plan_sha256"],"plan hash mismatch")
            if autonomous:
                policy=pair["episodes"][i];learn=learns[i];case=learn["case"]
                require(d["hitl_receipts"]==0 and d["worker_submissions"]==1 and v["status"]=="RECOVERED","autonomous outcome mismatch")
                require(policy["result"]==learn["result"]=="PASS" and policy["action_receipt_sha256"]==digest(a)
                        and case["policy_readback_sha256"]==digest(policy) and case["verification_sha256"]==digest(v)
                        and case["plan_sha256"]==review["plan_sha256"] and digest(case)==learn["case_sha256"]
                        and learn["gamma_progress"]["state"]=="RECOVERED","readback mismatch")
                dt=lambda s:datetime.fromisoformat(s.replace("Z","+00:00"))
                windows=d["detection"]["windows"]
                first=next(w for w in windows if w.get("median",0)>2*d["detection"]["baseline"]["median"])
                detected=dt(d["detection"]["incident"]["at"])
                expected.update(first_degraded_to_detection_s=(detected-dt(first["at"])).total_seconds(),
                    detection_to_recovery_observation_s=(dt(v["recovery_observed_at"])-detected).total_seconds(),
                    policy_or_hitl_readback="PASS",learn_readback="PASS",gamma_readback="PASS")
                all_runs += [v["original_run_id"],v["comparison_run_id"],p["run_id"]]
                all_evidence += [x["evidence_id"] for x in v["original_evidence"]+v["comparison_evidence"]+p["evidence"]]
            else:
                expected.update(policy_or_hitl_readback="PASS",learn_readback="N/A",gamma_readback="PASS")
                require(d["browser_verify_match"] is True and read("linked-audit-restart.json")["episodes"][i-2]["result"]=="PASS","HITL readback mismatch")
            for key,value in expected.items():
                actual=r[key]
                same=float(actual)==value if type(value) in (int,float) and actual not in ("N/M","N/A") else actual==str(value)
                require(same,f"{r['test_id']}: {key} mismatch ({actual!r} != {value!r})")
                compared+=1
        require(len(all_runs)==len(set(all_runs))==6 and len(all_evidence)==len(set(all_evidence))==22,"cross-episode identity reuse")
    return {"result":"PASS","source_sha":source_sha,"archive_sha256":sha256,"episodes":len(rows),"fields_compared":compared,
            "distinct_autonomous_runs":6,"distinct_autonomous_evidence":22,"classification":"OFFLINE_COHERENCE_ONLY"}

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("archive",type=Path);p.add_argument("table",type=Path)
    p.add_argument("--sha256",required=True);p.add_argument("--source-sha",required=True)
    a=p.parse_args()
    print(json.dumps(verify(a.archive,a.table,a.sha256,a.source_sha),sort_keys=True))
