#!/usr/bin/env python3
"""Opt-in mono-host NovaShop Redis outage campaign; external LAB only.

Produces physical observations and business checks, NOT an AIOPS Verify receipt.
No production target, no host socket in a container, no deletion of volumes.
"""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from urllib.request import build_opener, ProxyHandler, Request
from uuid import uuid4

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"vertical"))
from novashop_lab import collect, fresh_records, NoRedirect

SERVICE="novashop_redis"

def docker(*args):
    return subprocess.check_output(["docker",*args],text=True,timeout=15).strip()

def service(name):
    result=json.loads(docker("service","inspect",name))
    if len(result)!=1:
        raise ValueError("ambiguous service")
    row=result[0]
    spec=row["Spec"]
    if spec["Name"]!=name or spec["Labels"].get("com.docker.stack.namespace")!="novashop":
        raise ValueError("foreign service")
    return row

def preflight():
    if os.environ.get("DOCKER_HOST") or os.environ.get("DOCKER_CONTEXT"):
        raise ValueError("explicit Docker endpoint override refused")
    context=docker("context","show")
    endpoints=json.loads(docker("context","inspect",context))[0]["Endpoints"]
    if not endpoints["docker"]["Host"].startswith("unix://"):
        raise ValueError("local Unix Docker context required")
    if docker("info","--format","{{.Swarm.ControlAvailable}}")!="true" or len(docker("node","ls","-q").splitlines())!=1:
        raise ValueError("single-node local Swarm manager required")
    row=service(SERVICE)
    spec=row["Spec"]
    image=spec["TaskTemplate"]["ContainerSpec"]["Image"]
    if image.split("@")[0]!="redis:7.4-alpine" or spec["Mode"]["Replicated"]["Replicas"]!=1:
        raise ValueError("expected NovaShop Redis image and one replica")
    api=service("novashop_api")["Spec"]
    if api["TaskTemplate"]["ContainerSpec"]["Image"].split("@")[0]!="novashop-api:lab":
        raise ValueError("expected NovaShop API image")
    if "LAB_FAULTS=1" not in api["TaskTemplate"]["ContainerSpec"]["Env"]:
        raise ValueError("LAB marker missing")
    if not 2<=api["Mode"]["Replicated"]["Replicas"]<=8:
        raise ValueError("invalid API replica target")
    service("novashop_postgres")
    return row["ID"]

def read_fault_target(service_id):
    """Owner-side read-only snapshot of the exact stopped Redis service.
    No grant: the future Policy loader must obtain this directly from the owner.
    """
    from enterprise_context import digest
    row=service(SERVICE)
    spec=row["Spec"]
    image=spec["TaskTemplate"]["ContainerSpec"]["Image"]
    version=row["Version"]["Index"]
    if (type(version) is not int or version<=0
        or row["ID"]!=service_id or not isinstance(service_id,str)
        or len(service_id)!=25 or not service_id.isalnum()
        or image.split("@")[0]!="redis:7.4-alpine"
        or spec["Mode"]["Replicated"]["Replicas"]!=0):
        raise ValueError("foreign or restored Redis target")
    return {"classification":"NOVASHOP_REDIS_SWARM_TARGET_READONLY",
            "service_id":service_id,"service_name":SERVICE,"stack":"novashop",
            "image":image,"desired_replicas":0,"spec_sha256":digest(spec),"service_version":version,
            "resource":"novashop-redis","twin_root":"NODE-CI-NOVASHOP-REDIS",
            "action_authorized":False,"production_authorized":False}

def scale(service_id,replicas):
    current=service(SERVICE)
    if current["ID"]!=service_id:
        raise ValueError("service identity changed")
    docker("service","scale","--detach=true",service_id+"="+str(replicas))

def request(path,key=None):
    if path not in ("/api/catalog","/api/orders"):
        raise ValueError("unknown business endpoint")
    data=None if key is None else b'{"items":[{"id":1,"qty":1}]}'
    req=Request("http://127.0.0.1:8080"+path,data=data,headers={"Content-Type":"application/json",**({"Idempotency-Key":key} if key else {})})
    start=time.monotonic()
    with build_opener(ProxyHandler({}),NoRedirect()).open(req,timeout=6) as response:
        raw=response.read(65537)
        status=response.status
    if len(raw)>65536:
        raise ValueError("oversized business response")
    return {"status":status,"body":json.loads(raw),"latency_ms":round((time.monotonic()-start)*1000,3)}

def catalog_probe():
    r=request("/api/catalog")
    if r["status"]!=200 or not isinstance(r["body"],list) or not any(p.get("id")==1 for p in r["body"]):
        raise ValueError("business catalog unavailable")
    return r

def order(key,expected=None):
    r=request("/api/orders",key)
    b=r["body"]
    if expected is None:
        if r["status"]!=201 or b.get("replayed") is not False:
            raise ValueError("new order not committed")
    elif r["status"]!=200 or b.get("replayed") is not True or (b.get("id"),b.get("total_cents"))!=(expected["id"],expected["total_cents"]):
        raise ValueError("persistent order replay mismatch")
    if not isinstance(b.get("id"),str) or type(b.get("total_cents")) is not int or b["total_cents"]<=0:
        raise ValueError("invalid order response")
    return r

def wait_dependency(triggered,port,timeout=90):
    end=time.monotonic()+timeout
    last="no sample"
    while time.monotonic()<end:
        try:
            row=collect("NOVASHOP_REDIS_DOWN",port)
            db=collect("NOVASHOP_POSTGRES_DOWN",port)
            if db["triggered"]:
                raise RuntimeError("PostgreSQL unavailable; stop campaign")
            if row["triggered"] is triggered:
                return row
            last="state not yet observed"
        except (ValueError,OSError,KeyError) as error:
            last=str(error)
        time.sleep(2)
    raise RuntimeError("dependency observation timeout: "+last)

def run(args):
    sid=preflight()
    ports=(args.analyst_port,args.critic_port) if args.analyst_port is not None else None
    if ports is not None:
        from model_attestation import SPECS, attest
        manifests=[attest(port,*spec) for port,spec in zip(ports,SPECS)]
    first_key,second_key=str(uuid4()),str(uuid4())
    output={"classification":"NOVASHOP_PHYSICAL_LAB_CAMPAIGN","production_authorized":False,
            "aiops_worker_executed":False,"aiops_verify_attested":False,
            "fault_injector":"EXPLICIT_LAB_OPERATOR","service_id":sid}
    output["before"]={"redis":wait_dependency(False,args.prometheus_port),
                      "catalog":catalog_probe(),"order":order(first_key)}
    first=output["before"]["order"]["body"]
    try:
        scale(sid,0)
        down=wait_dependency(True,args.prometheus_port)
        output["during"]={"redis":down,"catalog":catalog_probe(),"order":order(second_key),
                          "replay_before":order(first_key,first)}
        if args.publish:
            from core_ingest import create_and_persist
            # Business probes can take longer than the observation lifetime.
            # Recheck the dependency and bind publication to a new live sample.
            db=collect("NOVASHOP_POSTGRES_DOWN",args.prometheus_port)
            if db["triggered"]:
                raise RuntimeError("PostgreSQL unavailable; stop publication")
            current=collect("NOVASHOP_REDIS_DOWN",args.prometheus_port)
            output["publication_observation"]=current
            output["publication"]=create_and_persist(fresh_records(current),args.core_port,os.environ["AIOPS_CORE_TOKEN"],args.evidence_port)
            if args.twin_port is not None:
                from novashop_preaction import read_redis_preflight
                # Wait for the next independent scrape, not a second fault injection.
                # Never extend the original observation's freshness deadline.
                deadline=min(time.monotonic()+10,
                             time.monotonic()+max(0,current["oldest_sample_at"]+16-time.time()))
                while time.monotonic()<deadline:
                    sample=collect("NOVASHOP_REDIS_DOWN",args.prometheus_port)
                    if not sample["triggered"]:
                        raise ValueError("Redis recovered before preflight")
                    if sample["oldest_sample_at"]>current["oldest_sample_at"]:
                        break
                    time.sleep(.5)
                else:
                    raise ValueError("new independent scrape unavailable in freshness window")
                target=read_fault_target(sid)
                rid=output["publication"]["core"]["run"]["run_id"]
                live_preflight=read_redis_preflight(
                    args.core_port,os.environ["AIOPS_CORE_TOKEN"],rid,args.twin_port,
                    args.evidence_port,args.prometheus_port)
                if read_fault_target(sid)!=target:
                    raise ValueError("Redis target changed during preflight")
                from novashop_admission_contract import prepare_candidate
                output["preaction_readonly"]=live_preflight
                output["admission_candidate"]=prepare_candidate(live_preflight,target)
                if ports is not None:
                    from ai_invocation_ledger import InvocationLedger
                    from novashop_context import read_context
                    from novashop_revalidation import revalidate_after_delay
                    initial=output["admission_candidate"]
                    ledger=InvocationLedger(args.ledger_root)
                    def canonical(run_id):
                        return read_context(args.core_port,os.environ["AIOPS_CORE_TOKEN"],run_id,
                                            args.twin_port,args.evidence_port)
                    receipt=ledger.execute_novashop_redis(live_preflight,initial,canonical,ports,manifests)
                    output["model_review_ledger"]=receipt
                    output["model_review"]=receipt["assessment"]
                    reviewed_at=receipt["review_completed_at"]
                    deadline=time.monotonic()+10
                    while time.monotonic()<deadline:
                        db_now=collect("NOVASHOP_POSTGRES_DOWN",args.prometheus_port)
                        redis_now=collect("NOVASHOP_REDIS_DOWN",args.prometheus_port)
                        if db_now["triggered"] or not redis_now["triggered"]:
                            raise ValueError("dependency pattern changed after model review")
                        if min(db_now["oldest_sample_at"],redis_now["oldest_sample_at"])>=reviewed_at:
                            break
                        time.sleep(.5)
                    else:
                        raise ValueError("post-review samples unavailable")
                    output["model_review_completed_at"]=reviewed_at
                    output["revalidation"]=revalidate_after_delay(
                        live_preflight,initial,lambda:read_fault_target(sid),
                        args.core_port,os.environ["AIOPS_CORE_TOKEN"],args.twin_port,
                        args.evidence_port,args.prometheus_port)
                    if args.qualify_native_authority:
                        from novashop_native_campaign import qualify_native
                        output["native_authority"]=qualify_native(
                            args.ledger_root,live_preflight,initial,output["revalidation"],
                            ledger,receipt,canonical,lambda:read_fault_target(sid),args.prometheus_port,
                            effect_callbacks=(lambda:service(SERVICE),docker),temporal_port=args.temporal_port)
                        output["aiops_worker_executed"]=True
                    elif args.qualify_policy_component:
                        from novashop_policy_campaign import qualify_component
                        output["policy_component"]=qualify_component(
                            args.ledger_root,live_preflight,initial,output["revalidation"],
                            ledger,receipt,canonical,lambda:read_fault_target(sid),args.prometheus_port,
                            effect_callbacks=(lambda:service(SERVICE),docker) if args.qualify_owner_effect else None,
                            temporal_port=args.temporal_port)
    finally:
        # Never leave the fault active after a normal Python exception.
        # Hard process/host termination still requires operator restoration.
        restored=service(SERVICE)
        if restored["ID"]!=sid: raise ValueError("foreign service during operator cleanup")
        output["operator_restoration_required"]=restored["Spec"]["Mode"]["Replicated"]["Replicas"]!=1
        if output["operator_restoration_required"]:
            scale(sid,1)
    output["after"]={"redis":wait_dependency(False,args.prometheus_port),
                     "catalog":catalog_probe(),"replay_before":order(first_key,first),
                     "replay_during":order(second_key,output["during"]["order"]["body"])}
    output["business_recovery"]="OBSERVED"
    return output

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--execute-lab",action="store_true",required=True)
    p.add_argument("--prometheus-port",type=int,default=9090)
    p.add_argument("--publish",action="store_true")
    p.add_argument("--core-port",type=int)
    p.add_argument("--evidence-port",type=int)
    p.add_argument("--twin-port",type=int,help="qualify read-only preflight during the existing published fault")
    p.add_argument("--analyst-port",type=int)
    p.add_argument("--critic-port",type=int)
    p.add_argument("--ledger-root")
    p.add_argument("--qualify-policy-component",action="store_true")
    p.add_argument("--qualify-native-authority",action="store_true")
    p.add_argument("--qualify-owner-effect",action="store_true")
    p.add_argument("--temporal-port",type=int)
    a=p.parse_args()
    if a.qualify_native_authority and (a.qualify_policy_component or a.qualify_owner_effect or a.temporal_port is None or a.analyst_port is None or os.environ.get("GITHUB_ACTIONS")!="true" or os.environ.get("RUNNER_ENVIRONMENT")!="github-hosted"):
        p.error("native authority requires explicit hosted CI and models, without QA effect mode")
    if a.temporal_port is not None and (not (a.qualify_owner_effect or a.qualify_native_authority) or not 1024<=a.temporal_port<=65535): p.error("Temporal QA requires explicit owner effect and loopback port")
    if a.qualify_owner_effect and not a.qualify_policy_component: p.error("owner effect requires explicit component qualification")
    if a.qualify_policy_component and (a.analyst_port is None or os.environ.get("GITHUB_ACTIONS")!="true" or os.environ.get("RUNNER_ENVIRONMENT")!="github-hosted"):
        p.error("Policy component campaign requires hosted CI and real models")
    if (a.analyst_port is None)!=(a.ledger_root is None): p.error("model review requires a dedicated ledger root")
    if (a.analyst_port is None)!=(a.critic_port is None) or (a.analyst_port is not None and (a.twin_port is None or a.analyst_port==a.critic_port or not all(1024<=p<=65535 for p in (a.analyst_port,a.critic_port)))):
        p.error("two distinct local model ports and Twin publication required")
    if a.publish and (a.core_port is None or a.evidence_port is None or not os.environ.get("AIOPS_CORE_TOKEN")):
        p.error("publish requires LAB ports and AIOPS_CORE_TOKEN")
    if a.twin_port is not None and not a.publish:
        p.error("Twin preflight requires native publication")
    print(json.dumps(run(a),indent=2,sort_keys=True))

if __name__=="__main__":
    main()
