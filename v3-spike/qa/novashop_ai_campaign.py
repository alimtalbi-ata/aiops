"""Review the three archived physical S3 threshold crossings through actual local models.
The server readback is repeated before and after each review. No live action or causal claim.
"""
import argparse
from copy import deepcopy
import json
import os
from pathlib import Path
from types import SimpleNamespace
from novashop_twin_campaign import readback
from novashop_lab import records, topology_impact
from dual_model_advisory import config, call, _validate, AdvisoryRejection
from ai_invocation_ledger import validate_receipt
from enterprise_context import digest
from evidence_retrieval import index_references
from model_attestation import SPECS, attest

def candidate(case):
    obs=case["observation"]
    records(obs)  # Existing strict numeric and scenario binding.
    if obs["scenario_id"] not in ("NOVASHOP_S3_DOWN","NOVASHOP_S3_MEDIA_MISSING","NOVASHOP_S3_LATENCY"):
        raise ValueError("not a NovaShop S3 observation")
    refs=index_references(case["evidence"])
    if len(refs)!=1 or case["impact"]!=topology_impact(obs["scenario_id"]) or case["policy"]!="DENY" or case["rca"]!="UNKNOWN":
        raise ValueError("unverified historical case")
    return {"candidate_id":"C001","evidence_ids":["E001"],"scenario_id":obs["scenario_id"],
            "sample":obs["value"],"comparison":obs["comparison"].upper(),"threshold":obs["threshold"],"unit":obs["unit"]},next(iter(refs))

def review(case,analyst,critic,*,timeout=120):
    a,c=config(analyst),config(critic)
    if a["model"]==c["model"] or a["endpoint"]==c["endpoint"]: raise ValueError("distinct model configurations required")
    item,reference=candidate(case)
    wire={"classification":"NOVASHOP_HISTORICAL_THRESHOLD_ONLY","candidates":[item]}
    out={"classification":"NOVASHOP_ARCHIVED_MODEL_ADVISORY","run_id":case["run"]["run_id"],
         "incident_id":case["run"]["incident_id"],"scenario_id":item["scenario_id"],
         "evidence":case["evidence"],"context_sha256":digest(wire),"case_sha256":digest(case),
         "state":"UNKNOWN","analyst":None,"critic":None,"invocations":[],
         "root_cause":"UNKNOWN","causality_established":False,"confidence":None,
         "action_authorized":False,"production_authorized":False,"operational_decision":"DENY",
         "live_freshness_attested":False,"worker_action_verified":False,"learn_eligible":False}
    selected=None
    for role,provider in (("ANALYST",a),("CRITIC",c)):
        payload=deepcopy(wire)
        if role=="CRITIC": payload["analyst_selection"]=deepcopy(selected)
        answer,receipt=call(role,provider,payload,timeout,domain="NOVASHOP_ARCHIVE_V1")
        if receipt["status"]=="RECEIVED":
            try: valid=_validate(answer,{"C001":item},role,"C001" if role=="CRITIC" else None)
            except AdvisoryRejection as exc: receipt.update(status="REJECTED",rejection_code=str(exc))
            else: receipt["status"]="VALIDATED"
        out["invocations"].append(validate_receipt(receipt))
        if receipt["status"]!="VALIDATED": break
        selected=valid
        out[role.lower()]={**valid,"evidence_ids":[reference] if valid["evidence_ids"] else []}
        if valid["verdict"]=="ABSTAIN": break
    if out["critic"] is not None:
        verdict=out["critic"]["verdict"]
        if verdict=="AGREE_CANDIDATE": out["state"]="OBSERVATION_SUPPORTED"
        elif verdict=="CHALLENGE_CANDIDATE": out["state"]="DISPUTED"
    return {**out,"review_sha256":digest(out)}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--campaign",required=True)
    parser.add_argument("--latency-campaign",required=True)
    parser.add_argument("--receipt",required=True)
    parser.add_argument("--analyst-port",type=int,required=True)
    parser.add_argument("--critic-port",type=int,required=True)
    parser.add_argument("--report",type=Path,required=True)
    args=parser.parse_args()
    if os.environ.get("GITHUB_ACTIONS")!="true" or os.environ.get("RUNNER_ENVIRONMENT")!="github-hosted":
        raise ValueError("disposable hosted CI required")
    args.mode="readback"
    ports=[args.analyst_port,args.critic_port]
    if len(set(ports))!=2: raise ValueError("distinct model ports required")
    providers=[config({"endpoint":f"http://127.0.0.1:{port}/v1/chat/completions","model":spec[0]}) for port,spec in zip(ports,SPECS)]
    models=[attest(port,*spec) for port,spec in zip(ports,SPECS)]
    if len({m["manifest_sha256"] for m in models})!=2: raise ValueError("distinct model manifests required")
    canonical=readback(args)
    if canonical!=json.loads(Path(args.receipt).read_text()): raise ValueError("historical receipt mismatch")
    report={"classification":"NOVASHOP_REAL_LOCAL_MODEL_ARCHIVE_EXPERIMENT","result":"FAIL","source_sha":os.environ["GITHUB_SHA"],
            "archive_sha256_by_campaign":canonical["archive_sha256_by_campaign"],"readback_sha256":digest(canonical),
            "models":models,"cases":[],"production_authorized":False,"action_authorized":False,
            "model_independence_attested":False,"receipt_persisted_in_aiops_ledger":False}
    def save():
        tmp=args.report.with_suffix(".tmp")
        tmp.write_text(json.dumps(report,indent=2,sort_keys=True)+"\n")
        tmp.replace(args.report)
    save()
    for case in canonical["cases"]:
        if readback(args)!=canonical: raise ValueError("server readback changed before review")
        result=review(case,*providers)
        if readback(args)!=canonical: raise ValueError("server readback changed after review")
        report["cases"].append(result);save()
    report["model_digests_unchanged"]=[attest(port,*spec) for port,spec in zip(ports,SPECS)]==models
    report["result"]="PASS" if report["model_digests_unchanged"] and len(report["cases"])==3 and all(
        len(c["invocations"])==2 and all(r["status"]=="VALIDATED" for r in c["invocations"]) and c["state"]=="OBSERVATION_SUPPORTED"
        for c in report["cases"]) else "FAIL"
    save()
    return 0 if report["result"]=="PASS" else 1

if __name__=="__main__": raise SystemExit(main())
