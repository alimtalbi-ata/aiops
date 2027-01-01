"""Real, reversible S3, Redis, PostgreSQL, gateway and API capacity incidents on the disposable active OCI fixture.

No AIOps Worker action, no host/production execution. The CI test owner changes
only the replica count of an exact digest-bound test service and restores it
in finally. Publish the measured observation after restoration, then read it
from the actual Core/Evidence/Twin and GAMMA.
"""
import argparse
from copy import deepcopy
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
import re
from pathlib import Path
import sys
import subprocess
import threading
import time
from uuid import uuid4
from urllib.error import HTTPError, URLError
from http.client import RemoteDisconnected
from urllib.request import build_opener, ProxyHandler, Request

import demo_addon as a
import demo_addon_runtime as runtime

ROOT = a.ROOT
sys.path[:0] = [str(ROOT / "v3-spike/qa"), str(ROOT / "v3-spike/vertical"), str(ROOT / "app")]
from novashop_lab import collect, records, topology_impact, NoRedirect
from core_ingest import create_and_persist, read_ingestion_evidence
from core_read import read_run
from ingestion_demo import ingest
from lab_context import dynamic_context


PROFILES = {
    "s3": {"scenario":"NOVASHOP_S3_DOWN","name":"novashop_s3","root":"NODE-CI-NOVASHOP-S3","nodes":4,
           "targets":["IMAGES","TEXTS","VIDEOS"]},
    "redis": {"scenario":"NOVASHOP_REDIS_DOWN","name":"novashop_redis","root":"NODE-CI-NOVASHOP-REDIS","nodes":2,
              "targets":["CATALOG"]},
    "postgres": {"scenario":"NOVASHOP_POSTGRES_DOWN","name":"novashop_postgres","root":"NODE-CI-NOVASHOP-POSTGRES","nodes":3,
                 "targets":["CATALOG","ORDERS"]},
    "nginx": {"scenario":"NOVASHOP_GATEWAY_DOWN","name":"novashop_nginx","root":"NODE-CI-NOVASHOP-NGINX","nodes":6,
              "targets":["CATALOG","ORDERS","IMAGES","TEXTS","VIDEOS"]},
    "api": {"scenario":"NOVASHOP_API_LOSS","name":"novashop_api","root":"NODE-CI-NOVASHOP-API","nodes":6,
            "targets":["CATALOG","ORDERS","IMAGES","TEXTS","VIDEOS"]},
    "s3_latency": {"scenario":"NOVASHOP_S3_LATENCY","name":"novashop_s3","root":"NODE-CI-NOVASHOP-S3","nodes":4,
                   "targets":["IMAGES","TEXTS","VIDEOS"]},
    "api_load": {"scenario":"NOVASHOP_HIGH_LOAD","name":"novashop_api","root":"NODE-CI-NOVASHOP-API","nodes":6,
                 "targets":["CATALOG","ORDERS","IMAGES","TEXTS","VIDEOS"]},
}


def service(profile="s3"):
    row, = json.loads(runtime.docker("service", "inspect", PROFILES[profile]["name"]))
    return row


def verify_service(row, ref, count, baseline=None, profile="s3"):
    spec = row["Spec"]
    cs = spec["TaskTemplate"]["ContainerSpec"]
    a.require(isinstance(row["ID"],str) and re.fullmatch(r"[a-z0-9]{25}",row["ID"])
              and type(count) is int and count in {"nginx":(0,2),"api":(1,2)}.get(profile,(0,1)) and type(spec["Mode"]["Replicated"]["Replicas"]) is int
              and spec["Name"] == PROFILES[profile]["name"] and spec["Labels"]["com.docker.stack.namespace"] == "novashop"
              and cs["Image"] == ref and spec["Mode"]["Replicated"]["Replicas"] == count
              and (profile in ("redis","nginx","api") or any(m["Type"] == "volume" and (m["Source"],m["Target"]) ==
                   {"s3":("novashop_s3data","/data"),"postgres":("novashop_pgdata","/var/lib/postgresql/data")}[profile]
                   for m in cs.get("Mounts",[]))),
              "foreign incident fixture")
    if baseline is not None:
        expected = deepcopy(baseline["Spec"])
        expected["Mode"]["Replicated"]["Replicas"] = count
        a.require(row["ID"] == baseline["ID"] and spec == expected, "service identity/spec changed")


def measure(out, source, profile="s3"):
    a.require(profile in PROFILES,"unknown incident profile")
    if profile == "redis":
        return measure_redis(out, source)
    if profile == "postgres":
        return measure_postgres(out, source)
    if profile == "nginx":
        return measure_gateway(out, source)
    if profile == "api":
        return measure_api(out,source)
    if profile == "s3_latency":
        return measure_s3_latency(out,source)
    if profile == "api_load":
        return measure_api_load(out,source)
    runtime.guard(source)
    receipt=json.loads((out/"prepare.json").read_text())
    runtime.check_render(out,source,receipt)
    start=json.loads((out/"runtime.json").read_text())
    a.require(start["result"]=="PASS" and start["source_sha"]==source and start["active"]==receipt["active"],
              "runtime receipt mismatch")
    runtime.tasks(receipt["images"])
    from novashop_s3_campaign import wait_state, wait_media
    from novashop_redis_campaign import order, catalog_probe
    ref=receipt["images"]["s3"]["reference"]
    base=service()
    verify_service(base,ref,1)
    before=wait_media(200)
    healthy_before=wait_state("NOVASHOP_S3_DOWN",False)
    key=str(uuid4())
    first=order(key)["body"]
    # Recheck the identity immediately before the single allowed mutation.
    verify_service(service(),ref,1,base)
    try:
        runtime.docker("service","scale","--detach=true",base["ID"]+"=0")
        verify_service(service(),ref,0,base)
        observation=wait_state("NOVASHOP_S3_DOWN",True)
        down=wait_media(503)
        catalog=catalog_probe()
        during=order(key,first)
        verify_service(service(),ref,0,base)
    finally:
        current=service()
        count=current["Spec"]["Mode"]["Replicated"]["Replicas"]
        a.require(count in (0,1),"unexpected replica count")
        verify_service(current,ref,count,base)
        if count==0:
            runtime.docker("service","scale","--detach=true",base["ID"]+"=1")
    healthy_after=wait_state("NOVASHOP_S3_DOWN",False)
    after=wait_media(200)
    replay=order(key,first)
    verify_service(service(),ref,1,base)
    deadline=time.monotonic()+120
    while True:
        try:
            runtime.tasks(receipt["images"])
            break
        except (ValueError, KeyError, subprocess.CalledProcessError):
            if time.monotonic()>=deadline: raise
            time.sleep(2)
    a.require([(m["key"],m["sha256"]) for m in before]==[(m["key"],m["sha256"]) for m in after],
              "media bytes changed")
    runtime.write(out/"s3-observation.json",{"before":healthy_before,"after":healthy_after,"source_sha":source,"active":receipt["active"],"observation":observation,
        "down_http":[m["status"] for m in down],"media_before":before,"media_after":after,
        "catalog_http":catalog["status"],"order_during_http":during["status"],"order_after_http":replay["status"],
        "production_authorized":False,"action_owner":"DISPOSABLE_CI_FIXTURE","worker_executions":0})


def measure_redis(out, source):
    runtime.guard(source)
    receipt=json.loads((out/"prepare.json").read_text())
    runtime.check_render(out,source,receipt)
    start=json.loads((out/"runtime.json").read_text())
    a.require(start["result"]=="PASS" and start["source_sha"]==source and start["active"]==receipt["active"],
              "runtime receipt mismatch")
    runtime.tasks(receipt["images"])
    from novashop_redis_campaign import wait_dependency, order, catalog_probe
    ref=receipt["images"]["redis"]["reference"]
    base=service("redis")
    verify_service(base,ref,1,profile="redis")
    before=wait_dependency(False,9090)
    key1,key2=str(uuid4()),str(uuid4())
    first=order(key1)["body"]
    verify_service(service("redis"),ref,1,base,"redis")
    try:
        runtime.docker("service","scale","--detach=true",base["ID"]+"=0")
        verify_service(service("redis"),ref,0,base,"redis")
        observation=wait_dependency(True,9090)
        catalog=catalog_probe()
        created=order(key2)
        replay=order(key1,first)
        verify_service(service("redis"),ref,0,base,"redis")
    finally:
        current=service("redis")
        count=current["Spec"]["Mode"]["Replicated"]["Replicas"]
        a.require(count in (0,1),"unexpected replica count")
        verify_service(current,ref,count,base,"redis")
        if count==0:
            runtime.docker("service","scale","--detach=true",base["ID"]+"=1")
    after=wait_dependency(False,9090)
    after_catalog=catalog_probe()
    restored=order(key2,created["body"])
    verify_service(service("redis"),ref,1,base,"redis")
    deadline=time.monotonic()+120
    while True:
        try:
            runtime.tasks(receipt["images"])
            break
        except (ValueError, KeyError, subprocess.CalledProcessError):
            if time.monotonic()>=deadline: raise
            time.sleep(2)
    runtime.write(out/"redis-observation.json",{"source_sha":source,"active":receipt["active"],
        "observation":observation,"before":before,"after":after,"catalog_http":catalog["status"],
        "catalog_after_http":after_catalog["status"],"order_during_http":created["status"],
        "order_replay_http":replay["status"],"order_after_http":restored["status"],
        "production_authorized":False,"action_owner":"DISPOSABLE_CI_FIXTURE","worker_executions":0})


def postgres_state(triggered, timeout=150):
    """Wait for a fresh database observation; cache and object storage stay up."""
    deadline=time.monotonic()+timeout
    while time.monotonic()<deadline:
        try:
            row=collect("NOVASHOP_POSTGRES_DOWN")
            if (row["triggered"] is triggered
                and all(collect(s)["triggered"] is False for s in ("NOVASHOP_REDIS_DOWN","NOVASHOP_S3_DOWN"))):
                return row
        except (ValueError,OSError,KeyError):
            pass
        time.sleep(2)
    raise RuntimeError("PostgreSQL dependency state not observed")


def unavailable(path, key=None, timeout=75):
    """Require the actual API dependency error, not a proxy timeout."""
    a.require((path,key is None) in (("/api/catalog",True),("/api/orders",False)),"invalid unavailable probe")
    detail={"/api/catalog":"Catalogue indisponible",
            "/api/orders":"Commande temporairement indisponible; réessayez avec la même clé"}[path]
    req=Request("http://127.0.0.1:8080"+path,
                data=None if key is None else b'{"items":[{"id":1,"qty":1}]}',
                headers={"Content-Type":"application/json",**({"Idempotency-Key":key} if key else {})})
    end=time.monotonic()+timeout
    while time.monotonic()<end:
        try:
            with build_opener(ProxyHandler({}),NoRedirect()).open(req,timeout=10) as response:
                # A warm catalogue is allowed; a committed order during outage is not.
                a.require(path=="/api/catalog" and response.status==200,"unexpected successful order during database outage")
        except HTTPError as error:
            with error:
                if error.code==503:
                    raw=error.read(65537)
                    try: payload=json.loads(raw)
                    except (ValueError,UnicodeError): payload={}
                    if len(raw)<=65536 and payload=={"detail":detail} and error.headers.get("X-Instance"):
                        return {"status":503,"detail":detail}
                a.require(error.code in (502,503,504),"unexpected business error")
        time.sleep(2)
    raise RuntimeError("database-specific business response not observed: "+path)


def measure_postgres(out, source):
    runtime.guard(source)
    receipt=json.loads((out/"prepare.json").read_text())
    runtime.check_render(out,source,receipt)
    start=json.loads((out/"runtime.json").read_text())
    a.require(start["result"]=="PASS" and start["source_sha"]==source and start["active"]==receipt["active"],
              "runtime receipt mismatch")
    runtime.tasks(receipt["images"])
    from novashop_redis_campaign import order, catalog_probe
    from novashop_s3_campaign import wait_media
    ref=receipt["images"]["postgres"]["reference"]
    base=service("postgres")
    verify_service(base,ref,1,profile="postgres")
    before=postgres_state(False)
    key1,key2=str(uuid4()),str(uuid4())
    first=order(key1)["body"]
    catalogue=catalog_probe()
    media_before=wait_media(200)
    verify_service(service("postgres"),ref,1,base,"postgres")
    try:
        runtime.docker("service","scale","--detach=true",base["ID"]+"=0")
        verify_service(service("postgres"),ref,0,base,"postgres")
        observation=postgres_state(True)
        # Cache TTL is 45 seconds. Poll until the catalogue really needs the DB.
        rejected=unavailable("/api/orders",key2)
        replay_blocked=unavailable("/api/orders",key1)
        catalog_down=unavailable("/api/catalog")
        media_during=wait_media(200)
        postgres_state(True)
        verify_service(service("postgres"),ref,0,base,"postgres")
    finally:
        current=service("postgres")
        count=current["Spec"]["Mode"]["Replicated"]["Replicas"]
        verify_service(current,ref,count,base,"postgres")
        if count==0:
            runtime.docker("service","scale","--detach=true",base["ID"]+"=1")
    after=postgres_state(False)
    # Nginx can briefly retain the failed upstream state after DB recovery.
    deadline=time.monotonic()+60
    while True:
        try:
            catalog_after=catalog_probe()
            break
        except (ValueError,OSError):
            if time.monotonic()>=deadline: raise
            time.sleep(2)
    replay=order(key1,first)
    created=order(key2)
    again=order(key2,created["body"])
    media_after=wait_media(200)
    verify_service(service("postgres"),ref,1,base,"postgres")
    deadline=time.monotonic()+120
    while True:
        try:
            runtime.tasks(receipt["images"])
            break
        except (ValueError,KeyError,subprocess.CalledProcessError):
            if time.monotonic()>=deadline: raise
            time.sleep(2)
    report={"source_sha":source,"active":receipt["active"],"observation":observation,"before":before,"after":after,
        "catalog_http":catalogue["status"],"catalog_during":catalog_down,"catalog_after_http":catalog_after["status"],
        "order_during":rejected,"replay_during":replay_blocked,"order_after_http":replay["status"],
        "new_order_after_http":created["status"],"new_replay_after_http":again["status"],
        "prior_order_id":first["id"],"restored_order_id":replay["body"]["id"],
        "new_order_id":created["body"]["id"],"new_replay_id":again["body"]["id"],
        "media_before":media_before,"media_during":media_during,"media_after":media_after,
        "production_authorized":False,"action_owner":"DISPOSABLE_CI_FIXTURE","worker_executions":0}
    archive_inputs(report,receipt,source,"postgres")
    runtime.write(out/"postgres-observation.json",report)


GATEWAY_PATHS=("/api/catalog","/api/orders","/api/media/products/1/image.png",
               "/api/media/products/1/description.txt","/api/media/products/1/demo.mp4")
GATEWAY_UPSTREAMS={"NOVASHOP_API_LOSS":("api",2,"replicas"),
    "NOVASHOP_POSTGRES_DOWN":("postgres",1,"boolean"),"NOVASHOP_REDIS_DOWN":("redis",1,"boolean"),
    "NOVASHOP_S3_DOWN":("s3",1,"boolean")}
TRANSPORT_ERRORS=(ConnectionError,TimeoutError,RemoteDisconnected)


def gateway_state(triggered, timeout=150):
    """Observe gateway separately from the independently scraped API/dependencies."""
    deadline=time.monotonic()+timeout
    while time.monotonic()<deadline:
        try:
            row=collect("NOVASHOP_GATEWAY_DOWN")
            upstreams={scenario:collect(scenario) for scenario in GATEWAY_UPSTREAMS}
            if row["triggered"] is triggered and all(
                    v["triggered"] is False and v["value"]==GATEWAY_UPSTREAMS[k][1]
                    for k,v in upstreams.items()):
                return row,upstreams
        except (ValueError,OSError,KeyError):
            pass
        time.sleep(2)
    raise RuntimeError("gateway state with healthy upstreams not observed")


def gateway_probe(path, key=None):
    """Bounded loopback probe; never count a backend application error as gateway loss."""
    a.require(path in GATEWAY_PATHS and (key is not None)==(path=="/api/orders"),"foreign gateway probe")
    req=Request("http://127.0.0.1:8080"+path,
                data=None if key is None else b'{"items":[{"id":1,"qty":1}]}',
                headers={"Content-Type":"application/json",**({"Idempotency-Key":key} if key else {})})
    try:
        with build_opener(ProxyHandler({}),NoRedirect()).open(req,timeout=5) as response:
            a.require(response.status==200,"unexpected gateway success status")
            return {"status":200,"transport":None}
    except HTTPError as error:
        with error:
            a.require(error.code in (502,503,504) and not error.headers.get("X-Instance")
                      and error.headers.get("Content-Type","").lower().startswith("text/html"),
                      "unexpected application response during gateway outage")
            return {"status":error.code,"transport":None}
    except URLError as error:
        if not isinstance(error.reason,TRANSPORT_ERRORS): raise
        return {"status":None,"transport":"TIMEOUT" if isinstance(error.reason,TimeoutError) else "CONNECTION"}
    except TRANSPORT_ERRORS as error:
        return {"status":None,"transport":"TIMEOUT" if isinstance(error,TimeoutError) else "CONNECTION"}


def gateway_unavailable(key,timeout=90):
    end=time.monotonic()+timeout
    while time.monotonic()<end:
        results={path:gateway_probe(path,key if path=="/api/orders" else None) for path in GATEWAY_PATHS}
        if all(r["status"]!=200 for r in results.values()):
            return results
        time.sleep(2)
    raise RuntimeError("public endpoints still reachable during gateway outage")


def verify_gateway_upstreams(phases, snapshots, expected=GATEWAY_UPSTREAMS):
    a.require(set(phases)=={"before","during","after"},"incomplete gateway upstream phases")
    for stage,rows in phases.items():
        a.require(set(rows)==set(expected),"incomplete gateway upstream evidence")
        for scenario,row in rows.items():
            resource,value,unit=expected[scenario]
            a.require(row["scenario_id"]==scenario and row["resource"]=="novashop-"+resource
                and row["classification"]=="PROMETHEUS_LAB_OBSERVATION" and row["production_authorized"] is False
                and row["triggered"] is False and type(row["value"]) in (int,float) and row["value"]==row["threshold"]==value
                and row["unit"]==unit and row["comparison"]=="lt"
                and type(row["observed_at"]) is int and 0<=row["observed_at"]-row["oldest_sample_at"]<=20
                and abs(row["observed_at"]-snapshots[stage]["observed_at"])<=20,"invalid gateway upstream observation")


def measure_gateway(out,source):
    runtime.guard(source)
    receipt=json.loads((out/"prepare.json").read_text())
    runtime.check_render(out,source,receipt)
    start=json.loads((out/"runtime.json").read_text())
    a.require(start["result"]=="PASS" and start["source_sha"]==source and start["active"]==receipt["active"],
              "runtime receipt mismatch")
    runtime.tasks(receipt["images"])
    from novashop_redis_campaign import order,catalog_probe
    from novashop_s3_campaign import wait_media
    ref=receipt["images"]["nginx"]["reference"]
    base=service("nginx")
    verify_service(base,ref,2,profile="nginx")
    before,up_before=gateway_state(False)
    key1,key2=str(uuid4()),str(uuid4())
    first=order(key1)["body"]
    catalogue=catalog_probe()
    media_before=wait_media(200)
    verify_service(service("nginx"),ref,2,base,"nginx")
    try:
        runtime.docker("service","scale","--detach=true",base["ID"]+"=0")
        verify_service(service("nginx"),ref,0,base,"nginx")
        gateway_state(True)
        down=gateway_unavailable(key1)
        observation,up_during=gateway_state(True)
        verify_service(service("nginx"),ref,0,base,"nginx")
    finally:
        current=service("nginx")
        count=current["Spec"]["Mode"]["Replicated"]["Replicas"]
        verify_service(current,ref,count,base,"nginx")
        if count==0:
            runtime.docker("service","scale","--detach=true",base["ID"]+"=2")
    after,up_after=gateway_state(False)
    deadline=time.monotonic()+120
    while True:
        try:
            runtime.tasks(receipt["images"])
            catalog_after=catalog_probe()
            break
        except (ValueError,KeyError,OSError,subprocess.CalledProcessError):
            if time.monotonic()>=deadline: raise
            time.sleep(2)
    replay=order(key1,first)
    created=order(key2)
    again=order(key2,created["body"])
    media_after=wait_media(200)
    verify_service(service("nginx"),ref,2,base,"nginx")
    report={"source_sha":source,"active":receipt["active"],"before":before,"observation":observation,"after":after,
        "upstreams":{"before":up_before,"during":up_during,"after":up_after},"gateway_down":down,
        "catalog_http":catalogue["status"],"catalog_after_http":catalog_after["status"],
        "order_after_http":replay["status"],"new_order_after_http":created["status"],"new_replay_after_http":again["status"],
        "prior_order_id":first["id"],"restored_order_id":replay["body"]["id"],
        "new_order_id":created["body"]["id"],"new_replay_id":again["body"]["id"],
        "media_before":media_before,"media_after":media_after,
        "production_authorized":False,"action_owner":"DISPOSABLE_CI_FIXTURE","worker_executions":0}
    archive_inputs(report,receipt,source,"nginx")
    runtime.write(out/"nginx-observation.json",report)


API_DEPENDENCIES={k:v for k,v in GATEWAY_UPSTREAMS.items() if k!="NOVASHOP_API_LOSS"}
API_DEPENDENCIES["NOVASHOP_GATEWAY_DOWN"]=("nginx",1,"boolean")


def api_task_ids(expected,count,service_id):
    """Match actual running task and container identity, not only desired replicas."""
    ids=runtime.docker("service","ps","--no-trunc","--filter","desired-state=running","--format","{{.ID}}","novashop_api").splitlines()
    a.require(len(ids)==count and len(set(ids))==count and all(re.fullmatch(r"[a-z0-9]{25}",i) for i in ids),
              "unexpected API task count or identity")
    rows=json.loads(runtime.docker("inspect","--type","task",*ids))
    a.require({row["ID"] for row in rows}==set(ids) and len(rows)==count,"ambiguous API task inspection")
    for row in rows:
        a.require(row["ServiceID"]==service_id and row["Status"]["State"]=="running","foreign or inactive API task")
        container,=json.loads(runtime.docker("inspect","--type","container",row["Status"]["ContainerStatus"]["ContainerID"]))
        a.require(container["State"]["Running"] is True and container["Image"]==expected["engine_image_id"]
            and container["Config"]["Image"]==expected["reference"]
            and container["Config"]["Labels"].get("com.docker.swarm.service.name")=="novashop_api",
            "running API image identity mismatch")
    return sorted(ids)


def api_state(count, expected, base,timeout=180):
    deadline=time.monotonic()+timeout
    while time.monotonic()<deadline:
        try:
            verify_service(service("api"),expected["reference"],count,base,"api")
            ids=api_task_ids(expected,count,base["ID"])
            row=collect("NOVASHOP_API_LOSS")
            deps={scenario:collect(scenario) for scenario in API_DEPENDENCIES}
            if row["value"]==count and all(v["triggered"] is False for v in deps.values()):
                return row,deps,ids
        except (ValueError,OSError,KeyError,subprocess.CalledProcessError):
            pass
        time.sleep(2)
    raise RuntimeError("API replica state or independent dependency health not observed")


def measure_api(out,source):
    runtime.guard(source)
    receipt=json.loads((out/"prepare.json").read_text())
    runtime.check_render(out,source,receipt)
    start=json.loads((out/"runtime.json").read_text())
    a.require(start["result"]=="PASS" and start["source_sha"]==source and start["active"]==receipt["active"],
              "runtime receipt mismatch")
    runtime.tasks(receipt["images"])
    from novashop_redis_campaign import order,catalog_probe
    from novashop_s3_campaign import wait_media
    expected=receipt["images"]["api"]
    ref=expected["reference"]
    base=service("api")
    verify_service(base,ref,2,profile="api")
    before,dep_before,ids_before=api_state(2,expected,base)
    key1,key2=str(uuid4()),str(uuid4())
    first=order(key1)["body"]
    catalogue=catalog_probe()
    media_before=wait_media(200)
    verify_service(service("api"),ref,2,base,"api")
    try:
        runtime.docker("service","scale","--detach=true",base["ID"]+"=1")
        verify_service(service("api"),ref,1,base,"api")
        api_state(1,expected,base)
        # Allow DNS convergence, but require every business route to respond again
        # while the service still has exactly one running task.
        deadline=time.monotonic()+90
        while True:
            try:
                catalog_during=catalog_probe()
                media_during=wait_media(200,timeout=15)
                break
            except (ValueError,OSError,RuntimeError):
                if time.monotonic()>=deadline: raise
                time.sleep(2)
        replay_during=order(key1,first)
        created=order(key2)
        observation,dep_during,ids_during=api_state(1,expected,base)
        a.require(set(ids_during)<set(ids_before),"original API survivor not established")
        verify_service(service("api"),ref,1,base,"api")
    finally:
        current=service("api")
        count=current["Spec"]["Mode"]["Replicated"]["Replicas"]
        verify_service(current,ref,count,base,"api")
        if count==1:
            runtime.docker("service","scale","--detach=true",base["ID"]+"=2")
    after,dep_after,ids_after=api_state(2,expected,base)
    runtime.tasks(receipt["images"])
    catalog_after=catalog_probe()
    replay=order(key1,first)
    again=order(key2,created["body"])
    media_after=wait_media(200)
    verify_service(service("api"),ref,2,base,"api")
    report={"source_sha":source,"active":receipt["active"],"before":before,"observation":observation,"after":after,
        "upstreams":{"before":dep_before,"during":dep_during,"after":dep_after},
        "task_ids":{"before":ids_before,"during":ids_during,"after":ids_after},
        "catalog_http":catalogue["status"],"catalog_during_http":catalog_during["status"],"catalog_after_http":catalog_after["status"],
        "order_during_http":created["status"],"order_replay_during_http":replay_during["status"],
        "order_after_http":replay["status"],"new_replay_after_http":again["status"],
        "prior_order_id":first["id"],"restored_order_id":replay["body"]["id"],
        "new_order_id":created["body"]["id"],"new_replay_id":again["body"]["id"],
        "media_before":media_before,"media_during":media_during,"media_after":media_after,
        "production_authorized":False,"action_owner":"DISPOSABLE_CI_FIXTURE","worker_executions":0}
    archive_inputs(report,receipt,source,"api")
    runtime.write(out/"api-observation.json",report)


S3_DIRECT="http://s3:8333"
S3_DELAYED="http://s3-latency:8333"
LATENCY_DEPENDENCIES={**GATEWAY_UPSTREAMS,"NOVASHOP_GATEWAY_DOWN":("nginx",1,"boolean")}


def env_map(spec):
    rows=spec["TaskTemplate"]["ContainerSpec"]["Env"]
    pairs=[row.split("=",1) for row in rows]
    a.require(all(len(p)==2 and p[0] for p in pairs),"invalid environment")
    result=dict(pairs)
    a.require(len(result)==len(rows),"ambiguous environment")
    return result


def verify_endpoint(row,base,ref,endpoint):
    """Only the fixed S3 endpoint may differ from the original API service specification."""
    a.require(endpoint in (S3_DIRECT,S3_DELAYED),"foreign S3 destination")
    verify_service(row,ref,2,profile="api")
    expected=deepcopy(base["Spec"])
    actual=deepcopy(row["Spec"])
    baseline_env=env_map(expected)
    current_env=env_map(actual)
    a.require(baseline_env.get("S3_ENDPOINT")==S3_DIRECT and current_env==dict(baseline_env,S3_ENDPOINT=endpoint)
              and row["ID"]==base["ID"],"foreign S3 endpoint configuration")
    del expected["TaskTemplate"]["ContainerSpec"]["Env"]
    del actual["TaskTemplate"]["ContainerSpec"]["Env"]
    a.require(actual==expected,"foreign API specification")


def verify_latency_proxy(ref):
    row,=json.loads(runtime.docker("service","inspect","novashop_s3-latency"))
    spec=row["Spec"]
    cs=spec["TaskTemplate"]["ContainerSpec"]
    a.require(spec["Name"]=="novashop_s3-latency" and spec["Labels"]["com.docker.stack.namespace"]=="novashop"
              and spec["Mode"]["Replicated"]["Replicas"]==1 and cs["Image"]==ref
              and cs.get("Command")==["python"] and cs.get("Args")==["/app/s3_latency_proxy.py"]
              and not row.get("Endpoint",{}).get("Ports"),"foreign S3 latency proxy")


def update_endpoint(base,ref,previous,target):
    a.require((previous,target) in ((S3_DIRECT,S3_DELAYED),(S3_DELAYED,S3_DIRECT)),"invalid S3 endpoint transition")
    verify_endpoint(service("api"),base,ref,previous)
    runtime.docker("service","update","--detach=false","--env-add","S3_ENDPOINT="+target,base["ID"],timeout=240)
    verify_endpoint(service("api"),base,ref,target)


def latency_state(triggered,expected,base,endpoint,timeout=150):
    deadline=time.monotonic()+timeout
    while time.monotonic()<deadline:
        try:
            verify_endpoint(service("api"),base,expected["reference"],endpoint)
            ids=api_task_ids(expected,2,base["ID"])
            row=collect("NOVASHOP_S3_LATENCY")
            deps={scenario:collect(scenario) for scenario in LATENCY_DEPENDENCIES}
            if row["triggered"] is triggered and all(
                    v["triggered"] is False and v["value"]==LATENCY_DEPENDENCIES[k][1] for k,v in deps.items()):
                return row,deps,ids
        except (ValueError,OSError,KeyError,subprocess.CalledProcessError):
            pass
        time.sleep(2)
    raise RuntimeError("S3 latency state and independent health not observed")


def measure_s3_latency(out,source):
    runtime.guard(source)
    receipt=json.loads((out/"prepare.json").read_text())
    runtime.check_render(out,source,receipt)
    start=json.loads((out/"runtime.json").read_text())
    a.require(start["result"]=="PASS" and start["source_sha"]==source and start["active"]==receipt["active"],
              "runtime receipt mismatch")
    runtime.tasks(receipt["images"])
    from novashop_redis_campaign import order,catalog_probe
    from novashop_s3_campaign import wait_media
    expected=receipt["images"]["api"]
    ref=expected["reference"]
    base=service("api")
    verify_endpoint(base,base,ref,S3_DIRECT)
    verify_latency_proxy(ref)
    before,dep_before,ids_before=latency_state(False,expected,base,S3_DIRECT)
    key1,key2=str(uuid4()),str(uuid4())
    first=order(key1)["body"]
    catalogue=catalog_probe()
    media_before=wait_media(200)
    try:
        update_endpoint(base,ref,S3_DIRECT,S3_DELAYED)
        latency_state(True,expected,base,S3_DELAYED)
        media_during=wait_media(200)
        catalog_during=catalog_probe()
        replay_during=order(key1,first)
        created=order(key2)
        observation,dep_during,ids_during=latency_state(True,expected,base,S3_DELAYED)
        verify_latency_proxy(ref)
    finally:
        current=service("api")
        endpoint=env_map(current["Spec"]).get("S3_ENDPOINT")
        verify_endpoint(current,base,ref,endpoint)
        if endpoint==S3_DELAYED:
            update_endpoint(base,ref,S3_DELAYED,S3_DIRECT)
    after,dep_after,ids_after=latency_state(False,expected,base,S3_DIRECT)
    runtime.tasks(receipt["images"])
    media_after=wait_media(200)
    catalog_after=catalog_probe()
    replay=order(key1,first)
    again=order(key2,created["body"])
    verify_endpoint(service("api"),base,ref,S3_DIRECT)
    report={"source_sha":source,"active":receipt["active"],"before":before,"observation":observation,"after":after,
        "upstreams":{"before":dep_before,"during":dep_during,"after":dep_after},
        "task_ids":{"before":ids_before,"during":ids_during,"after":ids_after},
        "endpoints":{"before":S3_DIRECT,"during":S3_DELAYED,"after":S3_DIRECT},
        "catalog_http":catalogue["status"],"catalog_during_http":catalog_during["status"],"catalog_after_http":catalog_after["status"],
        "order_during_http":created["status"],"order_replay_during_http":replay_during["status"],
        "order_after_http":replay["status"],"new_replay_after_http":again["status"],
        "prior_order_id":first["id"],"restored_order_id":replay["body"]["id"],
        "new_order_id":created["body"]["id"],"new_replay_id":again["body"]["id"],
        "media_before":media_before,"media_during":media_during,"media_after":media_after,
        "production_authorized":False,"action_owner":"DISPOSABLE_CI_FIXTURE","worker_executions":0}
    archive_inputs(report,receipt,source,"s3_latency")
    runtime.write(out/"s3_latency-observation.json",report)


def verify_latency_archive(report):
    snapshots={"before":report["before"],"during":report["observation"],"after":report["after"]}
    verify_gateway_upstreams(report["upstreams"],snapshots,LATENCY_DEPENDENCIES)
    a.require(report["endpoints"]=={"before":S3_DIRECT,"during":S3_DELAYED,"after":S3_DIRECT},"S3 endpoint restoration mismatch")
    ids=report["task_ids"]
    a.require(set(ids)==set(snapshots) and all(len(ids[stage])==len(set(ids[stage]))==2 and
        all(isinstance(t,str) and re.fullmatch(r"[a-z0-9]{25}",t) for t in ids[stage]) for stage in ids)
        and not set(ids["before"])&set(ids["during"]) and not set(ids["after"])&set(ids["during"])
        and not set(ids["before"])&set(ids["after"]),"S3 endpoint rollout task identity mismatch")
    for stage,row in snapshots.items():
        a.require(row["scenario_id"]=="NOVASHOP_S3_LATENCY" and row["resource"]=="novashop-s3"
            and row["classification"]=="PROMETHEUS_LAB_OBSERVATION" and row["production_authorized"] is False
            and row["triggered"] is (stage=="during") and row["unit"]=="seconds" and row["comparison"]=="gt"
            and row["threshold"]==0.5 and type(row["value"]) in (int,float) and 0<=row["value"]<10
            and (row["value"]>0.5)==(stage=="during")
            and type(row["observed_at"]) is int and 0<=row["observed_at"]-row["oldest_sample_at"]<=20,
            "invalid S3 latency phase")
    a.require(snapshots["before"]["observed_at"]<=snapshots["during"]["observed_at"]<=snapshots["after"]["observed_at"],
              "S3 latency phase chronology mismatch")
    a.require(report["catalog_during_http"]==report["catalog_after_http"]==report["order_replay_during_http"]
        ==report["order_after_http"]==report["new_replay_after_http"]==200 and report["order_during_http"]==201
        and report["prior_order_id"]==report["restored_order_id"] and report["new_order_id"]==report["new_replay_id"]!=report["prior_order_id"]
        and all(isinstance(x,str) and re.fullmatch(r"[a-f0-9-]{36}",x) for x in (report["prior_order_id"],report["new_order_id"])),
        "incomplete S3 latency business continuity")
    media=[{m["key"]:m for m in report[stage]} for stage in ("media_before","media_during","media_after")]
    a.require(all(len(report[stage])==3 for stage in ("media_before","media_during","media_after"))
        and all(set(rows)=={p.removeprefix("/api/media/") for p in GATEWAY_PATHS[2:]} for rows in media),
        "incomplete S3 latency media routes")
    for key in media[0]:
        before,during,after=(rows[key] for rows in media)
        a.require(all(m["status"]==200 and type(m["latency_ms"]) in (int,float) and 0<=m["latency_ms"]<10000
            and isinstance(m["sha256"],str) and re.fullmatch(r"[a-f0-9]{64}",m["sha256"]) for m in (before,during,after))
            and before["sha256"]==during["sha256"]==after["sha256"]
            and during["latency_ms"]>=650 and during["latency_ms"]-max(before["latency_ms"],after["latency_ms"])>=300,
            "S3 media latency or integrity not established")


LOAD_WORKERS=12
LOAD_RATE=60
LOAD_SECONDS=90
LOAD_MAX_REQUESTS=LOAD_RATE*LOAD_SECONDS


def catalogue_load(stop,started,deadline,index):
    """Fixed-rate, bounded, read-only catalogue traffic to the disposable loopback gateway."""
    from novashop_redis_campaign import catalog_probe
    count=good=0
    interval=LOAD_WORKERS/LOAD_RATE
    next_at=started+index/LOAD_RATE
    while count<LOAD_MAX_REQUESTS//LOAD_WORKERS and next_at<deadline and not stop.is_set():
        if stop.wait(max(0,next_at-time.monotonic())) or time.monotonic()>=deadline:
            break
        count+=1
        try:
            if catalog_probe()["status"]==200: good+=1
        except (ValueError,OSError,KeyError):
            pass
        next_at=max(next_at+interval,time.monotonic())
    return {"attempted":count,"succeeded":good}


def load_state(triggered,expected,base,timeout=150):
    deadline=time.monotonic()+timeout
    while time.monotonic()<deadline:
        try:
            verify_service(service("api"),expected["reference"],2,base,"api")
            ids=api_task_ids(expected,2,base["ID"])
            row=collect("NOVASHOP_HIGH_LOAD")
            deps={scenario:collect(scenario) for scenario in LATENCY_DEPENDENCIES}
            if ((row["triggered"] is triggered) and (triggered or row["value"]<=5)
                and all(v["triggered"] is False and v["value"]==LATENCY_DEPENDENCIES[k][1] for k,v in deps.items())):
                return row,deps,ids
        except (ValueError,OSError,KeyError,subprocess.CalledProcessError):
            pass
        time.sleep(2)
    raise RuntimeError("API request rate and independent health not observed")


def measure_api_load(out,source):
    runtime.guard(source)
    receipt=json.loads((out/"prepare.json").read_text())
    runtime.check_render(out,source,receipt)
    start=json.loads((out/"runtime.json").read_text())
    a.require(start["result"]=="PASS" and start["source_sha"]==source and start["active"]==receipt["active"],
              "runtime receipt mismatch")
    runtime.tasks(receipt["images"])
    from novashop_redis_campaign import order,catalog_probe
    from novashop_s3_campaign import wait_media
    expected=receipt["images"]["api"]
    ref=expected["reference"]
    base=service("api")
    verify_endpoint(base,base,ref,S3_DIRECT)
    before,dep_before,ids_before=load_state(False,expected,base)
    key1,key2=str(uuid4()),str(uuid4())
    first=order(key1)["body"]
    catalogue=catalog_probe()
    media_before=wait_media(200)
    stop=threading.Event()
    started=time.monotonic()
    started_wall=time.time()
    deadline=started+LOAD_SECONDS
    with ThreadPoolExecutor(max_workers=LOAD_WORKERS) as pool:
        futures=[pool.submit(catalogue_load,stop,started,deadline,i) for i in range(LOAD_WORKERS)]
        try:
            load_state(True,expected,base,timeout=65)
            a.require(time.monotonic()<deadline,"load window elapsed")
            catalog_during=catalog_probe()
            media_during=wait_media(200,timeout=10)
            replay_during=order(key1,first)
            created=order(key2)
            observation,dep_during,ids_during=load_state(True,expected,base,timeout=15)
            a.require(time.monotonic()<deadline,"business observations outside load window")
            elapsed=round(time.monotonic()-started,3)
            stopped_wall=time.time()
        finally:
            stop.set()
        traffic=[f.result(timeout=10) for f in futures]
    after,dep_after,ids_after=load_state(False,expected,base)
    runtime.tasks(receipt["images"])
    catalog_after=catalog_probe()
    media_after=wait_media(200)
    replay=order(key1,first)
    again=order(key2,created["body"])
    verify_endpoint(service("api"),base,ref,S3_DIRECT)
    report={"source_sha":source,"active":receipt["active"],"before":before,"observation":observation,"after":after,
        "upstreams":{"before":dep_before,"during":dep_during,"after":dep_after},
        "task_ids":{"before":ids_before,"during":ids_during,"after":ids_after},
        "traffic":{"workers":LOAD_WORKERS,"target_rps":LOAD_RATE,"max_seconds":LOAD_SECONDS,
            "elapsed_seconds":elapsed,"started_at":started_wall,"stopped_at":stopped_wall,
            "attempted":sum(x["attempted"] for x in traffic),"succeeded":sum(x["succeeded"] for x in traffic)},
        "catalog_http":catalogue["status"],"catalog_during_http":catalog_during["status"],"catalog_after_http":catalog_after["status"],
        "order_during_http":created["status"],"order_replay_during_http":replay_during["status"],
        "order_after_http":replay["status"],"new_replay_after_http":again["status"],
        "prior_order_id":first["id"],"restored_order_id":replay["body"]["id"],
        "new_order_id":created["body"]["id"],"new_replay_id":again["body"]["id"],
        "media_before":media_before,"media_during":media_during,"media_after":media_after,
        "production_authorized":False,"action_owner":"DISPOSABLE_CI_FIXTURE","worker_executions":0}
    archive_inputs(report,receipt,source,"api_load")
    runtime.write(out/"api_load-observation.json",report)


def verify_load_archive(report):
    snapshots={"before":report["before"],"during":report["observation"],"after":report["after"]}
    verify_gateway_upstreams(report["upstreams"],snapshots,LATENCY_DEPENDENCIES)
    ids=report["task_ids"]
    a.require(set(ids)==set(snapshots) and all(len(ids[stage])==len(set(ids[stage]))==2 and
        all(isinstance(t,str) and re.fullmatch(r"[a-z0-9]{25}",t) for t in ids[stage]) for stage in ids)
        and ids["before"]==ids["during"]==ids["after"],"API load changed task identity")
    for stage,row in snapshots.items():
        a.require(row["scenario_id"]=="NOVASHOP_HIGH_LOAD" and row["resource"]=="novashop-api"
            and row["classification"]=="PROMETHEUS_LAB_OBSERVATION" and row["production_authorized"] is False
            and row["triggered"] is (stage=="during") and row["unit"]=="requests/s" and row["comparison"]=="gt"
            and row["threshold"]==40 and type(row["value"]) in (int,float) and 0<=row["value"]<=80
            and (row["value"]>40 if stage=="during" else row["value"]<=5)
            and type(row["observed_at"]) is int and 0<=row["observed_at"]-row["oldest_sample_at"]<=20,
            "invalid API load phase")
    traffic=report["traffic"]
    a.require(traffic["workers"]==LOAD_WORKERS and traffic["target_rps"]==LOAD_RATE and traffic["max_seconds"]==LOAD_SECONDS
        and type(traffic["attempted"]) is int and type(traffic["succeeded"]) is int
        and 1500<=traffic["succeeded"]<=traffic["attempted"]<=LOAD_MAX_REQUESTS
        and traffic["succeeded"]>=0.99*traffic["attempted"]
        and 20<=traffic["elapsed_seconds"]<=LOAD_SECONDS
        and traffic["succeeded"]/traffic["elapsed_seconds"]>=40
        and traffic["attempted"]<=LOAD_RATE*traffic["elapsed_seconds"]+LOAD_WORKERS
        and abs(traffic["stopped_at"]-traffic["started_at"]-traffic["elapsed_seconds"])<=2
        and snapshots["before"]["observed_at"]<=traffic["started_at"]<=snapshots["during"]["observed_at"]+1
        and snapshots["during"]["observed_at"]<=traffic["stopped_at"]<=snapshots["after"]["observed_at"]+1,
        "incomplete or out-of-bounds API load evidence")
    a.require(report["catalog_during_http"]==report["catalog_after_http"]==report["order_replay_during_http"]
        ==report["order_after_http"]==report["new_replay_after_http"]==200 and report["order_during_http"]==201
        and report["prior_order_id"]==report["restored_order_id"] and report["new_order_id"]==report["new_replay_id"]!=report["prior_order_id"]
        and all(isinstance(x,str) and re.fullmatch(r"[a-f0-9-]{36}",x) for x in (report["prior_order_id"],report["new_order_id"])),
        "incomplete API load business continuity")
    media=[[(m["key"],m["sha256"]) for m in report[stage]] for stage in ("media_before","media_during","media_after")]
    a.require(len(media[0])==3 and {k for k,_ in media[0]}=={p.removeprefix("/api/media/") for p in GATEWAY_PATHS[2:]}
        and all(isinstance(d,str) and re.fullmatch(r"[a-f0-9]{64}",d) for _,d in media[0])
        and media[0]==media[1]==media[2] and all(m["status"]==200 for stage in ("media_before","media_during","media_after") for m in report[stage]),
        "API load media continuity mismatch")


def archive_inputs(report, prepared, source, profile):
    a.require(report["source_sha"]==source and report["active"]==prepared["active"]
              and report["production_authorized"] is False and type(report["worker_executions"]) is int
              and report["worker_executions"]==0 and report["action_owner"]=="DISPOSABLE_CI_FIXTURE"
              and report["observation"]["scenario_id"]==PROFILES[profile]["scenario"]
              and report["catalog_http"]==200,"incomplete measured campaign")
    if profile=="s3":
        a.require(report["down_http"]==[503]*3
                  and report["order_during_http"]==report["order_after_http"]==200
                  and len(report["media_before"])==len(report["media_after"])==3
                  and [(m["key"],m["sha256"]) for m in report["media_before"]]==[(m["key"],m["sha256"]) for m in report["media_after"]],
                  "incomplete S3 evidence")
    elif profile=="redis":
        a.require(report["catalog_after_http"]==200 and report["order_during_http"]==201
                  and report["order_replay_http"]==report["order_after_http"]==200,
                  "incomplete Redis business continuity")
    elif profile=="postgres":
        expected_order={"status":503,"detail":"Commande temporairement indisponible; réessayez avec la même clé"}
        a.require(report["catalog_during"]=={"status":503,"detail":"Catalogue indisponible"}
                  and report["order_during"]==report["replay_during"]==expected_order
                  and report["catalog_after_http"]==report["order_after_http"]==report["new_replay_after_http"]==200
                  and report["new_order_after_http"]==201
                  and report["prior_order_id"]==report["restored_order_id"]
                  and report["new_order_id"]==report["new_replay_id"]!=report["prior_order_id"],
                  "incomplete PostgreSQL business recovery")
        ids=[report["prior_order_id"],report["new_order_id"]]
        a.require(all(isinstance(x,str) and re.fullmatch(r"[a-f0-9-]{36}",x) for x in ids),"invalid order identity")
        fingerprints=[[(m["key"],m["sha256"]) for m in report[stage]]
                      for stage in ("media_before","media_during","media_after")]
        a.require(len(fingerprints[0])==3 and len(set(k for k,_ in fingerprints[0]))==3
                  and fingerprints[0]==fingerprints[1]==fingerprints[2]
                  and all(m["status"]==200 for stage in ("media_before","media_during","media_after") for m in report[stage]),
                  "media continuity mismatch")
    elif profile=="nginx":
        verify_gateway_upstreams(report["upstreams"],{"before":report["before"],"during":report["observation"],"after":report["after"]})
        down=report["gateway_down"]
        a.require(set(down)==set(GATEWAY_PATHS) and all(
            set(row)=={"status","transport"} and ((row["status"] in (502,503,504) and row["transport"] is None)
                or (row["status"] is None and row["transport"] in ("CONNECTION","TIMEOUT")))
            for row in down.values()),"incomplete public outage evidence")
        a.require(report["catalog_after_http"]==report["order_after_http"]==report["new_replay_after_http"]==200
            and report["new_order_after_http"]==201 and report["prior_order_id"]==report["restored_order_id"]
            and report["new_order_id"]==report["new_replay_id"]!=report["prior_order_id"],"incomplete gateway business recovery")
        ids=[report["prior_order_id"],report["new_order_id"]]
        a.require(all(isinstance(x,str) and re.fullmatch(r"[a-f0-9-]{36}",x) for x in ids),"invalid order identity")
        media=[[(m["key"],m["sha256"]) for m in report[stage]] for stage in ("media_before","media_after")]
        a.require(len(media[0])==3 and {k for k,_ in media[0]}=={p.removeprefix("/api/media/") for p in GATEWAY_PATHS[2:]}
            and all(isinstance(d,str) and re.fullmatch(r"[a-f0-9]{64}",d) for _,d in media[0]) and media[0]==media[1]
            and all(m["status"]==200 for stage in ("media_before","media_after") for m in report[stage]),
            "gateway media recovery mismatch")
    elif profile=="api":
        verify_gateway_upstreams(report["upstreams"],{"before":report["before"],"during":report["observation"],"after":report["after"]},API_DEPENDENCIES)
        ids=report["task_ids"]
        a.require(set(ids)=={"before","during","after"} and all(
            len(ids[stage])==len(set(ids[stage]))==count and
            all(isinstance(t,str) and re.fullmatch(r"[a-z0-9]{25}",t) for t in ids[stage])
            for stage,count in (("before",2),("during",1),("after",2)))
            and set(ids["during"])<set(ids["before"]) and set(ids["during"])<set(ids["after"])
            and len(set(ids["after"])-set(ids["before"]))==1,"API task restoration identity mismatch")
        a.require(report["observation"]["value"]==1 and report["observation"]["threshold"]==2
            and report["catalog_during_http"]==report["catalog_after_http"]==report["order_replay_during_http"]
            ==report["order_after_http"]==report["new_replay_after_http"]==200 and report["order_during_http"]==201
            and report["prior_order_id"]==report["restored_order_id"] and report["new_order_id"]==report["new_replay_id"]!=report["prior_order_id"],
            "incomplete API business continuity")
        a.require(all(isinstance(x,str) and re.fullmatch(r"[a-f0-9-]{36}",x) for x in (report["prior_order_id"],report["new_order_id"])),
            "invalid order identity")
        media=[[(m["key"],m["sha256"]) for m in report[stage]] for stage in ("media_before","media_during","media_after")]
        a.require(len(media[0])==3 and {k for k,_ in media[0]}=={p.removeprefix("/api/media/") for p in GATEWAY_PATHS[2:]}
            and all(isinstance(d,str) and re.fullmatch(r"[a-f0-9]{64}",d) for _,d in media[0])
            and media[0]==media[1]==media[2] and all(m["status"]==200 for stage in ("media_before","media_during","media_after") for m in report[stage]),
            "API media continuity mismatch")
    elif profile=="s3_latency":
        verify_latency_archive(report)
    else:
        verify_load_archive(report)
    if profile not in ("s3","s3_latency","api_load"):
        for stage in ("before","after"):
            row=report[stage]
            a.require(row["scenario_id"]==PROFILES[profile]["scenario"] and row["resource"]=="novashop-"+profile
                      and row["classification"]=="PROMETHEUS_LAB_OBSERVATION"
                      and row["production_authorized"] is False and row["triggered"] is False
                      and row["value"]==row["threshold"]==(2 if profile=="api" else 1) and row["unit"]==("replicas" if profile=="api" else "boolean") and row["comparison"]=="lt"
                      and 0<=row["observed_at"]-row["oldest_sample_at"]<=20,"invalid healthy phase")
        a.require(report["before"]["observed_at"]<=report["observation"]["observed_at"]<=report["after"]["observed_at"],
                  "phase chronology mismatch")
    return records(report["observation"])


def filename(profile, stage):
    a.require(profile in PROFILES and stage in ("publish","readback"),"invalid receipt identity")
    return ("incident-" if profile=="s3" else profile+"-incident-")+stage+".json"


def recovery_phases(report,profile):
    phases=[]
    for stage in ("before","observation","after"):
        row=report[stage]
        at=row["observed_at"]
        a.require(type(at) is int and at>0,"invalid observation time")
        # Replay the existing metric contract with archived samples, without network I/O.
        samples=iter((row["value"],row["oldest_sample_at"]))
        expected=collect(PROFILES[profile]["scenario"],reader=lambda *_:next(samples),clock=lambda:at)
        a.require(row==expected and row["production_authorized"] is False
                  and row["triggered"] is (stage=="observation")
                  and (not phases or at>phases[-1]["observed_at"]),"invalid recovery sequence")
        phases.append({key:row[key] for key in ("observed_at","oldest_sample_at","value")})
    return phases


def incident_smoke(report,profile):
    """Project only business probes recorded during the fault, after archive_inputs."""
    if profile=="nginx":
        def result(path):
            probe=report["gateway_down"][path]
            return probe["status"] if probe["status"] is not None else probe["transport"]
        catalog,replay=result("/api/catalog"),result("/api/orders")
    elif profile=="postgres":
        catalog,replay=report["catalog_during"]["status"],report["replay_during"]["status"]
    elif profile in ("redis","s3"):
        catalog=report["catalog_http"]
        replay=report["order_replay_http" if profile=="redis" else "order_during_http"]
    else:
        a.require(profile in PROFILES,"unknown smoke profile")
        catalog,replay=report["catalog_during_http"],report["order_replay_during_http"]
    return {"catalog":catalog,"order_replay":replay}


def recovery(out,source):
    runtime.guard(source)
    prepared=json.loads((out/"prepare.json").read_text())
    a.require(prepared["source_sha"]==source and prepared["production_authorized"] is False,"foreign installation")
    runs=[]
    for profile in PROFILES:
        raw=(out/(profile+"-observation.json")).read_bytes()
        report=json.loads(raw)
        archive_inputs(report,prepared,source,profile)
        read=json.loads((out/filename(profile,"readback")).read_text())
        observed=read["observation"]
        evidence,=read["evidence"]
        fields=("scenario_id","unit","threshold","comparison","value","observed_at","oldest_sample_at")
        a.require(read==json.loads((out/filename(profile,"publish")).read_text())
                  and read["source_sha"]==source and read["archive_sha256"]==hashlib.sha256(raw).hexdigest()
                  and read["operational_decision"]=="DENY" and read["production_authorized"] is False
                  and type(read["worker_executions"]) is int and read["worker_executions"]==0
                  and all(observed[k]==report["observation"][k] for k in fields)
                  and all(observed[k]==evidence[k] for k in ("evidence_id","payload_hash"))
                  and report["order_after_http"]==200,"recovery evidence mismatch")
        runs.append({"run_id":read["run"]["run_id"],"archive_sha256":read["archive_sha256"],
                     **{k:observed[k] for k in (*fields[:4],"evidence_id","payload_hash")},
                     "incident_smoke":incident_smoke(report,profile),
                     "phases":recovery_phases(report,profile),"order_after_http":report["order_after_http"]})
    for key in ("run_id","evidence_id","scenario_id"):
        a.require(len({r[key] for r in runs})==len(PROFILES),"duplicate recovery identity")
    runtime.write(out/"novashop-recovery.json",{"schema":"novashop.recovery.v1","source_sha":source,
        "active":prepared["active"],"runs":runs,"operational_decision":"DENY",
        "worker_executions":0,"production_authorized":False})


def publish(out,source,readback=False,profile="s3"):
    a.require(profile in PROFILES,"unknown incident profile")
    runtime.guard(source)
    path=out/(profile+"-observation.json")
    raw=path.read_bytes()
    report=json.loads(raw)
    prepared=json.loads((out/"prepare.json").read_text())
    batch=archive_inputs(report,prepared,source,profile)
    incident,=ingest(batch)["incidents"]
    from novashop_twin_campaign import port
    cp,ep,tp=port("core",810),port("evidence",812),port("twin",811)
    token=os.environ["V3_LAB_TOKEN"]
    archive=hashlib.sha256(raw).hexdigest()
    if readback:
        prior=json.loads((out/filename(profile,"publish")).read_text())
        a.require(prior["source_sha"]==source and prior["archive_sha256"]==archive,"foreign receipt")
        run,refs=prior["run"],prior["evidence"]
    else:
        created=create_and_persist(batch,cp,token,ep)
        run,refs=created["core"]["run"],created["stored_evidence"]
    core=read_run(cp,token,run["run_id"])
    a.require(core["run"]==run and core["policy"]=="DENY","foreign run")
    observed=read_ingestion_evidence(ep,run,incident,refs)
    _,details=dynamic_context(cp,token,run["run_id"],tp,ep,"NODE-CI-ROOT",multiasset=True,allow_novashop=True)
    a.require(details["novashop_observation"]["value"]==report["observation"]["value"]
              and details["root"]==topology_impact(PROFILES[profile]["scenario"])["twin_root"],"measurement binding mismatch")
    result={"source_sha":source,"archive_sha256":archive,"run":run,"evidence":sorted(observed,key=lambda e:e["evidence_id"]),
            "affected":sorted(details["affected"],key=lambda e:e["node_id"]),
            "observation":details["novashop_observation"],"production_authorized":False,
            "operational_decision":"DENY","worker_executions":0}
    if readback: a.require(result==prior,"persisted readback changed")
    runtime.write(out/filename(profile,"readback" if readback else "publish"),result)


def browser(out,source,profile="s3"):
    a.require(profile in PROFILES,"unknown incident profile")
    runtime.guard(source)
    from http_demo import server
    from playwright.sync_api import sync_playwright,expect
    report=json.loads((out/filename(profile,"readback")).read_text())
    a.require(report["source_sha"]==source and report["production_authorized"] is False,"foreign readback")
    from novashop_twin_campaign import port
    cp,ep,tp=port("core",810),port("evidence",812),port("twin",811)
    rid=report["run"]["run_id"]
    writes=[]
    with server(core_config=(cp,os.environ["V3_LAB_TOKEN"],"unused"),context_config=(tp,ep,"NODE-CI-ROOT","INC-CI-CONTEXT")) as gamma:
        thread=threading.Thread(target=gamma.serve_forever,daemon=True);thread.start()
        try:
            with sync_playwright() as p:
                b=p.chromium.launch(headless=True)
                page=b.new_page(viewport={"width":1600,"height":1000},device_scale_factor=1)
                page.on("request",lambda req:writes.append(req.method) if req.method not in ("GET","HEAD") else None)
                page.goto("http://127.0.0.1:%s/"%gamma.server_port)
                page.locator("#overview-persisted-refresh").click()
                expect(page.locator("#overview-persisted option[value='"+rid+"']")).to_have_count(1,timeout=15000)
                page.locator("#overview-persisted").select_option(rid)
                page.locator("#overview-persisted-open").click()
                expect(page.locator("#overview-status")).to_have_text("Contexte du dossier vérifié · DENY",timeout=15000)
                expect(page.locator("#overview-identity")).to_contain_text(rid)
                expect(page.locator("#overview-evidence-count")).to_have_text("1")
                expect(page.locator("#overview-impact-count")).to_have_text(str(PROFILES[profile]["nodes"]))
                panel=page.locator("#gx-novashop-measurement")
                expect(panel).to_contain_text(PROFILES[profile]["scenario"])
                if profile=="s3_latency":
                    expect(panel).to_contain_text("seuil 0.5 seconds")
                    expect(page.locator("#gx-novashop-latency")).to_contain_text(str(int(report["observation"]["value"]*1000+0.5))+" ms · seuil 500 ms")
                elif profile=="api_load":
                    expect(panel).to_contain_text("seuil 40 requests/s")
                    expect(page.locator("#gx-novashop-load")).to_contain_text("seuil 40 req/s")
                else:
                    expect(panel).to_contain_text("Valeur 1 replicas" if profile=="api" else "Valeur 0 boolean")
                expect(panel).to_contain_text("Périmètre potentiel : "+{"s3":"Images, Descriptions, Vidéos","redis":"Catalogue","postgres":"Catalogue, Commandes","nginx":"Catalogue, Commandes, Images, Descriptions, Vidéos","api":"Catalogue, Commandes, Images, Descriptions, Vidéos","s3_latency":"Images, Descriptions, Vidéos","api_load":"Catalogue, Commandes, Images, Descriptions, Vidéos"}[profile])
                expect(panel).to_contain_text(report["evidence"][0]["evidence_id"])
                if profile=="api":
                    capacity=page.locator("#gx-novashop-replicas")
                    expect(capacity).to_contain_text("1 / 2 réplicas disponibles lors de la mesure")
                    expect(capacity.locator('[data-replica="available"]')).to_have_count(1)
                    expect(capacity.locator('[data-replica="missing"]')).to_have_count(1)
                if profile in ("postgres","nginx","api","api_load"):
                    expect(page.locator("#overview-impact")).to_contain_text("ORDERS")
                else:
                    expect(page.locator("#overview-impact")).not_to_contain_text("ORDERS")
                expect(panel).to_contain_text("Vérification conseillée")
                file=panel.locator("#gx-novashop-recovery-file")
                proof=out/"novashop-recovery.json"
                invalid=json.loads(proof.read_text())
                selected=next(r for r in invalid["runs"] if r["run_id"]==rid)
                selected["phases"][2]["value"]=selected["phases"][1]["value"]
                file.set_input_files({"name":proof.name,"mimeType":"application/json","buffer":json.dumps(invalid).encode()})
                expect(panel).to_contain_text("Rapport incompatible")
                file.set_input_files(str(proof))
                expect(panel).to_contain_text("Commande relue · HTTP 200")
                expect(panel.locator("[data-recovery-phase]")).to_have_count(3)
                expect(panel.locator("#gx-novashop-replay")).to_contain_text("Smoke pendant l’incident")
                expect(panel.locator("#gx-novashop-replay")).to_contain_text("Contrôle SRE proposé")
                library=page.locator("#gx-played")
                library.locator(":scope > summary").click()
                library.locator("input").set_input_files(str(proof))
                expect(library.locator("option")).to_have_count(len(PROFILES))
                library.locator("select").select_option(PROFILES[profile]["scenario"])
                expect(library.locator("article")).to_contain_text(rid)
                library.get_by_text("Vérifier dans Core",exact=True).click()
                expect(library).to_contain_text("Observation de l’incident concordante",timeout=15000)
                expect(page.locator("#overview-identity")).to_contain_text(rid)
                expect(panel.locator("#gx-novashop-replay")).to_contain_text(report["evidence"][0]["evidence_id"])
                library.locator(":scope > summary").click()
                panel.scroll_into_view_if_needed()
                dest=out/("gamma-"+profile+"-measured.png")
                page.screenshot(path=str(dest),animations="disabled")
                for other_profile in {"s3":(),"redis":("s3",),"postgres":("s3","redis"),"nginx":("s3","redis","postgres"),"api":("s3","redis","postgres","nginx"),"s3_latency":("s3","redis","postgres","nginx","api"),"api_load":("s3","redis","postgres","nginx","api","s3_latency")}[profile]:
                    other=json.loads((out/filename(other_profile,"readback")).read_text())
                    previous=other["run"]["run_id"]
                    a.require(previous!=rid and other["evidence"][0]["evidence_id"]!=report["evidence"][0]["evidence_id"],"duplicate incident identity")
                    page.locator("#overview-persisted").select_option(previous)
                    page.locator("#overview-persisted-open").click()
                    expect(page.locator("#overview-status")).to_have_text("Contexte du dossier vérifié · DENY",timeout=15000)
                    expect(page.locator("#overview-identity")).to_contain_text(previous)
                    expect(page.locator("#gx-novashop-measurement")).to_contain_text(PROFILES[other_profile]["scenario"])
                    expect(page.locator("#gx-novashop-measurement")).not_to_contain_text(report["evidence"][0]["evidence_id"])
                    expect(page.locator("[data-recovery-phase]")).to_have_count(0)
                    if profile=="api": expect(page.locator("#gx-novashop-replicas")).to_have_count(0)
                    if profile=="s3_latency": expect(page.locator("#gx-novashop-latency")).to_have_count(0)
                    if profile=="api_load": expect(page.locator("#gx-novashop-load")).to_have_count(0)
                    page.locator("#overview-persisted").select_option(rid)
                    page.locator("#overview-persisted-open").click()
                    expect(page.locator("#overview-status")).to_have_text("Contexte du dossier vérifié · DENY",timeout=15000)
                    expect(page.locator("#gx-novashop-measurement")).to_contain_text(PROFILES[profile]["scenario"])
                    expect(page.locator("#gx-novashop-measurement")).not_to_contain_text(other["evidence"][0]["evidence_id"])
                b.close()
        finally: gamma.shutdown();thread.join(5)
    a.require(not writes,"mutating browser request")
    runtime.write(out/("gamma-incident.json" if profile=="s3" else "gamma-"+profile+"-incident.json"),{"source_sha":source,"run_id":rid,"result":"PASS",
        "capture_sha256":hashlib.sha256(dest.read_bytes()).hexdigest(),"mutating_requests":0,
        "recovery_report_verified":True,"selection_isolation_verified":profile!="s3",
        "production_authorized":False,"operational_decision":"DENY"})


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("command",choices=["measure","publish","readback","browser","recovery"])
    p.add_argument("out",type=Path);p.add_argument("source")
    p.add_argument("--profile",choices=sorted(PROFILES),default="s3")
    args=p.parse_args()
    if args.command=="measure": measure(args.out,args.source,args.profile)
    elif args.command=="recovery": recovery(args.out,args.source)
    elif args.command=="browser": browser(args.out,args.source,args.profile)
    else: publish(args.out,args.source,args.command=="readback",args.profile)
