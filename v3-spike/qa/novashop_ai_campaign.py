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
from ai_invocation_ledger import InvocationLedger
from enterprise_context import digest
from evidence_retrieval import index_references
from model_attestation import SPECS, attest

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--campaign",required=True)
    parser.add_argument("--latency-campaign",required=True)
    parser.add_argument("--receipt",required=True)
    parser.add_argument("--analyst-port",type=int,required=True)
    parser.add_argument("--critic-port",type=int,required=True)
    parser.add_argument("--report",type=Path,required=True)
    parser.add_argument("--ledger-root",type=Path,required=True)
    parser.add_argument("--prior",type=Path)
    args=parser.parse_args()
    if os.environ.get("GITHUB_ACTIONS")!="true" or os.environ.get("RUNNER_ENVIRONMENT")!="github-hosted":
        raise ValueError("disposable hosted CI required")
    args.mode="readback"
    ports=[args.analyst_port,args.critic_port]
    if len(set(ports))!=2: raise ValueError("distinct model ports required")
    providers=[config({"endpoint":f"http://127.0.0.1:{port}/v1/chat/completions","model":spec[0]}) for port,spec in zip(ports,SPECS)]
    canonical=readback(args)
    if canonical!=json.loads(Path(args.receipt).read_text()): raise ValueError("historical receipt mismatch")
    def read_case(run_id):
        current=readback(args)
        if current!=canonical: raise ValueError("canonical readback changed")
        matches=[case for case in current["cases"] if case["run"]["run_id"]==run_id]
        if len(matches)!=1: raise ValueError("foreign or ambiguous Run")
        return matches[0]
    ledger=InvocationLedger(args.ledger_root)
    if args.prior:
        report=json.loads(args.prior.read_text())
        if report["readback_sha256"]!=digest(canonical) or report["source_sha"]!=os.environ["GITHUB_SHA"]:
            raise ValueError("foreign IA report")
        if len(report["cases"])!=3 or len(report["ledger_receipts"])!=3:
            raise ValueError("incomplete IA ledger")
        for case,saved in zip(report["cases"],report["ledger_receipts"]):
            restored=ledger.read_novashop(saved["review_id"],read_case,case["run_id"],*providers)
            if restored!=saved or restored["assessment"]!=case: raise ValueError("ledger readback mismatch")
        args.report.write_text(json.dumps(report,indent=2,sort_keys=True)+"\n")
        return 0
    models=[attest(port,*spec) for port,spec in zip(ports,SPECS)]
    if len({m["manifest_sha256"] for m in models})!=2: raise ValueError("distinct model manifests required")
    report={"classification":"NOVASHOP_REAL_LOCAL_MODEL_ARCHIVE_EXPERIMENT","result":"FAIL","source_sha":os.environ["GITHUB_SHA"],
            "archive_sha256_by_campaign":canonical["archive_sha256_by_campaign"],"readback_sha256":digest(canonical),
            "models":models,"cases":[],"production_authorized":False,"action_authorized":False,
            "model_independence_attested":False,"receipt_persisted_in_aiops_ledger":True,"ledger_receipts":[]}
    def save():
        tmp=args.report.with_suffix(".tmp")
        tmp.write_text(json.dumps(report,indent=2,sort_keys=True)+"\n")
        tmp.replace(args.report)
    save()
    for case in canonical["cases"]:
        if readback(args)!=canonical: raise ValueError("server readback changed before review")
        receipt=ledger.execute_novashop(read_case,case["run"]["run_id"],*providers)
        result=receipt["assessment"]
        report["ledger_receipts"].append(receipt)
        if readback(args)!=canonical: raise ValueError("server readback changed after review")
        report["cases"].append(result);save()
    report["model_digests_unchanged"]=[attest(port,*spec) for port,spec in zip(ports,SPECS)]==models
    report["result"]="PASS" if report["model_digests_unchanged"] and len(report["cases"])==3 and all(
        len(c["invocations"])==2 and all(r["status"]=="VALIDATED" for r in c["invocations"]) and c["state"]=="OBSERVATION_SUPPORTED"
        for c in report["cases"]) else "FAIL"
    save()
    return 0 if report["result"]=="PASS" else 1

if __name__=="__main__": raise SystemExit(main())
