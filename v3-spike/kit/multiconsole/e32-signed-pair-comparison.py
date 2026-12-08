"""Compare two original signed E32 receipts without live action or replay."""
import argparse, importlib, json
from pathlib import Path
from zipfile import ZipFile

NEG="sha256:470436d25d0ae351f9f8c5c845b956b2f0854e56d84f03f28a3e8fb6c01fc536"
POS="sha256:f6e50563d7d1f71c34cdbc7b15871c04b7d745c4dc3378bb1fa4c8cfd7e04861"

def compare(negative, positive):
    n=importlib.import_module("e32-negative-demo-projection").project(negative,NEG)
    p=importlib.import_module("e32-positive-demo-projection").project(positive,POS)
    def require(ok,message):
        if not ok: raise ValueError(message)
    require(n["source_sha"]==p["source_sha"] and n["producer_run"]==p["producer_run"],"different signed product")
    cold=[]
    for path in (negative,positive):
        with ZipFile(path) as z:
            cold.append(json.loads(z.read("receiver-proof/receipt.json")))
    a,b=cold
    for key in ("source_sha","producer_run","producer_daemon","bom_sha256","archive_sha256"):
        require(a[key]==b[key],"different signed identity: "+key)
    require(len({a["producer_daemon"],a["receiver_daemon"],b["receiver_daemon"]})==3,"independent daemons")
    nc,pc=n["case"],p["case"]
    for key in ("run_id","incident_id","temporal_run_id"):
        require(nc[key]!=pc[key],"reused execution identity: "+key)
    require(nc["resource"]==pc["resource"] and nc["incident_type"]==pc["incident_type"],"different incident family or resource")
    require(nc["probe_successes"]=={"baseline":5,"incident":0,"after":0} and pc["probe_successes"]=={"baseline":5,"incident":0,"after":5},"physical contrast")
    require(nc["core_status"]=="BLOCKED" and pc["core_status"]=="RESOLVED","terminal contrast")
    require(not set(x["evidence_id"] for x in nc["original_signals"].values()) & set(x["evidence_id"] for x in pc["original_signals"].values()),"reused evidence identity")
    return {"classification":"V3_E32_SIGNED_PAIR_HISTORICAL_COMPARISON_ONLY","result":"PASS","source_sha":n["source_sha"],"producer_run":n["producer_run"],"bom_sha256":a["bom_sha256"],"content_tar_sha256":a["archive_sha256"],"independent_receiver_daemons":[a["receiver_daemon"],b["receiver_daemon"]],"negative":n,"positive":p,"historical_only":True,"live_runtime_bound":False,"production_authorized":False,"root_cause_established":False}

if __name__=="__main__":
    x=argparse.ArgumentParser()
    for arg in ("negative","positive","output"): x.add_argument(arg,type=Path)
    a=x.parse_args()
    with a.output.open("x") as f: json.dump(compare(a.negative,a.positive),f,sort_keys=True,indent=2);f.write("\n")
