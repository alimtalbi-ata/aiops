"""Physical S3 outage, persistence and missing media on a disposable NovaShop Swarm.
Operator-owned actions only. No AIOPS Worker/Verify attestation.
"""
import argparse
import hashlib
import json
import subprocess
import time
from urllib.error import HTTPError
from urllib.request import build_opener, ProxyHandler, Request
from uuid import uuid4
from novashop_redis_campaign import docker, preflight, service, catalog_probe, order
from novashop_swarm_campaign import wait_healthy
from novashop_lab import collect, records, NoRedirect
from ingestion_demo import ingest
from novashop_s3_preaction import identity, prepare

NAME="novashop_s3"
KEYS=("products/1/image.png","products/1/description.txt","products/1/demo.mp4")
MAX_BYTES=4*1024*1024
opener=build_opener(ProxyHandler({}),NoRedirect())

def checked_service():
    row=service(NAME)
    spec=row["Spec"]
    container=spec["TaskTemplate"]["ContainerSpec"]
    if container["Image"].split("@")[0]!="chrislusf/seaweedfs:4.54":
        raise ValueError("foreign S3 image")
    mounts=container["Mounts"]
    if not any(m["Type"]=="volume" and m["Source"]=="novashop_s3data" and m["Target"]=="/data" for m in mounts):
        raise ValueError("unexpected persistent volume")
    return row

def scale(sid,n):
    if checked_service()["ID"]!=sid: raise ValueError("S3 identity changed")
    docker("service","scale","--detach=true",sid+"="+str(n))

def api_task():
    ids=wait_healthy(2)[0]
    return ids[0]

def exec_media(args,body=None):
    task=api_task()
    cmd=["docker","exec"]
    if body is not None: cmd.append("-i")
    return subprocess.check_output(cmd+[task,"python","/app/media_store.py",*args],input=body,timeout=90)

def probe(key,status=200,byte_range=None):
    request=Request("http://127.0.0.1:8080/api/media/"+key,headers={"Range":byte_range} if byte_range else {})
    t=time.monotonic()
    try:
        response=opener.open(request,timeout=12)
    except HTTPError as error:
        response=error
    with response:
        data=response.read(MAX_BYTES+1)
        if response.status!=status or len(data)>MAX_BYTES:
            raise ValueError(f"{key}: expected HTTP {status}, got {response.status}")
        mime=response.headers.get("Content-Type","")
        if status in (200,206) and not mime.startswith({"png":"image/png","txt":"text/plain","mp4":"video/mp4"}[key.rsplit(".",1)[1]]):
            raise ValueError("invalid media MIME")
        return {"key":key,"status":status,"content_type":mime,"bytes":len(data),
                "sha256":hashlib.sha256(data).hexdigest(),
                "latency_ms":round((time.monotonic()-t)*1000,3),
                "content_range":response.headers.get("Content-Range")},data

def wait_state(scenario,triggered,timeout=150):
    end=time.monotonic()+timeout
    last="no sample"
    while time.monotonic()<end:
        try:
            row=collect(scenario)
            db=collect("NOVASHOP_POSTGRES_DOWN")
            if db["triggered"]: raise RuntimeError("PostgreSQL unavailable; stop S3 test")
            if row["triggered"] is triggered:
                return row
            last="state not observed"
        except (ValueError,OSError,KeyError) as error: last=str(error)
        time.sleep(2)
    raise RuntimeError(scenario+" observation timeout: "+last)

def wait_media(status,timeout=75):
    end=time.monotonic()+timeout
    last="no response"
    while time.monotonic()<end:
        try: return [probe(key,status)[0] for key in KEYS]
        except (OSError,ValueError) as error: last=str(error)
        time.sleep(2)
    raise RuntimeError("media state not converged: "+last)

def correlation(row):
    incident=ingest(records(row))["incidents"][0]
    if incident["resource"]!="novashop-s3" or incident["policy"]!="DENY": raise ValueError("unexpected correlation")
    return incident

def run():
    preflight()
    s=checked_service()
    if s["Spec"]["Mode"]["Replicated"]["Replicas"]!=1: raise ValueError("one S3 replica required")
    sid=s["ID"]
    baseline_identity=identity(s)
    wait_state("NOVASHOP_S3_DOWN",False)
    # Unique text is not part of the seeded media. It proves persistence independently.
    proof_key="products/1/proof-"+uuid4().hex+".txt"
    proof=("NovaShop persistence proof "+uuid4().hex).encode()
    exec_media(["put-stdin",proof_key],proof)
    before=wait_media(200)
    proof_before=probe(proof_key)[0]
    if proof_before["sha256"]!=hashlib.sha256(proof).hexdigest(): raise ValueError("marker write mismatch")
    part,part_data=probe(KEYS[2],206,"bytes=0-31")
    if len(part_data)!=32 or not part["content_range"].startswith("bytes 0-31/") or part_data[4:8]!=b"ftyp":
        raise ValueError("video range failed")
    key=str(uuid4()); original=order(key)["body"]
    key_during=str(uuid4())
    result={"classification":"NOVASHOP_S3_PHYSICAL_LAB","production_authorized":False,
            "aiops_worker_executed":False,"aiops_verify_attested":False,
            "action_owner":"EXPLICIT_DISPOSABLE_CI_OPERATOR","service_id":sid,
            "before":{"media":before,"proof":proof_before,"video_range":part,"order":original}}
    try:
        scale(sid,0)
        down=wait_state("NOVASHOP_S3_DOWN",True)
        result["during"]={"observation":down,"correlation":correlation(down),"catalog":catalog_probe(),
                          "order":order(key_during),"replay":order(key,original),"media":wait_media(503),
                          "catalog_after_media_errors":catalog_probe(),"replay_after_media_errors":order(key,original)}
        # Pre-action check is separate from historical archive and from operator cleanup.
        target_before=identity(checked_service())
        fresh_media=wait_media(503)
        fresh_s3=collect("NOVASHOP_S3_DOWN")
        fresh_pg=collect("NOVASHOP_POSTGRES_DOWN")
        result["preaction"]=prepare(baseline_identity,target_before,fresh_s3,fresh_pg,fresh_media,
                                    identity(checked_service()),now=int(time.time()))
    finally:
        scale(sid,1)
    restored=wait_state("NOVASHOP_S3_DOWN",False)
    after=wait_media(200)
    proof_after=probe(proof_key)[0]
    if [x["sha256"] for x in before]!=[x["sha256"] for x in after] or proof_after["sha256"]!=proof_before["sha256"]:
        raise ValueError("S3 persistence mismatch")
    result["after"]={"observation":restored,"media":after,"proof":proof_after,
                     "replay_before":order(key,original),
                     "replay_during":order(key_during,result["during"]["order"]["body"])}
    # Missing object differs from a storage outage. Restore exact bytes in finally.
    original_image=probe(KEYS[0])[1]
    try:
        exec_media(["delete-fixture",KEYS[0]])
        absent=wait_state("NOVASHOP_S3_MEDIA_MISSING",True)
        healthy=wait_state("NOVASHOP_S3_DOWN",False)
        result["missing"]={"observation":absent,"correlation":correlation(absent),
                           "s3_health":healthy,"image":probe(KEYS[0],404)[0],
                           "description":probe(KEYS[1])[0],"video":probe(KEYS[2])[0],
                           "catalog":catalog_probe()}
    finally:
        # Explicit disposable-fixture cleanup may need longer than normal S3 request latency.
        exec_media(["restore-fixture",KEYS[0]],original_image)
    wait_state("NOVASHOP_S3_MEDIA_MISSING",False)
    recovered_image=probe(KEYS[0])[0]
    if recovered_image["sha256"]!=before[0]["sha256"]: raise ValueError("restored image hash mismatch")
    result["restored_image"]=recovered_image
    result["persistent_objects"]="VERIFIED_SHA256"
    return result

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--execute-lab",action="store_true",required=True)
    p.parse_args()
    print(json.dumps(run(),indent=2,sort_keys=True))
