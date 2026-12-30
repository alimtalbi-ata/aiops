"""Repeat model evaluation on exact retained physical evidence, not a live service qualification."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"vertical"))
from novashop_twin_campaign import cases
from novashop_ai_review import review,validate_assessment,PROMPT_VERSION
from model_attestation import SPECS,attest

PINS={"twin-readback.json":"d5c4c3b050bf0aee11b7c9e2216ef3425290f4b49be91b40dcc856f4ac22a5df",
      "s3.json":"dcda58b3a61bcff378e4ad9905c0a0bbfa80bed5493fbd2a566f21b02f949cc9",
      "s3-latency.json":"ec7198a6706c36a23a1009aaadd60b03de7c203d48696f92f8b6f741e3914ebb"}
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("archive",type=Path);p.add_argument("report",type=Path)
    p.add_argument("analyst_port",type=int);p.add_argument("critic_port",type=int)
    a=p.parse_args()
    if os.getenv("GITHUB_ACTIONS")!="true" or os.getenv("RUNNER_ENVIRONMENT")!="github-hosted":
        raise ValueError("disposable CI required")
    for n,sha in PINS.items():
        raw=(a.archive/n).read_bytes()
        if len(raw)>1048576 or hashlib.sha256(raw).hexdigest()!=sha: raise ValueError("retained archive mismatch")
    archive=json.loads((a.archive/"twin-readback.json").read_bytes())
    hashes,physical=cases(a.archive/"s3.json",a.archive/"s3-latency.json")
    if (archive["source_sha"]!="46461e45d5dc994ee48a7daf286d5e3b2a706778"
        or archive["archive_sha256_by_campaign"]!=hashes or len(archive["cases"])!=3
        or archive["production_authorized"] is not False or archive["action_authorized"] is not False
        or [x["observation"] for x in archive["cases"]]!=[x[0] for x in physical]):
        raise ValueError("retained incident binding mismatch")
    ports=[a.analyst_port,a.critic_port]
    if len(set(ports))!=2 or not all(1024<=n<=65535 for n in ports):raise ValueError("distinct isolated ports required")
    providers=[{"endpoint":f"http://127.0.0.1:{port}/v1/chat/completions","model":spec[0]} for port,spec in zip(ports,SPECS)]
    models=[attest(port,*spec) for port,spec in zip(ports,SPECS)]
    out={"classification":"NOVASHOP_ARCHIVED_PROMPT_REGRESSION_ONLY","source_sha":os.environ["GITHUB_SHA"],
         "archive_source_sha":archive["source_sha"],"archive_pins":PINS,"prompt_version":PROMPT_VERSION,
         "models":models,"cases":[],"result":"FAIL","live_readback_performed":False,
         "receipt_persisted_in_aiops_ledger":False,"production_authorized":False,"action_authorized":False}
    def save(): a.report.write_text(json.dumps(out,indent=2,sort_keys=True)+"\n")
    save()
    for case in archive["cases"]:
        assessment=review(case,*providers)
        validate_assessment(case,assessment,providers)
        out["cases"].append(assessment);save()
    out["model_digests_unchanged"]=[attest(port,*spec) for port,spec in zip(ports,SPECS)]==models
    if out["model_digests_unchanged"] and all(c["state"]=="OBSERVATION_SUPPORTED" and len(c["invocations"])==2 and all(x["status"]=="VALIDATED" for x in c["invocations"]) for c in out["cases"]):
        out["result"]="PASS"
    save()
    return int(out["result"]!="PASS")
if __name__=="__main__":raise SystemExit(main())
