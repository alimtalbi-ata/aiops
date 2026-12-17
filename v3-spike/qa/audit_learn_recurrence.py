"""Offline audit: distinguish retrieval, validated model review and applicable citation.
A positive reference must never be treated as observed evidence or action permission.
"""
import argparse,json
from enterprise_context import digest

def require(ok,reason):
    if not ok:raise ValueError(reason)

def audit(report,sha):
    require(report["source_sha"]==sha and report["classification"]=="V3_CAPACITY_REAL_AI_CAMPAIGN","source")
    require(report["production_authorized"] is False,"production")
    kinds={"CPU_SATURATION","DISK_CAPACITY","DB_CONNECTION_SATURATION"}
    cases={c["incident_type"]:c for c in report["cases"]}
    recurrence={c["incident_type"]:c for c in report["recurrences"]}
    require(len(report["cases"])==len(report["recurrences"])==3 and set(cases)==set(recurrence)==kinds,"coverage")
    rows=[];seen=set()
    for kind in sorted(kinds):
        prior=cases[kind];current=recurrence[kind];review=current["review"]
        record=review["receipt"]["record"];decision=review["handoff"]["decision"];proof=review["learned_context"]
        require(current["status"]=="ADVISORY_ONLY" and current["worker_submissions"]==current["action_attempts"]==0 and current["workflow_readback"]=="NOT_FOUND","unsafe recurrence")
        require(review["review_id"]==record["review_id"]==decision["review_id"] and review["review_id"] not in seen,"identity")
        seen.add(review["review_id"])
        require(digest(record)==review["receipt"]["receipt_sha256"]==decision["receipt_sha256"] and digest(decision)==review["handoff"]["decision_sha256"],"integrity")
        require(record["context_sha256"]==decision["context_sha256"]==proof["context_sha256"] and current["original_run_id"] in record["run_ids"],"context")
        require(decision["production_authorized"] is False and decision["action_authorized"] is False,"permission")
        refs=proof["references"];ids={ref["citation_id"] for ref in refs}
        require(len(refs)==len(ids)==int(prior["status"]=="RECOVERED"),"retrieval")
        if refs:
            ref=refs[0];old=prior["learn"];learn=old["record"]
            require(ref["reference_id"]==old["case_id"]==learn["case_id"] and ref["sha256"]==old["case_sha256"]==digest(learn),"learn identity")
            require(ref["run_id"]==learn["source_run_id"]==prior["original_run_id"] and ref["resource"]==learn["scope"],"learn scope")
            require(not set(record["run_ids"])&{learn["source_run_id"],learn["comparison_run_id"],learn["refresh_run_id"]},"historical separation")
            require(ref["observed_evidence"] is False and not ids&{e["evidence_id"] for e in decision["observed_evidence"]},"evidence separation")
        verdicts={}
        for role in ("ANALYST","CRITIC"):
            calls=[c for c in record["invocations"] if c["role"]==role]
            require(len(calls)<=1,"duplicate call")
            raw=proof["model_reviews"].get(role,{})
            require(set(raw)<=ids and all(x in ("APPLICABLE_CHECK","NOT_APPLICABLE","UNCERTAIN") for x in raw.values()),"raw verdict")
            output=decision[role.lower()]
            if raw:
                require(len(calls)==1 and calls[0]["status"]=="VALIDATED" and output is not None,"unvalidated model review")
                require({k for k,x in raw.items() if x=="APPLICABLE_CHECK"}==set(output["reference_ids"])&ids,"citation mismatch")
            verdicts[role]={"status":calls[0]["status"] if calls else "NOT_RUN",
                "verdicts":raw,"unreviewed":len(ids-set(raw))}
        rows.append({"incident_type":kind,"run_id":current["original_run_id"],"review_id":review["review_id"],
            "retrieved":len(refs),"roles":verdicts})
    return {"classification":"OFFLINE_LEARN_RECURRENCE_AUDIT","source_sha":sha,"rows":rows,
        "retrieved":sum(r["retrieved"] for r in rows),
        "applicable":sum(x=="APPLICABLE_CHECK" for r in rows for v in r["roles"].values() for x in v["verdicts"].values()),
        "not_applicable":sum(x=="NOT_APPLICABLE" for r in rows for v in r["roles"].values() for x in v["verdicts"].values()),
        "uncertain":sum(x=="UNCERTAIN" for r in rows for v in r["roles"].values() for x in v["verdicts"].values()),
        "unreviewed":sum(v["unreviewed"] for r in rows for v in r["roles"].values()),
        "both_models_applicable":sum(r["retrieved"]>0 and all("APPLICABLE_CHECK" in v["verdicts"].values() for v in r["roles"].values()) for r in rows),
        "production_authorized":False,"inference_performed":False}

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("report");p.add_argument("--source-sha",required=True);a=p.parse_args()
    with open(a.report) as f:print(json.dumps(audit(json.load(f),a.source_sha),sort_keys=True))
