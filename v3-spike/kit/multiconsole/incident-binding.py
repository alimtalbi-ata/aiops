"""Explicit CI-only binding to the existing dynamic synthetic ingestion contract."""
import json
import os
from pathlib import Path
import re
import stat

from evidence_retrieval import index_references


def require(ok, message):
    if not ok:
        raise ValueError(message)


def validate(data, sha):
    require(type(data) is dict and set(data)=={
        "classification","source_sha","run_id","incident_id","root","evidence","production_authorized"
    },"binding schema")
    require(data["classification"]=="V3_BOUND_INGESTION_DEMO" and data["source_sha"]==sha
            and re.fullmatch(r"[a-f0-9]{40}",sha) and data["production_authorized"] is False,"source binding")
    require(isinstance(data["run_id"],str) and re.fullmatch(r"RUN-[A-F0-9]{16}",data["run_id"])
            and isinstance(data["incident_id"],str) and re.fullmatch(r"INC-CI-INGEST-[a-f0-9]{32}",data["incident_id"])
            and data["root"]=="NODE-CI-ROOT","canonical ingestion identity")
    require(len(index_references(data["evidence"]))==2 and all(
        re.fullmatch(r"EVD-[A-F0-9]{16}",x["evidence_id"]) for x in data["evidence"]),"bounded references")
    return data


def load():
    if os.environ.get("V3_SHARED_DYNAMIC_BINDING")!="1":
        return None
    require(os.environ.get("GITHUB_ACTIONS")=="true" and os.environ.get("RUNNER_ENVIRONMENT")=="github-hosted"
            and os.environ.get("GITHUB_REF_NAME")=="v3-spike/po-shared-runtime-20261204"
            and os.environ.get("V3_SHARED_BASE")=="1" and os.getuid()!=0,"disposable shared CI only")
    root=Path(os.environ["RUNNER_TEMP"])/"v3-shared-proof"
    require(str(root)==os.environ["V3_SHARED_ROOT"] and root.resolve()==root and
            root.stat().st_uid==os.getuid() and not root.stat().st_mode & 0o077,"private binding directory")
    fd=os.open(root/"incident-binding.json",os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    try:
        st=os.fstat(fd)
        require(stat.S_ISREG(st.st_mode) and st.st_uid==os.getuid() and not st.st_mode & 0o077
                and 0<st.st_size<=8192,"private binding file")
        with os.fdopen(fd,"rb",closefd=False) as f:
            raw=f.read(8193)
        require(len(raw)==st.st_size,"binding length")
        return validate(json.loads(raw),os.environ["GITHUB_SHA"])
    finally:
        os.close(fd)


def verify_context(binding,core,details):
    run=core["run"]
    require(core["production_authorized"] is False and run["run_id"]==binding["run_id"]
            and run["incident_id"]==binding["incident_id"] and run["mode"]=="DEMO"
            and run["status"]=="CREATED","canonical run")
    require(details["classification"]=="SYNTHETIC_LAB_CONTEXT"
            and details["run_id"]==run["run_id"] and details["root"]==binding["root"]
            and details["policy"]=="DENY" and details["production_authorized"] is False
            and index_references(details["evidence"])==index_references(binding["evidence"]),"exact evidence binding")
    return core,details

if __name__=="__main__":
    row=load()
    require(row is not None,"explicit binding required")
    print(row["run_id"],row["incident_id"])
