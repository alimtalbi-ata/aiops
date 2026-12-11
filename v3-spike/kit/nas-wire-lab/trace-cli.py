"""Measure and preserve actual command results for the bounded NAS wire LAB."""
import base64
from datetime import datetime, timezone
from decimal import Decimal
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

FIXTURE="4ae5beef945efd3e9456edce7a6a4d0d001afab95ae2d4bb0ff38d3efe8651f6"
PATTERN=re.compile(rb"\nNAS_NATIVE_CLIENT_EXIT=([0-9]{1,3})\n\Z")
COMMANDS={
 "nfs":["nfs-cat","nfs://nfs-lab/export/fixture.txt?version=3&nfsport=2049&mountport=2049"],
 "smb":["smbclient","//smb-lab/LABREAD","-p","1445","-N","--option=client min protocol=SMB2_02","-c","get fixture.txt <LAB_TMP_FILE>"],
}
PHASES=("baseline","fault","still_down","recovered")


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def digest(x):
    return hashlib.sha256(x).hexdigest()


def measure(proto):
    require(proto in COMMANDS,"unsupported LAB protocol")
    started=datetime.now(timezone.utc).isoformat(timespec="microseconds").replace("+00:00","Z")
    start=time.monotonic_ns()
    run=subprocess.run(["/bin/sh","/opt/probe.sh",proto],env={**os.environ,"NAS_WIRE_NATIVE_STATUS":"1"},
                       capture_output=True,check=False,timeout=8)
    elapsed=time.monotonic_ns()-start
    marker=PATTERN.search(run.stderr)
    stdout, stderr=run.stdout,run.stderr[:marker.start()] if marker else run.stderr
    require(len(stdout)<=512 and len(stderr)<=4096,"unexpected CLI output length")
    native_code=int(marker[1]) if marker else 0
    require((run.returncode==0 and marker is None) or (run.returncode==40 and marker is not None),"non-probe error")
    return {"schema":"aiops-nas-wire-cli/v1","protocol":proto,"command":COMMANDS[proto],"observed_at":started,
            "elapsed_ns":elapsed,"native_command_exit":native_code,
            "outer_probe_exit":run.returncode,"stdout_bytes":len(stdout),
            "stdout_sha256":digest(stdout),"stdout_utf8":stdout.decode("utf-8","replace"),"stdout_scope":"PROBE_FILE_BYTES","stdout_base64":base64.b64encode(stdout).decode("ascii"),
            "stderr_utf8":stderr.decode("utf-8","replace"),"stderr_sha256":digest(stderr),
            "stderr_base64":base64.b64encode(stderr).decode("ascii"),"stderr_bytes":len(stderr),
            "measured_on":"DISPOSABLE_GENERIC_LAB_CLIENT","production_authorized":False}


def load(path, protocol):
    r=json.loads(Path(path).read_text())
    require(r["schema"]=="aiops-nas-wire-cli/v1" and r["protocol"]==protocol and r["command"]==COMMANDS[protocol]
            and r["measured_on"]=="DISPOSABLE_GENERIC_LAB_CLIENT" and r["production_authorized"] is False
            and type(r["elapsed_ns"]) is int and 0<r["elapsed_ns"]<=8_000_000_000,"foreign CLI receipt")
    require(re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{6}Z",r["observed_at"]),"invalid observation time")
    for name in ("stdout","stderr"):
        raw=base64.b64decode(r[name+"_base64"], validate=True)
        require(len(raw)==r[name+"_bytes"] and digest(raw)==r[name+"_sha256"],"CLI bytes altered")
    stderr=base64.b64decode(r["stderr_base64"],validate=True)
    require(stderr.decode("utf-8","replace")==r["stderr_utf8"],"wrong log display")
    code=r["native_command_exit"]
    require(type(code) is int and 0<=code<=255 and (r["outer_probe_exit"]==0)==(code==0)
            and r["outer_probe_exit"] in (0,40),"contradictory return code")
    if code==0:
        require(r["stdout_sha256"]==FIXTURE,"unexpected file bytes")
    else:
        require(r["stdout_bytes"]==0,"unexpected partial file")
    return r


def project(directory):
    d=Path(directory)
    receipts=[json.loads(line) for line in (d/"readings.jsonl").read_text().splitlines()]
    require(len(receipts)==12 and len({r["binding"]["sim_run_id"] for r in receipts})==3,"wrong LAB run inventory")
    families={name:[] for name in ("read_success","native_exit_code","client_elapsed_seconds")}; previous={}
    for source in receipts:
        b=source["binding"]; phase=b["phase"]; mode=source["lab_fault"]
        rid=b["sim_run_id"]; p=b["protocol"]
        require(phase==PHASES[previous.get(rid,0)] and mode in ("SERVICE_STOP","PROCESS_STALL") and
                re.fullmatch(r"RUN-[A-F0-9]{16}",rid),"wrong observation ordering")
        previous[rid]=previous.get(rid,0)+1
        for trace in source["cli"]:
            proto=trace["protocol"]
            require((trace["native_command_exit"]==0)==b["wire"][proto]["available"],"probe disagrees with wire receipt")
            require((trace["stdout_sha256"] if trace["native_command_exit"]==0 else None)==b["wire"][proto]["file_sha256"],"fixture mismatch")
            if mode=="PROCESS_STALL" and proto==p and phase in ("fault","still_down"):
                require(trace["native_command_exit"]==124,"expected an actual client deadline during controlled stall")
            t=datetime.fromisoformat(trace["observed_at"])
            timestamp=f"{int(t.timestamp())}.{t.microsecond//1000:03d}"
            labels=f'profile="{b["profile"]}",protocol="{proto}",phase="{phase}",sim_run_id="{rid}",scope="disposable_lab"'
            for name,val in (("read_success",int(trace["native_command_exit"]==0)),("native_exit_code",trace["native_command_exit"]),
                             ("client_elapsed_seconds",Decimal(trace["elapsed_ns"])/1_000_000_000)):
                families[name].append(f'aiops_nas_wire_{name}{{{labels}}} {val} {timestamp}')
    require(all(len(group)==len(set(group))==24 for group in families.values()) and set(previous.values())=={4},"metric inventory")
    blocks=["\n".join([f"# TYPE aiops_nas_wire_{k} gauge",*group]) for k,group in families.items()]
    (d/"wire-observations.om").write_text("\n".join(blocks)+"\n# EOF\n")
    print(json.dumps({"result":"NAS_NATIVE_CLI_METRICS_PASS","samplings":24,"metrics":72,"runs":3,
                      "readings_sha256":digest((d/"readings.jsonl").read_bytes()),
                      "metric_sha256":digest((d/"wire-observations.om").read_bytes()),
                      "vendor_appliance_qualified":False,"production_authorized":False}))


if __name__=="__main__":
    action=sys.argv[1]
    if action=="collect" and len(sys.argv)==3:
        print(json.dumps(measure(sys.argv[2]),ensure_ascii=True))
    elif action=="extract" and len(sys.argv)==5:
        r=load(sys.argv[2],sys.argv[3])
        Path(sys.argv[4]).write_bytes(base64.b64decode(r["stdout_base64"],validate=True))
        print(r["outer_probe_exit"])
    elif action=="join" and len(sys.argv)==7:
        binding=json.loads(Path(sys.argv[2]).read_text())
        nfs,smb=load(sys.argv[3],"nfs"),load(sys.argv[4],"smb")
        mode, state=sys.argv[5:7]
        require(mode in ("SERVICE_STOP","PROCESS_STALL") and state in ("running","exited","paused"),"invalid operation source")
        first=binding["phase"] in ("baseline","recovered")
        require(state==("running" if first else "paused" if mode=="PROCESS_STALL" else "exited"),"wrong actual container state")
        print(json.dumps({"binding":binding,"lab_fault":mode,"observed_container_state":state,"cli":[nfs,smb]},ensure_ascii=True))
    elif action=="project" and len(sys.argv)==3:
        project(sys.argv[2])
    else:
        raise SystemExit("unsupported invocation")
