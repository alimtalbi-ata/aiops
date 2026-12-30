"""Independent NovaShop OCI candidate on a disposable hosted Swarm.
Reuse the existing single-platform BOM builder. No signed product or offline
distribution claim. Never invoke the tag-bound source remediation adapter here.
"""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import time
from uuid import uuid4

ROOT=Path(__file__).resolve().parents[1]
SOURCE=ROOT/"qa/novashop"
REGISTRY="127.0.0.1:15080"
IMAGES={"nova-api":"novashop-api:lab","nova-nginx":"nginx:1.28-alpine",
        "nova-postgres":"postgres:17-alpine","nova-redis":"redis:7.4-alpine",
        "nova-prometheus":"prom/prometheus:v3.5.0","nova-blackbox":"prom/blackbox-exporter:v0.27.0",
        "nova-s3":"chrislusf/seaweedfs:4.54","nova-grafana":"grafana/grafana:12.1.1"}
SERVICES={"api":("nova-api",2),"nginx":("nova-nginx",2),"postgres":("nova-postgres",1),
          "redis":("nova-redis",1),"prometheus":("nova-prometheus",1),"blackbox":("nova-blackbox",1),
          "s3":("nova-s3",1),"s3-latency":("nova-api",1),"grafana":("nova-grafana",1)}
CONFIGS=("stack.yml","nginx/default.conf","prometheus.yml","blackbox.yml",
         "grafana/datasource.yml","grafana/provider.yml","grafana/dashboard.json")
DIGEST=re.compile(r"sha256:[0-9a-f]{64}")
SHA=re.compile(r"[0-9a-f]{40}")

def require(ok,reason):
    if not ok:raise ValueError(reason)

def guard():
    require(os.getenv("GITHUB_ACTIONS")=="true" and os.getenv("RUNNER_ENVIRONMENT")=="github-hosted"
            and not os.getenv("DOCKER_HOST") and not os.getenv("DOCKER_CONTEXT"),"disposable local hosted runner required")
    endpoint=json.loads(docker("context","inspect",docker("context","show")))[0]["Endpoints"]["docker"]["Host"]
    require(endpoint.startswith("unix://"),"local Docker socket required")

def docker(*args):
    return subprocess.check_output(["docker",*args],text=True,timeout=30).strip()

def write(path,value):
    with path.open("x",encoding="utf-8") as f:json.dump(value,f,indent=2,sort_keys=True);f.write("\n")

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def validate_bom(bom,source):
    require(SHA.fullmatch(source) and type(bom) is dict and set(bom)=={"schema_version","classification","source_sha","production_authorized","images"}
            and type(bom["schema_version"]) is int and bom["schema_version"]==1
            and bom["classification"]=="DISPOSABLE_NOVASHOP_IMAGE_BOM"
            and bom["source_sha"]==source and bom["production_authorized"] is False
            and type(bom["images"]) is dict and set(bom["images"])==set(IMAGES),"invalid NovaShop BOM")
    for name,row in bom["images"].items():
        require(set(row)=={"reference","manifest_digest","config_digest","engine_image_id","os","architecture"}
                and all(isinstance(row[k],str) and DIGEST.fullmatch(row[k]) for k in ("manifest_digest","config_digest","engine_image_id"))
                and row["reference"]==REGISTRY+"/aiops-v3/"+name+"@"+row["manifest_digest"]
                and (row["os"],row["architecture"])==("linux","amd64"),"invalid image identity "+name)
    return bom

def overlay(bom,source):
    validate_bom(bom,source)
    return {"version":"3.8","services":{name:{"image":bom["images"][image]["reference"]} for name,(image,_) in SERVICES.items()}}

def build(out,source):
    guard()
    require(docker("info","--format","{{.Swarm.LocalNodeState}}")=="inactive","fresh daemon required")
    require(docker("ps","-a","--filter","name=novashop-oci-registry","-q")=="","registry already exists")
    require(not out.exists() and SHA.fullmatch(source),"fresh output and source required")
    out.mkdir(mode=0o700,parents=True)
    subprocess.run(["docker","run","-d","--name","novashop-oci-registry","-p","127.0.0.1:15080:5000","registry:2"],check=True,timeout=180)
    from urllib.request import build_opener,ProxyHandler
    opener=build_opener(ProxyHandler({}))
    for _ in range(30):
        try:
            with opener.open("http://"+REGISTRY+"/v2/",timeout=2) as res:
                if res.status==200:break
        except OSError:pass
        time.sleep(1)
    else:raise ValueError("registry not ready")
    subprocess.run(["docker","build","--platform","linux/amd64","-t",IMAGES["nova-api"],str(SOURCE/"app")],check=True,timeout=420)
    for name,tag in IMAGES.items():
        if name!="nova-api":
            subprocess.run(["docker","pull","--platform","linux/amd64",tag],check=True,timeout=240)
        docker("tag",tag,REGISTRY+"/aiops-v3/"+name+":ci")
    spec=importlib.util.spec_from_file_location("poc_image_bom",ROOT/"kit/poc-image-bom.py")
    mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
    require(tuple(IMAGES)==mod.NOVASHOP_IMAGES,"BOM profile diverges")
    mod.create(out,source,mod.NOVASHOP_IMAGES)
    b=json.loads((out/"image-bom.json").read_text())
    write(out/"stack.pinned.json",overlay(b,source))
    for name in CONFIGS:
        target=out/name;target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(SOURCE/name,target)
    write(out/"runtime-support.json",{"classification":"NOVASHOP_PINNED_LAB_SUPPORT",
          "source_sha":source,"image_bom_sha256":sha(out/"image-bom.json"),
          "files":{name:sha(out/name) for name in (*CONFIGS,"stack.pinned.json")},
          "images":8,"services":9,"production_authorized":False,"offline_transport_attested":False})

def task_snapshot(bom):
    from novashop_redis_campaign import service
    require(docker("info","--format","{{.Swarm.ControlAvailable}}")=="true"
            and len(docker("node","ls","-q").splitlines())==1,"single-node manager required")
    names=set(docker("stack","services","novashop","--format","{{.Name}}").splitlines())
    require(names=={"novashop_"+s for s in SERVICES},"unexpected stack inventory")
    result={}
    for name,(image,count) in SERVICES.items():
        expected=bom["images"][image];row=service("novashop_"+name)
        spec=row["Spec"];container=spec["TaskTemplate"]["ContainerSpec"]
        require(spec["Mode"]["Replicated"]["Replicas"]==count and container["Image"]==expected["reference"],"wrong spec image or replicas")
        ids=docker("service","ps","--no-trunc","--filter","desired-state=running","--format","{{.ID}}",row["ID"]).splitlines()
        require(len(ids)==count,"replica count mismatch")
        tasks=json.loads(docker("inspect","--type","task",*ids))
        actual=[]
        for task in tasks:
            require(task["Status"]["State"]=="running","task pending")
            cid=task["Status"]["ContainerStatus"]["ContainerID"]
            cr,=json.loads(docker("inspect","--type","container",cid))
            require(cr["State"]["Running"] is True and cr["Image"]==expected["engine_image_id"]
                    and cr["Config"]["Image"]==expected["reference"]
                    and cr["Config"]["Labels"].get("com.docker.swarm.service.name")=="novashop_"+name,"running image differs from BOM")
            actual.append({"container_id":cid,"engine_image_id":cr["Image"]})
        result[name]={"reference":expected["reference"],"replicas":count,"tasks":actual}
    return result

def verify(out,source):
    guard()
    b=validate_bom(json.loads((out/"image-bom.json").read_text()),source)
    require(json.loads((out/"stack.pinned.json").read_text())==overlay(b,source),"changed stack override")
    support=json.loads((out/"runtime-support.json").read_text())
    require(support["source_sha"]==source and support["image_bom_sha256"]==sha(out/"image-bom.json")
            and support["files"]=={name:sha(out/name) for name in (*CONFIGS,"stack.pinned.json")},"changed support files")
    from novashop_swarm_campaign import wait_healthy
    from novashop_redis_campaign import wait_dependency,catalog_probe,order
    from novashop_s3_campaign import wait_state,exec_media,wait_media
    wait_healthy(2,timeout=200);wait_dependency(False,9090,timeout=120)
    wait_state("NOVASHOP_S3_DOWN",False);exec_media(["seed"])
    media=wait_media(200);catalog=catalog_probe()
    key=str(uuid4());first=order(key);again=order(key,first["body"])
    end=time.monotonic()+120
    while True:
        try:tasks=task_snapshot(b);break
        except (ValueError,KeyError,subprocess.CalledProcessError):
            if time.monotonic()>=end:raise
            time.sleep(2)
    write(out/"pinned-start.json",{"classification":"NOVASHOP_OCI_PINNED_STACK_START","source_sha":source,"result":"PASS",
        "bom_sha256":sha(out/"image-bom.json"),"services":tasks,"images":8,"running_tasks":sum(x["replicas"] for x in tasks.values()),
        "catalog_http":catalog["status"],"media":media,"order_http":first["status"],"order_replay_http":again["status"],
        "production_authorized":False,"fault_injected":False,"worker_qualified_on_oci":False,
        "offline_transport_attested":False,"signed_distribution_attested":False})

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("mode",choices=("build","verify"));p.add_argument("out",type=Path);p.add_argument("source")
    a=p.parse_args();(build if a.mode=="build" else verify)(a.out,a.source)
