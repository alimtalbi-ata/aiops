"""Plan a disposable Storage receiver overlay on the exact signed base.
No daemon access, no port allocation, no activation, no production authority.
The receiver must separately prove rootless runtime reachability and isolation.
"""
import argparse
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import re
from zipfile import ZipFile

SOURCE="d482ff8405a3acca208f6e854a6483528a4c061a"
ZIP_SHA="cfaeb0192799bbe31dce309722ca4565232cf8fd9c79e95607da9ea4eaa1492d"
COMPOSE_SHA="88e61770f6d05e75bd7860fa01fb0f6e319b2a69b3c1eda259dc7de39db99407"
MANIFEST_SHA="08d3acd48450aef30fa28f40cb09520701b4581478382a21248df8d48decf2b8"
PORTS={"core":(18141,810),"evidence":(18142,812),"twin":(18143,811)}
PROJECT="v3-lab-storage-p2-readback"
SERVICES={"postgres","core","twin","evidence","policy","temporal-postgres","temporal","worker","gamma"}

def need(ok):
    if not ok:
        raise ValueError("unverified_storage_loopback_overlay")

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

def extract_base(zip_path):
    p=Path(zip_path)
    need(p.is_file() and not p.is_symlink() and p.stat().st_size==9464741)
    need(sha(p.read_bytes())==ZIP_SHA)
    with ZipFile(p) as z:
        need(z.testzip() is None)
        need(z.namelist().count("bundle/compose.yml")==1
             and z.namelist().count("bundle/console-distribution-manifest.json")==1)
        raw=z.read("bundle/compose.yml")
        manifest=z.read("bundle/console-distribution-manifest.json")
    need(sha(raw)==COMPOSE_SHA and sha(manifest)==MANIFEST_SHA)
    m=json.loads(manifest)
    need(m["source_sha"]==SOURCE and m["files"]["compose.yml"]==COMPOSE_SHA)
    return raw

def overlay():
    services={role:{"ports":[f"127.0.0.1:{host}:{target}"]} for role,(host,target) in PORTS.items()}
    services["core"]["environment"]={"AIOPS_V3_STORAGE_READBACK":"1"}
    return {"services":services}

def normalized_port(p,host,target):
    return (type(p) is dict and p.get("host_ip")=="127.0.0.1"
            and str(p.get("published"))==str(host) and type(p.get("target")) is int
            and p["target"]==target and p.get("protocol","tcp")=="tcp"
            and p.get("mode","ingress")=="ingress"
            and set(p)<= {"host_ip","published","target","protocol","mode"})

def validate(base,merged):
    need(type(base) is dict and type(merged) is dict and base.get("name")==merged.get("name")==PROJECT)
    need(set(base["services"])==set(merged["services"])==SERVICES
         and base["networks"]["backend"]["internal"] is True)
    adjusted=deepcopy(merged)
    for role,service in base["services"].items():
        need(re.fullmatch(r"127\.0\.0\.1:15080/aiops-v3/[a-z0-9-]+@sha256:[a-f0-9]{64}",service["image"]) is not None
             and "build" not in service and not service.get("privileged",False))
        if role=="gamma":
            p=service.get("ports",[])
            need(len(p)==1 and normalized_port(p[0],18080,18080))
        else:
            need(not service.get("ports"))
        if role in PORTS:
            need(set(service["networks"])=={"backend"})
            ports=adjusted["services"][role].pop("ports",[])
            need(len(ports)==1 and normalized_port(ports[0],*PORTS[role]))
            if "ports" in service:
                adjusted["services"][role]["ports"]=service["ports"]
    env=adjusted["services"]["core"]["environment"]
    need("AIOPS_V3_STORAGE_READBACK" not in base["services"]["core"]["environment"]
         and env.pop("AIOPS_V3_STORAGE_READBACK",None)=="1")
    need(adjusted==base)
    return {"classification":"V3_STORAGE_SIGNED_LOOPBACK_RENDER_ONLY","result":"PASS",
            "source_sha":SOURCE,"base_compose_sha256":COMPOSE_SHA,
            "project":PROJECT,"ports":{r:{"host":"127.0.0.1","published":h,"target":t} for r,(h,t) in PORTS.items()},
            "unchanged_images":len(SERVICES),"backend_internal":True,"public_ports_added":0,
            "runtime_exercised":False,"coordinator_executed":False,"production_authorized":False}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    sp=p.add_subparsers(dest="op",required=True)
    s=sp.add_parser("prepare")
    s.add_argument("zip",type=Path);s.add_argument("directory",type=Path)
    v=sp.add_parser("verify")
    v.add_argument("base",type=Path);v.add_argument("merged",type=Path)
    a=p.parse_args()
    if a.op=="prepare":
        raw=extract_base(a.zip)
        a.directory.mkdir(mode=0o700,exist_ok=False)
        with (a.directory/"compose.yml").open("xb") as f:f.write(raw)
        with (a.directory/"storage-loopback.json").open("x") as f:json.dump(overlay(),f,sort_keys=True)
    else:
        print(json.dumps(validate(json.loads(a.base.read_bytes()),json.loads(a.merged.read_bytes())),sort_keys=True))

if __name__=="__main__":
    main()
