"""Publish historical measured S3 observations through the existing Core/Evidence
and read the optional canonical Twin topology. Never grant a live action.
Run only in the disposable source LAB, on receipts from this CI campaign.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import subprocess

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"vertical"))
from novashop_lab import records, topology_impact, verify_topology
from core_ingest import create_and_persist, read_ingestion_evidence
from core_read import read_run
from ingestion_demo import ingest
from lab_context import get

def port(name,internal):
    signed=os.environ.get("V3_NOVASHOP_SIGNED_COMPOSE")
    if signed is None:
        cmd=["docker","compose","-f","v3-spike/kit/compose.poc-source.yml"]
    else:
        expected=Path(os.environ["RUNNER_TEMP"])/"dual-lab/aiops/compose.yml"
        if (os.environ.get("GITHUB_ACTIONS")!="true" or os.environ.get("RUNNER_ENVIRONMENT")!="github-hosted"
                or Path(signed)!=expected or expected.resolve()!=expected.absolute()
                or not expected.is_file() or (name,internal) not in (("core",810),("evidence",812),("twin",811))):
            raise ValueError("foreign signed runtime binding")
        cmd=["docker","compose","-p","aiops-v3-poc","-f",signed]
    raw=subprocess.check_output(cmd+["port",name,str(internal)],text=True,timeout=10).strip()
    if not raw.startswith("127.0.0.1:"): raise ValueError("non-loopback LAB service")
    return int(raw.split(":")[1])

def cases(path,latency_path):
    raw=Path(path).read_bytes()
    if not 0<len(raw)<=1048576: raise ValueError("invalid physical campaign size")
    r=json.loads(raw)
    if (r.get("classification")!="NOVASHOP_S3_PHYSICAL_LAB" or r.get("production_authorized") is not False
        or r.get("aiops_worker_executed") is not False or r.get("aiops_verify_attested") is not False
        or r.get("persistent_objects")!="VERIFIED_SHA256"): raise ValueError("not a completed physical LAB campaign")
    if [m["status"] for m in r["during"]["media"]]!=[503]*3 or r["missing"]["image"]["status"]!=404:
        raise ValueError("physical media observations missing")
    if r["during"]["order"]["status"]!=201 or not r["after"]["replay_during"]["body"]["replayed"]:
        raise ValueError("business continuity proof missing")
    if [m["sha256"] for m in r["before"]["media"]]!=[m["sha256"] for m in r["after"]["media"]]:
        raise ValueError("object persistence mismatch")
    if r["before"]["proof"]["sha256"]!=r["after"]["proof"]["sha256"]:
        raise ValueError("object witness mismatch")
    result=[]
    for phase,scenario in (("during","NOVASHOP_S3_DOWN"),("missing","NOVASHOP_S3_MEDIA_MISSING")):
        row=r[phase]["observation"]
        if row["scenario_id"]!=scenario: raise ValueError("unexpected historical scenario")
        batch=records(row)
        incident=ingest(batch)["incidents"][0]
        if incident!=r[phase]["correlation"]: raise ValueError("archived correlation mismatch")
        result.append((row,batch,incident))
    latency_raw=Path(latency_path).read_bytes()
    if not 0<len(latency_raw)<=1048576: raise ValueError("invalid latency archive size")
    l=json.loads(latency_raw)
    if (l.get("classification")!="NOVASHOP_S3_NETWORK_LATENCY_LAB"
        or l.get("injected_network_delay_ms")!=800
        or l.get("production_authorized") is not False
        or l.get("aiops_worker_executed") is not False
        or l.get("aiops_verify_attested") is not False):
        raise ValueError("not a completed latency campaign")
    for phase in ("before","during","after"):
        obs=l[phase]["s3_latency"]
        media=l[phase]["media"]
        if (obs["scenario_id"]!="NOVASHOP_S3_LATENCY"
            or obs["triggered"] is not (phase=="during")
            or obs["unit"]!="seconds" or obs["threshold"]!=0.5
            or not (obs["value"]>0.5 if phase=="during" else 0<=obs["value"]<=0.5)
            or len(media)!=3 or [m["status"] for m in media]!=[200]*3
            or [(m["key"],m["sha256"]) for m in media]!=[(m["key"],m["sha256"]) for m in l["before"]["media"]]):
            raise ValueError("latency phase evidence mismatch")
        if phase!="before":
            health=l[phase]["s3_health"]
            if (health["scenario_id"]!="NOVASHOP_S3_DOWN" or health["triggered"] is not False or health["value"]!=1):
                raise ValueError("storage unavailable during latency campaign")
            replay=l[phase]["replay"]
            original=l["before"]["order"]
            if (replay["status"]!=200 or replay["body"]["replayed"] is not True
                or replay["body"]["id"]!=original["id"]
                or replay["body"]["total_cents"]!=original["total_cents"]):
                raise ValueError("latency campaign order persistence mismatch")
    if min(m["latency_ms"] for m in l["during"]["media"])<650:
        raise ValueError("network degradation not measured")
    row=l["during"]["s3_latency"]
    batch=records(row)
    incident=ingest(batch)["incidents"][0]
    if incident!=l["during"]["correlation"]: raise ValueError("latency correlation mismatch")
    result.append((row,batch,incident))
    return {"s3":hashlib.sha256(raw).hexdigest(),"s3_latency":hashlib.sha256(latency_raw).hexdigest()},result

def readback(args):
    token=os.environ["V3_LAB_TOKEN"]
    cp,ep,tp=port("core",810),port("evidence",812),port("twin",811)
    archive_sha,inputs=cases(args.campaign,args.latency_campaign)
    graph=verify_topology(get(tp,"/api/twin/graph"))
    previous=None if args.mode=="publish" else json.loads(Path(args.receipt).read_text())
    if previous is not None and (previous["archive_sha256_by_campaign"]!=archive_sha or previous["source_sha"]!=os.environ["GITHUB_SHA"]):
        raise ValueError("foreign campaign receipt")
    results=[]
    for i,(snapshot,batch,incident) in enumerate(inputs):
        link=topology_impact(snapshot["scenario_id"])
        if batch[0]["enterprise"]["asset_id"]!=link["evidence_asset_id"] or incident["resource"]!=link["resource"]:
            raise ValueError("invalid explicit evidence to Twin mapping")
        impact=get(tp,"/api/twin/impact/"+link["twin_root"])
        expected={link["twin_root"]:0,**{n["node_id"]:1 for n in link["potential_capabilities"]}}
        actual={n["node_id"]:n["depth"] for n in impact["affected"]}
        if impact["root"]!=link["twin_root"] or len(actual)!=len(impact["affected"]) or actual!=expected:
            raise ValueError("unexpected physical Twin impact")
        if previous is None:
            receipt=create_and_persist(batch,cp,token,ep)
            run=receipt["core"]["run"]
            refs=receipt["stored_evidence"]
        else:
            old=previous["cases"][i]
            run=old["run"]
            refs=old["evidence"]
        core=read_run(cp,token,run["run_id"])
        if core["run"]!=run or core["policy"]!="DENY": raise ValueError("Core binding mismatch")
        observed=read_ingestion_evidence(ep,run,incident,refs)
        results.append({"observation":snapshot,"impact":link,"run":run,
                        "evidence":sorted(observed,key=lambda x:x["evidence_id"]),"rca":"UNKNOWN","policy":"DENY"})
    if len({x["run"]["run_id"] for x in results})!=3: raise ValueError("three distinct incident runs required")
    return {"classification":"NOVASHOP_HISTORICAL_PHYSICAL_EVIDENCE_AND_MODELED_TWIN",
            "source_sha":os.environ["GITHUB_SHA"],"archive_sha256_by_campaign":archive_sha,"topology":graph,
            "cases":results,"action_authorized":False,"production_authorized":False,
            "live_recovery_attested":False,"aiops_worker_executed":False}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode",choices=("publish","readback"))
    p.add_argument("campaign")
    p.add_argument("--latency-campaign",required=True)
    p.add_argument("--receipt")
    args=p.parse_args()
    if args.mode=="readback" and not args.receipt: p.error("readback requires receipt")
    if os.environ.get("GITHUB_ACTIONS")!="true" or os.environ.get("RUNNER_ENVIRONMENT")!="github-hosted":
        raise ValueError("disposable hosted CI required")
    print(json.dumps(readback(args),indent=2,sort_keys=True))

if __name__=="__main__": main()
