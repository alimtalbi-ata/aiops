"""Index qualified E12 captures by exact source and canonical case, without replay."""
import hashlib
import json
import os
from pathlib import Path
import re
import struct
import sys

def require(ok,msg):
    if not ok: raise ValueError(msg)

def main(root,glpi,out):
    source=os.environ["GITHUB_SHA"]
    require(re.fullmatch(r"[a-f0-9]{40}",source),"source")
    require(root==Path(os.environ["RUNNER_TEMP"])/"v3-observability"
            and glpi==Path(os.environ["RUNNER_TEMP"])/"glpi-proof"
            and os.environ.get("GITHUB_ACTIONS")=="true"
            and os.environ.get("RUNNER_ENVIRONMENT")=="github-hosted"
            and os.environ.get("GITHUB_REF_NAME")=="v3-spike/po-shared-runtime-20261204"
            and os.getuid()!=0,"disposable convergence run")
    def load(p):
        r=json.loads(p.read_text())
        require(r["source_sha"]==source and r["production_authorized"] is False,"receipt source")
        if "result" in r: require(r["result"]=="PASS","qualified receipt")
        return r
    manifest=load(root/"e12-cases.json")
    g=load(glpi/"e12-receipt.json")
    gc=load(glpi/"e12-capture/receipt.json")
    e=load(root/"episode-proof/receipt.json")
    o=load(root/"proof/receipt.json")
    t=load(root/"e12-temporal.json")
    tc=load(root/"temporal-captures/receipt.json")
    require(gc["canonical_readback_unchanged"] is True and gc["business_writes_forwarded"]==0
            and o["canonical_counts_unchanged"] is True and o["modeled_episode_campaign_executed"] is True
            and t["business_execution"] is False and e["observed_recovery_established"] is False,"scope")
    def index(rows):
        return {r["run_id"]:(r["incident_id"],r["scenario_id"],{v["evidence_id"]:v["payload_hash"] for v in r["evidence"]}) for r in rows}
    idx=index(manifest["cases"])
    require(len(idx)==16 and idx==index(g["tickets"])==index(t["workflows"]),"canonical identity")
    by_run={r["run_id"]:r for r in manifest["cases"]}
    by_ticket={r["run_id"]:r for r in g["tickets"]}
    by_workflow={r["run_id"]:r for r in t["workflows"]}
    frames=[]
    def add(app,p,expected,scope,run_ids):
        raw=p.read_bytes()
        require(raw[:8]==bytes.fromhex("89504e470d0a1a0a") and hashlib.sha256(raw).hexdigest()==expected,"image integrity")
        require(raw[12:16]==b"IHDR" and struct.unpack(">II",raw[16:24])==(1920,1080),"desktop frame")
        require(set(run_ids)<=idx.keys(),"frame run identity")
        frames.append({"application":app,"file":p.relative_to(root.parent).as_posix(),"sha256":expected,
                       "viewport":[1920,1080],"scope":scope,"run_ids":sorted(run_ids)})
    for name,digest in sorted(e["captures"].items()):
        # Receipt links the union of episode-related runs, not an individual frame.
        add("GAMMA",root/"episode-proof"/name,digest,"MODELED_EPISODE",[])
    for name,digest in sorted(o["captures"].items()):
        add("Prometheus" if name.startswith("prometheus-") else "Grafana",root/"proof"/name,digest,
            "AGGREGATE_RUNTIME_TELEMETRY",[])
    add("GLPI",glpi/"e12-capture/glpi-queue.png",gc["captures"]["glpi-queue.png"],"NATIVE_QUEUE",gc["visible_queue_runs"])
    selected={}
    for c in manifest["cases"]: selected.setdefault(c["family"],c["run_id"])
    require(len(selected)==7,"domain coverage")
    for family,rid in sorted(selected.items()):
        # GLPI chooses the first case per family from the canonical ticket receipt.
        first=next(r["run_id"] for r in g["tickets"] if r["family"]==family)
        require(first==rid,"same representative")
        name="glpi-"+family+".png"
        add("GLPI",glpi/"e12-capture"/name,gc["captures"][name],"NATIVE_CASE_DETAIL",[rid])
        w=by_workflow[rid]
        p=root/"temporal-captures"/family
        r=load(p/"receipt.json")
        require(r["workflow_id"]==w["workflow_id"] and r["temporal_run_id"]==w["temporal_run_id"]
                and r["business_execution"] is False,"Temporal frame binding")
        add("Temporal",p/"temporal-history.png",r["capture_sha256"],"NATIVE_AUDIT_HISTORY",[rid])
    require(len(frames)==len({r["sha256"] for r in frames})==22,"distinct capture inventory")
    cases=[{"run_id":rid,"incident_id":c["incident_id"],"scenario_id":c["scenario_id"],"family":c["family"],
            "ticket_id":by_ticket[rid]["ticket_id"],"workflow_id":by_workflow[rid]["workflow_id"],"evidence":c["evidence"]}
           for rid,c in sorted(by_run.items())]
    with out.open("x") as f:
        json.dump({"classification":"V3_E12_SAME_LAB_DEMO_CAPTURE_INDEX","result":"PASS","source_sha":source,
            "workflow_run_id":os.environ["GITHUB_RUN_ID"],"cases":cases,"frames":frames,
            "episode_related_runs":e["canonical_related_runs"],"modeled_only":True,"business_execution":False,
            "production_authorized":False,"visual_review_performed":False},f,sort_keys=True,indent=2)

if __name__=="__main__": main(*(Path(x) for x in sys.argv[1:]))
