"""Opt-in local LAB counters, isolated by instance and by metric."""
import argparse
import hashlib
import json
import re
import stat
import time
from datetime import datetime, timezone
from pathlib import Path
from gamma_watch_capacity import HERE, require, submit

CPU = "NODE-CI-ENT-LINUX-PAR"
OBJECT = "NODE-CI-ENT-OBJECT-LYO"
METRICS = {CPU:"cpu_utilization", OBJECT:"request_error_rate"}


def cpu_snapshot():
    with open("/proc/stat", encoding="ascii") as f:
        fields = f.readline(512).split()
    require(len(fields)>=9 and fields[0]=="cpu", "compteurs CPU absents")
    # Guest and guest_nice are already included in user and nice.
    return tuple(int(x) for x in fields[1:9])


def unique(pairs):
    require(len(dict(pairs))==len(pairs), "clé dupliquée")
    return dict(pairs)


def object_snapshot(path, now):
    with path.open("rb") as f:
        raw = f.read(4097)
    require(len(raw)<=4096, "export trop volumineux")
    d = json.loads(raw, object_pairs_hook=unique)
    require(isinstance(d,dict) and set(d)=={"environment","resource","instance","requests","errors","at","production_authorized"}
            and d["environment"]=="LAB" and d["resource"]==OBJECT and d["production_authorized"] is False
            and isinstance(d["instance"],str) and re.fullmatch(r"[a-zA-Z0-9._-]{1,64}",d["instance"]), "source objet invalide")
    require(type(d["at"]) is int and 0<=now-d["at"]<=10, "export périmé ou futur")
    require(type(d["requests"]) is int and type(d["errors"]) is int and
            0<=d["errors"]<=d["requests"]<2**63, "compteurs objet incohérents")
    return d["instance"],d["at"],(d["requests"],d["errors"])


def delta(resource, start, end):
    size = 8 if resource==CPU else 2
    require(resource in METRICS and len(start)==len(end)==size and
            all(type(n) is int and 0<=n<2**63 for n in (*start,*end)), "compteurs invalides")
    diff = [b-a for a,b in zip(start,end)]
    require(min(diff)>=0, "compteur réinitialisé")
    if resource==CPU:
        total = sum(diff)
        used = sum(diff[i] for i in (0,1,2,5,6))
    else:
        total,used = diff
        require(start[1]<=start[0] and end[1]<=end[0], "cumul incohérent")
    require(0<=used<=total, "variation incohérente")
    if not total:
        return None
    return used,total


def snapshot(resource, path):
    if resource==CPU:
        boot=Path("/proc/sys/kernel/random/boot_id").read_text(encoding="ascii").strip()
        require(bool(boot), "identité Linux absente")
        return boot,int(time.time()),cpu_snapshot()
    require(resource==OBJECT and stat.S_ISREG(path.lstat().st_mode), "export local régulier attendu")
    return object_snapshot(path,int(time.time()))


def sample(resource, identity, previous, current):
    first,begin,start = previous
    last,end,finish = current
    require(first==last and 5<=end-begin<=30, "instance modifiée ou fenêtre hors limites")
    counts = delta(resource,start,finish)
    if counts is None:
        return None
    used,total = counts
    source = "LAB-"+hashlib.sha256(json.dumps([resource,identity,first]).encode()).hexdigest()[:32]
    at = datetime.fromtimestamp(end,timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    value = dict(resource=resource,metric=METRICS[resource],unit="percent",
                 value=100*used/total,production_authorized=False)
    return dict(source=source,at=at,environment="LAB",values=[value])


def follow(root,resource,path,state,number):
    require(state.suffix==".sqlite" and not state.is_symlink() and 1<=number<=720, "paramètres LAB invalides")
    require(resource==CPU or state.resolve()!=path.resolve(), "état confondu avec la source")
    identity = "local-proc" if resource==CPU else str(path.resolve())
    prev=snapshot(resource,path)
    for _ in range(number):
        time.sleep(5.1)
        current=snapshot(resource,path)
        signal=sample(resource,identity,prev,current)
        if signal is None:
            print(json.dumps(dict(environment="LAB",state="NO_ACTIVITY",resource=resource,guide=None,
                                  action_authorized=False,production_authorized=False,worker_submissions=0)),flush=True)
        else:
            result=submit(root,state,signal,resource=resource,metric=METRICS[resource])
            print(json.dumps(result,ensure_ascii=False),flush=True)
        prev=current


if __name__=="__main__":
    parser=argparse.ArgumentParser(description="Lecture locale GAMMA LAB")
    modes=parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--linux-par-lab",action="store_true")
    modes.add_argument("--objet-lyo-lab",type=Path)
    parser.add_argument("--etat",type=Path,required=True)
    parser.add_argument("--nombre",type=int,default=12)
    args=parser.parse_args()
    root=HERE if (HERE/"suivre.cjs").exists() else Path.cwd()
    try:
        follow(root,CPU if args.linux_par_lab else OBJECT,args.objet_lyo_lab,args.etat,args.nombre)
    except (OSError,ValueError,TypeError) as e:
        parser.exit(1,"Lecture interrompue en LAB · "+str(e)+"\n")
