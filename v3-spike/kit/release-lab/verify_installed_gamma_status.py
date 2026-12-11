"""Read-only acceptance probe for the installed named LAB GAMMA status."""
import argparse
from datetime import datetime, timezone
import hashlib
from http.client import HTTPConnection
import json
from pathlib import Path
import re
import subprocess

from e17_lab_status import docker
from enterprise_status import collect_bound
from runtime_payload import require

ROUTE = "/enterprise/status"
CLASSIFICATION = "V3_INSTALLED_GAMMA_STATUS_OBSERVATION_ONLY"


def fetch_local(url, accept):
    m = re.fullmatch(r"http://127\.0\.0\.1:([0-9]{1,5})", url)
    require(m and 1 <= int(m[1]) <= 65535, "GAMMA must be on loopback")
    connection = HTTPConnection("127.0.0.1", int(m[1]), timeout=8)
    try:
        connection.request("GET", ROUTE, headers={"Accept":accept})
        response = connection.getresponse()
        raw = response.read(65537)
        require(len(raw) <= 65536,"GAMMA response too large")
        return response.status, response.getheader("Content-Type",""),raw
    finally:
        connection.close()


def read_private_snapshot(cid):
    script = """from pathlib import Path
import os,stat,sys
fd=os.open('/audit/enterprise-status.json',os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
with os.fdopen(fd,'rb') as f:
 s=os.fstat(f.fileno())
 if not (stat.S_ISREG(s.st_mode) and s.st_uid==os.getuid() and stat.S_IMODE(s.st_mode)==0o600 and s.st_nlink==1 and 0<s.st_size<=16384):
  raise SystemExit(2)
 raw=f.read(16385)
 if len(raw)!=s.st_size:
  raise SystemExit(2)
 sys.stdout.buffer.write(raw)
"""
    raw = docker("exec","--user","1000:1000",cid,"python","-c",script)
    require(0 < len(raw.encode()) <= 16384, "invalid audited snapshot")
    return raw.encode()


def inspect(root, project, source, stamp, stage, previous=None, *, collector=None):
    data,cid,daemon,*_ = (collector or collect_bound)(root, project)
    require(data["source_sha"] == source and cid is not None, "foreign or missing installed GAMMA")
    url=data["consoles"]["gamma"]["url"]
    image=docker("inspect","--type","container","--format","{{.Image}}",cid)
    require(re.fullmatch(r"sha256:[a-f0-9]{64}",image),"missing engine image identity")
    raw=read_private_snapshot(cid)
    doc=json.loads(raw)
    require(doc["source_sha"]==source and doc["project"]==project
            and doc["collected_at"]==stamp
            and doc["production_authorized"] is False
            and doc["functional_qualification"] is False
            and doc["consoles"]["gamma"]=={"url":url,"http_verified":False},
            "foreign or stale publication receipt")
    age=(datetime.now(timezone.utc)-datetime.fromisoformat(stamp)).total_seconds()
    identity={"source_sha":source,"project":project,"daemon":daemon,"gamma_container":cid,
              "gamma_image":image,"snapshot_sha256":hashlib.sha256(raw).hexdigest(),
              "collected_at":stamp}
    require((stage=="fresh" and 0<=age<300 and previous is None)
            or (stage=="expired" and 300<age<=1800 and previous is not None
                and previous.get("classification")==CLASSIFICATION
                and previous.get("stage")=="fresh"
                and all(previous.get(k)==v for k,v in identity.items())),
            "stage age or original snapshot identity not verified")
    status, content_type, html=fetch_local(url,"text/html")
    require(content_type.startswith("text/html") and b"Retour " in html and b"Operations Studio" in html,
            "native GAMMA page missing")
    if stage=="fresh":
        require(status==200 and stamp.encode() in html and url.encode() in html,
                "same fresh snapshot not visible")
    else:
        require(status==503 and stamp.encode() not in html and b"http://127.0.0.1:" not in html,
                "expired snapshot still visible")
        code, _, body=fetch_local(url,"application/json")
        require(code==503 and json.loads(body)=={"error":"ENTERPRISE_STATUS_UNVERIFIED",
                "production_authorized":False}, "machine-readable refusal changed")
    ids=docker("ps","--no-trunc","-q","--filter","label=com.docker.compose.project="+project,
               "--filter","label=com.docker.compose.service=gamma").splitlines()
    require(ids==[cid] and docker("info","--format","{{.ID}}")==daemon
            and read_private_snapshot(cid)==raw, "installed instance or publication changed")
    return {"classification":CLASSIFICATION,"stage":stage,"http":status,
            **identity,"production_authorized":False,"functional_qualification":False}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("receiver",type=Path)
    p.add_argument("project")
    p.add_argument("source_sha")
    p.add_argument("collected_at")
    p.add_argument("stage",choices=("fresh","expired"))
    p.add_argument("--previous",type=Path)
    p.add_argument("--authorized-lab",action="store_true",required=True)
    a=p.parse_args()
    try:
        require(re.fullmatch(r"[a-f0-9]{40}",a.source_sha),"exact OCI source required")
        previous=None
        if a.previous is not None:
            with a.previous.open("rb") as f:
                saved=f.read(16385)
            require(len(saved)<=16384,"prior observation too large")
            previous=json.loads(saved)
        result=inspect(a.receiver.absolute(),a.project,a.source_sha,a.collected_at,a.stage,previous)
        print(json.dumps(result,sort_keys=True))
    except (OSError,ValueError,TypeError,KeyError,AttributeError,subprocess.SubprocessError) as exc:
        # Keep raw private logs and response bytes out of the acceptance receipt.
        raise SystemExit("V3_INSTALLED_GAMMA_STATUS_REFUSED: "+type(exc).__name__) from None


if __name__=="__main__":
    main()
