"""Route NovaShop S3 traffic through a bounded delayed TCP proxy, then restore.
Requires the disposable one-node stack, and a completed normal S3 seed.
"""
import argparse
import json
import subprocess
import sys
from uuid import uuid4
from novashop_redis_campaign import preflight, service, order, catalog_probe
from novashop_swarm_campaign import wait_healthy
from novashop_s3_campaign import wait_state, wait_media, correlation

DIRECT="http://s3:8333"
DELAYED="http://s3-latency:8333"
API="novashop_api"
PROXY="novashop_s3-latency"

def endpoint(row):
    env=row["Spec"]["TaskTemplate"]["ContainerSpec"]["Env"]
    found=[x.split("=",1)[1] for x in env if x.startswith("S3_ENDPOINT=")]
    if len(found)!=1: raise ValueError("ambiguous S3 endpoint")
    return found[0]

def update(sid,expected,target):
    row=service(API)
    if row["ID"]!=sid or endpoint(row)!=expected: raise ValueError("foreign API endpoint or identity")
    subprocess.run(["docker","service","update","--detach=false","--env-add","S3_ENDPOINT="+target,sid],
                   check=True,timeout=240,stdout=sys.stderr,stderr=sys.stderr)
    if service(API)["ID"]!=sid or endpoint(service(API))!=target: raise ValueError("API endpoint update failed")

def run():
    preflight()
    row=service(API)
    sid=row["ID"]
    if endpoint(row)!=DIRECT: raise ValueError("expected direct S3 endpoint")
    proxy=service(PROXY)["Spec"]
    spec=proxy["TaskTemplate"]["ContainerSpec"]
    if spec["Image"].split("@")[0]!="novashop-api:lab" or spec.get("Command")!=["python"] or spec.get("Args")!=["/app/s3_latency_proxy.py"]:
        raise ValueError("foreign latency proxy")
    ids=wait_healthy(2)[0]
    key=str(uuid4()); original=order(key)["body"]
    before={"s3_latency":wait_state("NOVASHOP_S3_LATENCY",False),"media":wait_media(200),"order":original}
    result={"classification":"NOVASHOP_S3_NETWORK_LATENCY_LAB","production_authorized":False,
            "aiops_worker_executed":False,"aiops_verify_attested":False,
            "action_owner":"EXPLICIT_DISPOSABLE_CI_OPERATOR","injected_network_delay_ms":800,"before":before}
    try:
        update(sid,DIRECT,DELAYED)
        delayed_ids=wait_healthy(2,exclude=set(ids))[0]
        observation=wait_state("NOVASHOP_S3_LATENCY",True)
        healthy=wait_state("NOVASHOP_S3_DOWN",False)
        media=wait_media(200)
        if [x["sha256"] for x in media]!=[x["sha256"] for x in before["media"]]:
            raise ValueError("unexpected media change")
        if min(x["latency_ms"] for x in media)<650: raise ValueError("network delay not observed on all three media")
        result["during"]={"containers":delayed_ids,"s3_latency":observation,"s3_health":healthy,
                          "correlation":correlation(observation),"media":media,"catalog":catalog_probe(),"replay":order(key,original)}
    finally:
        current=service(API)
        if current["ID"]!=sid: raise ValueError("API identity changed")
        if endpoint(current)==DELAYED: update(sid,DELAYED,DIRECT)
        elif endpoint(current)!=DIRECT: raise ValueError("unexpected endpoint during restoration")
    wait_healthy(2)
    after=wait_media(200)
    if [x["sha256"] for x in after]!=[x["sha256"] for x in before["media"]]:
        raise ValueError("restored media hash mismatch")
    result["after"]={"s3_latency":wait_state("NOVASHOP_S3_LATENCY",False),"media":after,
                     "s3_health":wait_state("NOVASHOP_S3_DOWN",False),"replay":order(key,original)}
    return result

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--execute-lab",action="store_true",required=True)
    p.parse_args()
    print(json.dumps(run(),indent=2,sort_keys=True))
