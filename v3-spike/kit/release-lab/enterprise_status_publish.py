"""Publish only the verified Enterprise status to GAMMA's private audit volume."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import subprocess
from time import monotonic
from enterprise_status import collect_bound
from e17_lab_status import docker
from runtime_payload import require

SNAPSHOT_MAX_SECONDS = 300  # Must agree with the GAMMA snapshot reader.

WRITER_BODY = """
from datetime import datetime, timezone
import json,os,stat,sys,tempfile

def _fresh(observed_at):
    age = (datetime.now(timezone.utc) - observed_at).total_seconds()
    if not 0 <= age < SNAPSHOT_WINDOW:
        raise SystemExit('status expired inside GAMMA')

def _write_snapshot(root, owner):
    st=os.lstat(root)
    if os.getuid()!=owner or not stat.S_ISDIR(st.st_mode) or st.st_uid!=owner or st.st_mode&0o077:
        raise SystemExit('private audit volume required')
    raw=sys.stdin.buffer.read(16385)
    if not 0<len(raw)<=16384:
        raise SystemExit('invalid snapshot size')
    try:
        observed_at=datetime.fromisoformat(json.loads(raw)['collected_at'])
        if observed_at.utcoffset()!=timezone.utc.utcoffset(None):
            raise ValueError('UTC timestamp required')
    except (ValueError,TypeError,KeyError):
        raise SystemExit('invalid collection timestamp') from None
    _fresh(observed_at)
    fd,name=tempfile.mkstemp(prefix='.enterprise-status-',dir=root)
    try:
        with os.fdopen(fd,'wb') as f:
            f.write(raw)
            f.flush()
            os.fsync(f.fileno())
        _fresh(observed_at)
        os.replace(name,root+'/enterprise-status.json')
    finally:
        if os.path.exists(name):
            os.unlink(name)
"""
WRITER = f"SNAPSHOT_WINDOW={SNAPSHOT_MAX_SECONDS}\n" + WRITER_BODY + "\n_write_snapshot('/audit', 1000)\n"


def publish(root, project, *, collector=None):
    data, cid, daemon, observed_at, started = (collector or collect_bound)(root, project)
    require(cid is not None, "no verified GAMMA for publication")
    require(data["production_authorized"] is False and data["functional_qualification"] is False,
            "unexpected qualification")
    ids = docker("ps", "--no-trunc", "-q", "--filter",
                 "label=com.docker.compose.project=" + project,
                 "--filter", "label=com.docker.compose.service=gamma").splitlines()
    require(ids == [cid] and re.fullmatch(r"[a-f0-9]{64}",cid),
            "GAMMA changed after status collection")
    row, = json.loads(docker("inspect","--type","container",cid))
    labels=row["Config"]["Labels"]
    require(row["Id"] == cid and labels.get("com.docker.compose.project")==project
            and labels.get("com.docker.compose.service")=="gamma"
            and row["State"]["Running"] is True
            and row["Config"]["User"]=="1000:1000"
            and row["HostConfig"]["ReadonlyRootfs"] is True
            and "AIOPS_V3_GAMMA_ENTERPRISE_STATUS=1" in row["Config"]["Env"]
            and "gamma" in data["consoles"], "explicit running GAMMA profile required")
    mounts=[m for m in row["Mounts"] if m["Destination"]=="/audit"]
    require(len(mounts)==1 and mounts[0]["Type"]=="volume" and mounts[0]["RW"] is True,
            "private GAMMA audit volume required")
    volume,=json.loads(docker("volume","inspect",mounts[0]["Name"]))
    require(volume["Labels"]["com.docker.compose.project"]==project
            and volume["Labels"]["com.docker.compose.volume"]=="gamma-audit",
            "foreign audit volume")
    require(docker("info","--format","{{.ID}}")==daemon,"daemon changed")
    # Never reset freshness to the end of a long scan or slow Docker lookup.
    data["collected_at"] = observed_at.isoformat()
    raw=json.dumps(data,sort_keys=True,separators=(",",":")).encode()
    require(0<len(raw)<=16384,"snapshot too large")
    uid=os.getuid()
    socket=Path(f"/run/user/{uid}/docker.sock")
    env={"PATH":os.environ["PATH"],"HOME":os.environ["HOME"],"XDG_RUNTIME_DIR":str(socket.parent)}
    wall_age = (datetime.now(timezone.utc) - observed_at).total_seconds()
    require(0 <= wall_age < SNAPSHOT_MAX_SECONDS
            and 0 <= monotonic() - started < SNAPSHOT_MAX_SECONDS,
            "status expired before publication")
    subprocess.run(["docker","--host","unix://"+str(socket),"exec","-i","--user","1000:1000",
                    cid,"python","-c",WRITER],input=raw,env=env,check=True,timeout=30,
                   stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
    require(docker("info","--format","{{.ID}}")==daemon,"daemon changed")
    return {"classification":"V3_ENTERPRISE_STATUS_PUBLISHED","project":project,
            "collected_at":data["collected_at"],"production_authorized":False,
            "functional_qualification":False}

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("receiver",type=Path)
    p.add_argument("project")
    p.add_argument("--authorized-lab",action="store_true",required=True)
    a=p.parse_args()
    try:
        print(json.dumps(publish(a.receiver.absolute(),a.project),sort_keys=True))
    except (OSError,ValueError,TypeError,KeyError,subprocess.SubprocessError):
        raise SystemExit("V3_ENTERPRISE_STATUS_PUBLICATION_REJECTED") from None
