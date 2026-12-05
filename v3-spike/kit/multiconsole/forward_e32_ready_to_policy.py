"""One-shot LAB runner handoff; attaches only to the pinned running Policy.

Read a single READY from the owner stdout pipe. Never start, restart or
build a container. Do not mount this script or a Docker socket in the owner.
An offline two-receipt check and separate OCI identity evidence still apply.
"""
import argparse
import json
import os
import re
import select
import subprocess
import sys
import time
from policy.e32_readback_probe import read_ready

def need(ok,message):
    if not ok: raise ValueError(message)

def no_duplicates(xs):
    obj={}
    for k,v in xs:
        need(k not in obj,"duplicate JSON key")
        obj[k]=v
    return obj

def inspect_policy(container,engine_image_id,project,runner=subprocess.run):
    need(re.fullmatch(r"[a-f0-9]{64}",container) is not None
         and re.fullmatch(r"sha256:[a-f0-9]{64}",engine_image_id) is not None
         and re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,62}",project) is not None,
         "exact Policy container, engine image ID and project required")
    result=runner(["docker","inspect","--type","container",container],
                  stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=10,check=True)
    need(len(result.stdout)<=524288,"Policy inspection exceeds bound")
    item,=json.loads(result.stdout,object_pairs_hook=no_duplicates)
    labels=item["Config"]["Labels"]; host=item["HostConfig"]
    memberships=item["NetworkSettings"]["Networks"]
    need(item["Id"]==container and item["Image"]==engine_image_id
         and item["State"]["Running"] is True
         and labels.get("com.docker.compose.project")==project
         and labels.get("com.docker.compose.service")=="policy"
         and host["ReadonlyRootfs"] is True and host["Privileged"] is False
         and host["NetworkMode"] not in ("host","none")
         and project+"_backend" in memberships
         and set(memberships)<={project+"_backend",project+"_observability"},
         "unexpected Policy runtime identity")
    need(not any("docker.sock" in (x.get("Source","")+x.get("Destination",""))
                 for x in item.get("Mounts",[])),"unexpected container socket")
    return container

def lines(fd,until):
    buf=b""
    total=0
    while True:
        remaining=until-time.monotonic()
        need(remaining>0,"owner READY timed out")
        if not select.select([fd],[],[],remaining)[0]:
            raise ValueError("owner READY timed out")
        block=os.read(fd,4096)
        total+=len(block)
        need(total<=262144,"owner stdout exceeds bound")
        if not block:
            raise ValueError("owner ended before READY")
        chunks=(buf+block).split(b"\n")
        buf=chunks.pop()
        need(len(buf)<=16384,"owner stdout line exceeds bound")
        for line in chunks:
            need(len(line)<=16384,"owner stdout line exceeds bound")
            yield line

def pick_ready(stream,source):
    for line in stream:
        if b"E32_CACHE_READBACK_READY_ONLY" not in line:
            continue
        return read_ready(line,source)
    raise ValueError("owner READY missing")

def forward(container,ready,runner=subprocess.run):
    payload=(json.dumps(ready,sort_keys=True,separators=(",",":"))+"\n").encode()
    budget=ready["window_seconds"]-1
    need(budget>0,"owner window too short")
    result=runner(["docker","exec","-i","--user","1000:1000",container,
                   "python","-m","policy.e32_readback_probe"],input=payload,
                  stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=budget,check=True)
    need(0<len(result.stdout)<=8192,"Policy returned no bounded receipt")
    out=json.loads(result.stdout,object_pairs_hook=no_duplicates)
    require_same(out,ready)
    return out

def require_same(out,ready):
    keys=("review_id","run_id","incident_id","resource","target_id","plan_sha256")
    need(type(out) is dict and set(out)==set(keys)|{"classification","evidence_count","max_attempts",
         "action_authorized","production_authorized","operational_decision","owner_rechecked_after_canonical_read"}
         and all(out.get(k)==ready[k] for k in keys)
         and out.get("classification")=="E32_POLICY_READBACK_WITH_FRESHNESS_ONLY"
         and out.get("operational_decision")=="DENY" and out.get("action_authorized") is False
         and out.get("production_authorized") is False and out.get("owner_rechecked_after_canonical_read") is True
         and type(out.get("max_attempts")) is int and out["max_attempts"]==0
         and type(out.get("evidence_count")) is int and out["evidence_count"]==3,"wrong Policy response")

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("policy_container_id")
    parser.add_argument("policy_engine_image_id")
    parser.add_argument("lab_compose_project")
    parser.add_argument("recipe_source_sha")
    a=parser.parse_args()
    try:
        need(re.fullmatch(r"[a-f0-9]{40}",a.recipe_source_sha) is not None,"exact recipe source required")
        cid=inspect_policy(a.policy_container_id,a.policy_engine_image_id,a.lab_compose_project)
        ready=pick_ready(lines(sys.stdin.fileno(),time.monotonic()+300),a.recipe_source_sha)
        print(json.dumps(forward(cid,ready),sort_keys=True))
    except (ValueError,KeyError,TypeError,OSError,subprocess.SubprocessError) as err:
        print("E32 readback not qualified: "+(str(err) if type(err) is ValueError and not isinstance(err,json.JSONDecodeError)
              else type(err).__name__),file=sys.stderr)
        return 2
    return 0

if __name__=="__main__":
    raise SystemExit(main())
