"""Cold receive the exact common candidate; no reuse of prior producer pins."""
import argparse
import hashlib
from importlib import import_module
import json
import os
from pathlib import Path
import re
import stat
import subprocess
from types import SimpleNamespace
from zipfile import BadZipFile, ZipFile

from full_enterprise_producer_pins import (
    ARTIFACT_FIELDS, NAMES, REPOSITORY_ID, _verify_for_exact_producer, check_zip, no_duplicates, read_json, require,
)
from full_enterprise_receiver_stage import _stage_verified
from runtime_payload import read_regular

IDENTITY=("1b71a83499a1c7b82c5dd70e3c406034cc13e8db",48851448499,
          "archive/v3-oci-common-candidate-closed-producer-20261211")
WORKFLOW=".github/workflows/v3-common-candidate-oci-producer.yml"
RECEIVER_BRANCH="archive/v3-oci-common-candidate-cold-20261211"
RUNTIME_BRANCH="archive/v3-oci-common-candidate-runtime-20261211"
BUSINESS_BRANCH="archive/v3-oci-common-candidate-business-20261211"
E32_PREFLIGHT_BRANCH="archive/v3-oci-common-e32-preflight-20261211"
E32_RECOVERY_BRANCH="archive/v3-oci-common-e32-diagnostic-run-20261211"
E32_READBACK_BRANCH="archive/v3-oci-common-e32-readback-only-20261211"
LINEAGE="v3-common-oci-build-lineage"
PRODUCER_TREE="08ddc935c5c17afbb6f768fb1402de48e9bdf049"
SOURCE_PARENT="2a823c715d066a0ddbd1dc3f9ff85b7567ee68bc"
COLD=import_module("full-enterprise-cold-oci")


def exact_pins(path,digest):
    raw=read_regular(path,65536)
    require(re.fullmatch(r"[a-f0-9]{64}",digest) and hashlib.sha256(raw).hexdigest()==digest,
            "changed reviewed common producer pins")
    all_pins=json.loads(raw,object_pairs_hook=no_duplicates)
    require(type(all_pins) is dict and "lineage" in all_pins,"unreviewed lineage pins")
    pins=dict(all_pins)
    lineage=pins.pop("lineage")
    require(pins["source_sha"]==pins["producer_checkout_sha"]==IDENTITY[0]
            and pins["producer_run"]==IDENTITY[1],"foreign retained producer")
    require(set(lineage)==set(ARTIFACT_FIELDS),"lineage fields")
    return pins,lineage


def verify(pins,lineage,run,listing,zip_dir=None,now=None):
    rows=listing["artifacts"]
    require(type(rows) is list and listing["total_count"]==len(rows)==3
            and {r["name"] for r in rows}=={*NAMES,LINEAGE},"unexpected producer publication")
    row,=[r for r in rows if r["name"]==LINEAGE]
    parent=row["workflow_run"]
    require(row["expired"] is False
            and all(type(row.get(k)) is type(lineage[k]) and row[k]==lineage[k] for k in ARTIFACT_FIELDS)
            and type(lineage["id"]) is int and lineage["id"]>0
            and type(lineage["size_in_bytes"]) is int and 0<lineage["size_in_bytes"]<=1024**2
            and re.fullmatch(r"sha256:[a-f0-9]{64}",lineage["digest"])
            and lineage["id"] not in {pins["artifacts"][name]["id"] for name in NAMES}
            and parent["id"]==IDENTITY[1] and parent["head_sha"]==IDENTITY[0]
            and parent["head_branch"]==IDENTITY[2]
            and parent["head_repository_id"]==parent["repository_id"]==REPOSITORY_ID,
            "foreign lineage publication")
    return _verify_for_exact_producer(pins,run,{"total_count":2,"artifacts":[r for r in rows if r["name"] in NAMES]},
                                      IDENTITY,zip_dir=zip_dir,now=now,workflow_path=WORKFLOW)


def checked_lineage(zip_dir,record):
    path=zip_dir/(LINEAGE+".zip")
    check_zip(path,record)
    with ZipFile(path) as z:
        members=z.infolist()
        require(len(members)==1 and members[0].filename=="common-oci-build-lineage.json"
                and 0<members[0].file_size<=16384,"lineage ZIP contents")
        doc=json.loads(z.read(members[0]),object_pairs_hook=no_duplicates)
    require(doc=={"classification":"V3_COMMON_CANDIDATE_PRODUCER_ONLY","checkout":IDENTITY[0],
                  "tree":PRODUCER_TREE,"qualified_source_parent":SOURCE_PARENT,
                  "old_artifact_reused":False,"cold_install_qualified":False,
                  "operator_approval_qualified":False,"runtime_qualified":False,
                  "production_authorized":False},"lineage statement differs from reviewed source")
    return doc


def stage(pins,digest,run,artifacts,zip_dir,root):
    info=root.lstat()
    require(os.getuid()!=0 and root.resolve()==root and stat.S_ISDIR(info.st_mode)
            and info.st_uid==os.getuid() and stat.S_IMODE(info.st_mode)==0o700,"private receiver required")
    pinned,lineage=exact_pins(pins,digest)
    checked_lineage(zip_dir,lineage)
    result=verify(pinned,lineage,read_json(run),read_json(artifacts),zip_dir=zip_dir)
    result["producer_lineage_verified"]=True
    require(result["stage"]=="ZIP_BYTES_VERIFIED","both original ZIPs required")
    return _stage_verified(zip_dir,root,result)


def require_disposable(branch):
    require(os.getenv("GITHUB_ACTIONS")=="true" and os.getenv("RUNNER_ENVIRONMENT")=="github-hosted"
            and os.getenv("GITHUB_REPOSITORY")=="alimtalbi-ata/aiops"
            and os.getenv("GITHUB_REF_NAME")==branch and os.getenv("GITHUB_RUN_ATTEMPT")=="1"
            and subprocess.check_output(["git","rev-parse","HEAD"],text=True,timeout=10).strip()
            ==os.getenv("GITHUB_SHA"),"exact disposable receiver required")
    require(branch in (RECEIVER_BRANCH,RUNTIME_BRANCH,BUSINESS_BRANCH,E32_PREFLIGHT_BRANCH,E32_RECOVERY_BRANCH,E32_READBACK_BRANCH),"unknown receiver scope")


def base_identity(path,digest,*,business=False):
    readback=os.getenv("GITHUB_REF_NAME")==E32_READBACK_BRANCH
    require(not (business and readback),"readback is base only")
    require_disposable(BUSINESS_BRANCH if business else E32_READBACK_BRANCH if readback else RUNTIME_BRANCH)
    p,_=exact_pins(path,digest)
    return IDENTITY[0],SimpleNamespace(key_sha=p["public_der_sha256"],producer_daemon=p["producer_daemon_id"],
             bom_sha=p["bom_sha256"],archive_sha=p["content_tar_sha256"])


def cold(pins,digest,*,runtime=False,business=False,e32_preflight=False,e32_recovery=False,e32_readback=False):
    require(sum((runtime,business,e32_preflight,e32_recovery,e32_readback))<=1,"ambiguous receiver mode")
    branch=(E32_READBACK_BRANCH if e32_readback else E32_RECOVERY_BRANCH if e32_recovery else E32_PREFLIGHT_BRANCH if e32_preflight else BUSINESS_BRANCH if business
            else RUNTIME_BRANCH if runtime else RECEIVER_BRANCH)
    require_disposable(branch)
    p,_=exact_pins(pins,digest)
    return COLD.readback(SimpleNamespace(key_sha=p["public_der_sha256"],producer_daemon=p["producer_daemon_id"],
                        bom_sha=p["bom_sha256"],archive_sha=p["content_tar_sha256"]),
                        source=IDENTITY[0],producer_run=IDENTITY[1],branch=branch,named_e17=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--authorized-lab",action="store_true",required=True)
    s=p.add_subparsers(dest="op",required=True)
    stage_args=s.add_parser("stage")
    cold_args=s.add_parser("cold")
    modes=cold_args.add_mutually_exclusive_group()
    modes.add_argument("--for-runtime",action="store_true")
    modes.add_argument("--for-business",action="store_true")
    modes.add_argument("--for-e32-preflight",action="store_true")
    modes.add_argument("--for-e32-recovery",action="store_true")
    modes.add_argument("--for-e32-readback",action="store_true")
    for child in (stage_args,cold_args):
        child.add_argument("pins",type=Path)
        child.add_argument("digest")
    for name in ("run","artifacts","zip_dir","root"):
        stage_args.add_argument(name,type=Path)
    a=p.parse_args()
    os.umask(0o077)
    try:
        if a.op=="stage":
            print(json.dumps(stage(a.pins,a.digest,a.run,a.artifacts,a.zip_dir,a.root),sort_keys=True))
        else:
            cold(a.pins,a.digest,runtime=a.for_runtime,business=a.for_business,e32_preflight=a.for_e32_preflight,e32_recovery=a.for_e32_recovery,e32_readback=a.for_e32_readback)
    except (OSError,ValueError,TypeError,KeyError,BadZipFile,subprocess.SubprocessError):
        raise SystemExit("V3_COMMON_COLD_RECEIVER_REJECTED") from None
