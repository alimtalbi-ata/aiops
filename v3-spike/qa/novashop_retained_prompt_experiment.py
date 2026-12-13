"""One explicitly scoped E33_V2 prompt experiment on pinned historical observations.
Not a live Core readback, not a ledger replay, and never an action grant.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import zipfile
from novashop_ai_review import candidate, review, validate_assessment
from model_attestation import SPECS, attest

ARCHIVE_SHA="ca5d37ebf7f1abf8aef0243adec8c25f35b9c17b12888af44a10cdc69ed08872"
SOURCE_SHA="f066965b930665e7564260e21e09f07c4c247121"
RUNS={"NOVASHOP_S3_DOWN":"RUN-43C6ABD329BEDB02",
      "NOVASHOP_S3_MEDIA_MISSING":"RUN-E94DE6E9FF4BB1EC"}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--archive",type=Path,required=True)
    p.add_argument("--report",type=Path,required=True)
    p.add_argument("--analyst-port",type=int,required=True)
    p.add_argument("--critic-port",type=int,required=True)
    a=p.parse_args()
    if os.environ.get("GITHUB_ACTIONS")!="true" or os.environ.get("RUNNER_ENVIRONMENT")!="github-hosted":
        raise ValueError("isolated hosted CI required")
    if a.archive.stat().st_size>1048576 or hashlib.sha256(a.archive.read_bytes()).hexdigest()!=ARCHIVE_SHA:
        raise ValueError("foreign historical archive")
    with zipfile.ZipFile(a.archive) as z:
        if z.getinfo("twin-readback.json").file_size>65536: raise ValueError("oversized readback")
        canonical=json.loads(z.read("twin-readback.json"))
    if (canonical["source_sha"]!=SOURCE_SHA or canonical["classification"]!="NOVASHOP_HISTORICAL_PHYSICAL_EVIDENCE_AND_MODELED_TWIN"
        or any(canonical[k] is not False for k in ("action_authorized","production_authorized","live_recovery_attested","aiops_worker_executed"))):
        raise ValueError("foreign archived source")
    cases=[c for c in canonical["cases"] if c["observation"]["scenario_id"] in RUNS]
    if len(cases)!=2 or {c["observation"]["scenario_id"]:c["run"]["run_id"] for c in cases}!=RUNS:
        raise ValueError("foreign binary cases")
    for case in cases: candidate(case)
    ports=[a.analyst_port,a.critic_port]
    if len(set(ports))!=2: raise ValueError("distinct model ports required")
    models=[attest(port,*spec) for port,spec in zip(ports,SPECS)]
    providers=[{"endpoint":f"http://127.0.0.1:{port}/v1/chat/completions","model":spec[0]} for port,spec in zip(ports,SPECS)]
    report={"classification":"NOVASHOP_E33_V2_RETAINED_PROMPT_EXPERIMENT_ONLY","source_sha":os.environ["GITHUB_SHA"],
            "retained_source_sha":SOURCE_SHA,"retained_archive_sha256":ARCHIVE_SHA,"models":models,
            "cases":[],"result":"INCOMPLETE","live_core_readback":False,"receipt_persisted_in_aiops_ledger":False,
            "live_freshness_attested":False,"production_authorized":False,"action_authorized":False}
    def save(): a.report.write_text(json.dumps(report,indent=2,sort_keys=True)+"\n")
    save()
    for case in cases:
        out=review(case,*providers,prompt_version="E33_V2")
        validate_assessment(case,out,providers)
        if any(r["prompt_version"]!="E33_V2" for r in out["invocations"]):
            raise ValueError("unexpected prompt version")
        report["cases"].append(out)
        save()
    report["model_digests_unchanged"]=[attest(port,*spec) for port,spec in zip(ports,SPECS)]==models
    report["result"]="PASS" if report["model_digests_unchanged"] and all(
        c["state"]=="OBSERVATION_SUPPORTED" and len(c["invocations"])==2 and all(r["status"]=="VALIDATED" for r in c["invocations"])
        for c in report["cases"]) else "FAIL"
    save()
    return 0 if report["result"]=="PASS" else 1

if __name__=="__main__": raise SystemExit(main())
