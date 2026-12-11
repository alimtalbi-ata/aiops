"""Interpret one immutable native SMB capacity fixture. No network or action."""
import argparse
from datetime import datetime
import errno
from hashlib import sha256
import json
from pathlib import Path
from zipfile import ZipFile

ARCHIVE_SHA="7b8dc8867304aef1ffa2b06e980876b11db99981e71be33c67d03c8b88a0819a"
ARTIFACT_ID=16520280373
SOURCE_SHA="e7e75a98cf75b404707285fa8b004794bc3086dc"
PHASES=("baseline","fault","still-full","recovered")
SYMPTOM=b"cli_push returned NT_STATUS_ACCESS_DENIED"
SCOPE="DISPOSABLE_TMPFS_NOT_PER_USER_QUOTA"
PAYLOAD=sha256(bytes(65536)).hexdigest()

def need(value,message):
    if not value:
        raise ValueError(message)

def sha(data):
    return sha256(data).hexdigest()

def time_of(row):
    t=datetime.fromisoformat(row["recorded_at"])
    need(t.tzinfo is not None, "timestamp without offset")
    return t

def adjudicate(*, denied_write, control_read, same_fixture, kernel_errno, free_bytes):
    if not denied_write:
        return "UNKNOWN"
    if control_read and same_fixture and kernel_errno==errno.ENOSPC and free_bytes==0:
        return "LAB_VOLUME_SATURATION_SUPPORTED"
    return "UNKNOWN"

def replay(path):
    blob=Path(path).read_bytes()
    need(sha(blob)==ARCHIVE_SHA,"foreign original")
    import io
    with ZipFile(io.BytesIO(blob)) as z:
        need(len(set(z.namelist()))==len(z.namelist()) and z.testzip() is None,"invalid archive")
        def obj(name):
            return json.loads(z.read(name))
        receipt=obj("receipt.json")
        need(receipt["result"]=="NAS_SMB_REAL_CAPACITY_BENCH_PASS"
             and receipt["production_authorized"] is False
             and receipt["vendor_quota_enforced"] is False,"foreign receipt")
        points=receipt["measured"]["points"]
        need([p["phase"] for p in points]==list(PHASES),"wrong sequence")
        volumes={p:obj(p+"-volume.json") for p in (*PHASES,"fill","reclaim")}
        for p,row in volumes.items():
            expected=p if p in ("fill","reclaim") else "observe"
            need(row["scope"]==SCOPE and row["production_authorized"] is False
                 and row["phase_operation"]==expected
                 and all(v["total_bytes"]==1048576 and 0<=v["available_bytes"]<=1048576
                         for v in (row["before"],row["after"])), "wrong volume witness")
        times=[time_of(volumes[p]) for p in ("baseline","fill","fault","still-full","reclaim","recovered")]
        need(all(a<b for a,b in zip(times,times[1:])),"unordered volume observations")
        observations=[]
        for point in points:
            p=point["phase"]
            stdout,stderr=z.read(p+".stdout"),z.read(p+".stderr")
            row=volumes[p]
            free=row["after"]["available_bytes"]
            need((sha(stdout),sha(stderr),row["recorded_at"],free)==
                 (point["cli_stdout_sha256"],point["cli_stderr_sha256"],point["observed_at"],point["real_free_bytes"]),
                 "raw witness mismatch")
            control=b"LAB_CONTROL_READ_OK" in stdout.splitlines()
            healthy=p in ("baseline","recovered")
            if healthy:
                need(point["cli_exit"]==0 and point["write_roundtrip"] is True
                     and stdout.splitlines()[-1].decode()==PAYLOAD and free>0,"no byte-for-byte recovery")
            else:
                need(point["cli_exit"]==1 and point["write_roundtrip"] is False and free==0
                     and control and SYMPTOM in stderr and b"LAB_WRITE_CLIENT_EXIT=1" in stdout.splitlines(),
                     "unproved SMB failure")
            observations.append(dict(phase=p,free_bytes=free,write_roundtrip=healthy,control_read=control,
                                     raw_cli_exit=point["cli_exit"],observed_at=point["observed_at"],
                                     raw_cli_stderr_sha256=sha(stderr),raw_cli_stdout_sha256=sha(stdout)))
        fill,reclaim=volumes["fill"],volumes["reclaim"]
        need(fill["observed_errno"]==errno.ENOSPC and fill["after"]["available_bytes"]==0
             and receipt["measured"]["kernel_errno"]==fill["observed_errno"]
             and reclaim["before"]["available_bytes"]==0 and reclaim["after"]["available_bytes"]>0,
             "missing independent kernel witness")
        return {"result":"NAS_CAPACITY_DIAGNOSTIC_READBACK_PASS","historical":True,
                "source":{"artifact_id":ARTIFACT_ID,"archive_sha256":ARCHIVE_SHA,"commit":SOURCE_SHA},
                "observations":observations,
                "diagnostic":adjudicate(denied_write=True,control_read=observations[1]["control_read"],
                     same_fixture=True,kernel_errno=fill["observed_errno"],free_bytes=observations[1]["free_bytes"]),
                "client_symptom":"NT_STATUS_ACCESS_DENIED","acl_cause_inferred":False,
                "initial_verification":"NOT_RECOVERED","final_verification":"RECOVERED",
                "verification_scope":"HISTORICAL_FIXTURE_ROUNDTRIP_NOT_CORE_VERIFY",
                "twin_reference":{"scenario":"NAS_QUOTA_EXHAUSTION","relationship":"SIMILAR_SYMPTOM_NOT_EQUIVALENT"},
                "action_authorized":False,"production_authorized":False}

def controls():
    case=dict(denied_write=True,control_read=True,same_fixture=True,kernel_errno=errno.ENOSPC,free_bytes=0)
    need(adjudicate(**case)=="LAB_VOLUME_SATURATION_SUPPORTED","positive case")
    variants=(
        dict(control_read=False,same_fixture=False,kernel_errno=None,free_bytes=None),
        dict(kernel_errno=None),
        dict(same_fixture=False),
        dict(free_bytes=8192),
        dict(control_read=False),
        dict(denied_write=False),
    )
    for variant in variants:
        need(adjudicate(**(case|variant))=="UNKNOWN",f"ambiguous incident promoted: {variant}")
    return len(variants)

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("archive")
    d=replay(p.parse_args().archive)
    d["unknown_controls"]=controls()
    print(json.dumps(d,sort_keys=True,indent=2))
