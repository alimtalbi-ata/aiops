"""One real, reversible S3 outage on the disposable active OCI fixture.

No AIOps Worker action, no host/production execution. The CI test owner changes
only the replica count of the exact digest-bound S3 test service and restores it
in finally. Publish the measured observation after restoration, then read it
from the actual Core/Evidence/Twin and GAMMA.
"""
import argparse
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import sys
import subprocess
import threading
import time
from uuid import uuid4

import demo_addon as a
import demo_addon_runtime as runtime

ROOT = a.ROOT
sys.path[:0] = [str(ROOT / "v3-spike/qa"), str(ROOT / "v3-spike/vertical"), str(ROOT / "app")]
from novashop_twin_campaign import port
from novashop_lab import records, topology_impact, verify_topology
from core_ingest import create_and_persist, read_ingestion_evidence
from core_read import read_run
from ingestion_demo import ingest
from lab_context import get, dynamic_context


def service():
    row, = json.loads(runtime.docker("service", "inspect", "novashop_s3"))
    return row


def verify_service(row, ref, count, baseline=None):
    spec = row["Spec"]
    cs = spec["TaskTemplate"]["ContainerSpec"]
    a.require(spec["Name"] == "novashop_s3" and spec["Labels"]["com.docker.stack.namespace"] == "novashop"
              and cs["Image"] == ref and spec["Mode"]["Replicated"]["Replicas"] == count
              and any(m["Type"] == "volume" and m["Source"] == "novashop_s3data" and m["Target"] == "/data" for m in cs["Mounts"]),
              "foreign S3 fixture")
    if baseline is not None:
        expected = deepcopy(baseline["Spec"])
        expected["Mode"]["Replicated"]["Replicas"] = count
        a.require(row["ID"] == baseline["ID"] and spec == expected, "S3 identity/spec changed")


def measure(out, source):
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
    wait_state("NOVASHOP_S3_DOWN",False)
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
    wait_state("NOVASHOP_S3_DOWN",False)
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
    runtime.write(out/"s3-observation.json",{"source_sha":source,"active":receipt["active"],"observation":observation,
        "down_http":[m["status"] for m in down],"media_before":before,"media_after":after,
        "catalog_http":catalog["status"],"order_during_http":during["status"],"order_after_http":replay["status"],
        "production_authorized":False,"action_owner":"DISPOSABLE_CI_FIXTURE","worker_executions":0})


def publish(out,source,readback=False):
    runtime.guard(source)
    path=out/"s3-observation.json"
    raw=path.read_bytes()
    report=json.loads(raw)
    prepared=json.loads((out/"prepare.json").read_text())
    a.require(report["source_sha"]==source and report["active"]==prepared["active"]
              and report["production_authorized"] is False and report["worker_executions"]==0
              and report["observation"]["scenario_id"]=="NOVASHOP_S3_DOWN"
              and report["down_http"]==[503]*3 and report["catalog_http"]==200
              and report["order_during_http"]==report["order_after_http"]==200
              and len(report["media_before"])==len(report["media_after"])==3
              and [(m["key"],m["sha256"]) for m in report["media_before"]]==[(m["key"],m["sha256"]) for m in report["media_after"]],
              "incomplete measured campaign")
    batch=records(report["observation"])
    incident,=ingest(batch)["incidents"]
    cp,ep,tp=port("core",810),port("evidence",812),port("twin",811)
    token=os.environ["V3_LAB_TOKEN"]
    archive=hashlib.sha256(raw).hexdigest()
    if readback:
        prior=json.loads((out/"incident-publish.json").read_text())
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
              and details["root"]==topology_impact("NOVASHOP_S3_DOWN")["twin_root"],"measurement binding mismatch")
    result={"source_sha":source,"archive_sha256":archive,"run":run,"evidence":sorted(observed,key=lambda e:e["evidence_id"]),
            "affected":sorted(details["affected"],key=lambda e:e["node_id"]),
            "observation":details["novashop_observation"],"production_authorized":False,
            "operational_decision":"DENY","worker_executions":0}
    if readback: a.require(result==prior,"persisted readback changed")
    runtime.write(out/("incident-readback.json" if readback else "incident-publish.json"),result)


def browser(out,source):
    runtime.guard(source)
    from http_demo import server
    from playwright.sync_api import sync_playwright,expect
    report=json.loads((out/"incident-readback.json").read_text())
    a.require(report["source_sha"]==source and report["production_authorized"] is False,"foreign readback")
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
                expect(page.locator("#overview-impact-count")).to_have_text("4")
                panel=page.locator("#gx-novashop-measurement")
                expect(panel).to_contain_text("NOVASHOP_S3_DOWN")
                expect(panel).to_contain_text("Valeur 0 boolean")
                expect(panel).to_contain_text(report["evidence"][0]["evidence_id"])
                expect(page.locator("#overview-impact")).not_to_contain_text("ORDERS")
                panel.scroll_into_view_if_needed()
                dest=out/"gamma-s3-measured.png"
                page.screenshot(path=str(dest),animations="disabled")
                b.close()
        finally: gamma.shutdown();thread.join(5)
    a.require(not writes,"mutating browser request")
    runtime.write(out/"gamma-incident.json",{"source_sha":source,"run_id":rid,"result":"PASS",
        "capture_sha256":hashlib.sha256(dest.read_bytes()).hexdigest(),"mutating_requests":0,
        "production_authorized":False,"operational_decision":"DENY"})


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("command",choices=["measure","publish","readback","browser"])
    p.add_argument("out",type=Path);p.add_argument("source")
    args=p.parse_args()
    if args.command=="measure": measure(args.out,args.source)
    elif args.command=="browser": browser(args.out,args.source)
    else: publish(args.out,args.source,args.command=="readback")
