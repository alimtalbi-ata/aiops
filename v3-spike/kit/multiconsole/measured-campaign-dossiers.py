"""Produce native ticket content from verified current campaign, never from an archive alias."""
import importlib
import json
import os
from pathlib import Path
import subprocess
import sys
binding=importlib.import_module("same-runtime-measured-binding")
renderer=importlib.import_module("measured-demo-dossiers")

def main():
    binding.require(os.getenv("GITHUB_ACTIONS")=="true" and os.getenv("RUNNER_ENVIRONMENT")=="github-hosted"
                    and os.getenv("GITHUB_REF_NAME") in ("v3-spike/po-shared-runtime-20261204","qa/v3-console-demo-projection-20261206") and os.getuid()!=0,"disposable CI")
    root=Path(os.environ["RUNNER_TEMP"]); sha=os.environ["GITHUB_SHA"]
    def read(name):
        p=root/name
        binding.require(p.is_file() and not p.is_symlink() and p.stat().st_uid==os.getuid() and p.stat().st_size<=8388608,"private campaign receipt")
        return json.loads(p.read_text())
    report=read("enterprise-worker-report.json"); restart=read("enterprise-restart-report.json")
    b=binding.project(report,restart,sha)
    binding.require(b==read("enterprise-measured-binding.json"),"same verified binding required")
    for service,cid in b["service_ids"].items():
        actual=json.loads(subprocess.check_output(["docker","inspect",cid],text=True))[0]
        binding.require(actual["Id"]==cid and actual["State"]["Running"] is True
                        and actual["State"]["Health"]["Status"]=="healthy"
                        and actual["Config"]["Labels"]["com.docker.compose.project"]=="aiops-v3-poc"
                        and actual["Config"]["Labels"]["com.docker.compose.service"]==service
                        and actual["State"]["StartedAt"]==restart["services"]["after"][service]["started_at"],"runtime changed")
    return render_bound(report,b,sha)


def render_bound(report,b,sha,installed=None):
    binding.require(report["source_sha"]==b["source_sha"]==sha,"dossier source identity")
    cases=[]
    by_run={c["run_id"]:c for c in report["cases"]}
    for c in b["cases"]:
        original=by_run[c["run_id"]]
        cases.append({"run_id":c["run_id"],"incident_id":c["incident_id"],"comparison_run_id":c["comparison_run_id"],
                      "incident_type":c["incident_type"],"verdict":c["verdict"],"operational_decision":"DENY",
                      "measurements":{k:{"success":sum(s["status"]=="SUCCESS" for s in v["samples"]),"total":len(v["samples"])}
                                      for k,v in c["measurements"].items()},
                      "model_receipts":[{k:m[k] for k in ("role","model","status","latency_ms","total_tokens")} for m in c["model_receipts"]],
                      "action_status":c["worker_status"],"action_receipt_sha256":c["worker_action_sha256"],
                      "workflow_id":c["workflow_id"],"history_events":original["temporal_history"]["history_event_count"],
                      "history_sha256":c["history_sha256"],"learn_state":original["learn"]["state"],
                      "original_evidence":c["original_evidence"],"comparison_evidence":c["comparison_evidence"]})
    d=renderer.render_cases({"source_sha":sha,"cases":cases,"campaign_profile":b.get("campaign_profile","historical-six")},provenance_label="Campaign report SHA-256",
                           provenance_digest=b["report_sha256"],classification="V3_MEASURED_CAMPAIGN_CONSOLE_DOSSIERS",
                           provenance={"report_sha256":b["report_sha256"],"restart_sha256":b["restart_sha256"],
                                       "binding_sha256":binding.digest(b),"service_ids":b["service_ids"]})
    d["same_campaign_runtime_verified_at_export"]=True
    if installed is not None:
        d["classification"]="V3_INSTALLED_MEASURED_CAMPAIGN_CONSOLE_DOSSIERS"
        d["installed_binding_sha256"]=binding.digest(installed)
        d["qualification_checkout_sha"]=installed["qualification_checkout_sha"]
        for k in ("receiver_daemon","cold_receiver_receipt_sha256","bom_sha256","archive_sha256","support_manifest_sha256","compose_project"):
            d[k]=installed[k]
    return d


def installed_dossiers():
    installed=importlib.import_module("installed-measured-campaign-binding")
    actual=installed.attest()
    root=installed.ROOT/"enterprise-console-business"
    recorded,_=installed.private_json(root/"enterprise-installed-measured-binding.json")
    binding.require(actual==recorded,"installed runtime or receipt changed")
    report,_=installed.private_json(root/"enterprise-worker-report.json")
    b=actual["binding"]
    binding.require(binding.digest(report)==b["report_sha256"],"campaign report changed")
    return render_bound(report,b,actual["product_source_sha"],installed=actual)


INSTALLED_KEYS=("installed_binding_sha256","qualification_checkout_sha","receiver_daemon",
                "cold_receiver_receipt_sha256","bom_sha256","archive_sha256",
                "support_manifest_sha256","compose_project")
CAMPAIGN_KEYS=("report_sha256","restart_sha256","binding_sha256","service_ids")


def admit_campaign_dossier(d):
    """Check a consumer's exact document against the current installed receipt."""
    mode=os.getenv("V3_INSTALLED_MEASURED_CONSOLES","0")
    binding.require(mode in ("0","1"),"explicit console admission mode")
    if mode=="1":
        binding.require(d["classification"]=="V3_INSTALLED_MEASURED_CAMPAIGN_CONSOLE_DOSSIERS"
                        and d==installed_dossiers(),"installed dossier admission")
        return {k:d[k] for k in CAMPAIGN_KEYS+INSTALLED_KEYS}
    binding.require(d["classification"]=="V3_MEASURED_CAMPAIGN_CONSOLE_DOSSIERS"
                    and d["source_sha"]==os.environ["GITHUB_SHA"]
                    and d["same_campaign_runtime_verified_at_export"] is True,
                    "source campaign admission")
    return {k:d[k] for k in CAMPAIGN_KEYS}


if __name__=="__main__":
    if len(sys.argv)==3 and sys.argv[1]=="--installed":
        d=installed_dossiers()
        output=Path(sys.argv[2])
    elif len(sys.argv)==2:
        d=main()
        output=Path(sys.argv[1])
    else:
        raise SystemExit("usage: measured-campaign-dossiers.py [--installed] OUTPUT")
    with output.open("x") as f: json.dump(d,f,sort_keys=True,indent=2)
