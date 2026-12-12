"""One non-remediating Storage P2b proof on the exact signed, disposable LAB."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
from types import SimpleNamespace

from assemble import SERVICES
from common_oci_cold_receiver import COLD, IDENTITY, STORAGE_RUNTIME_BRANCH, base_identity
from e17_base_lifecycle import operate
from e17_lab_status import docker, status
from runtime_payload import read_regular, require

PROJECT="v3-lab-common-storage-1b71a834"
NODE=Path(__file__).resolve().parents[1]/"san-sim"/"storage-p2b-signed-joined.mjs"


def run(pins,digest):
    require(os.getenv("GITHUB_REF_NAME")==STORAGE_RUNTIME_BRANCH,"storage receiver only")
    source,expected=base_identity(pins,digest)
    root=COLD.ROOT
    require(os.getenv("V3_ROOT")==str(root),"unexpected receiver root")
    cold=json.loads(read_regular(root/"full-receiver-proof"/"receipt.json",65536))
    daemon=docker("info","--format","{{.ID}}")
    require(cold["source_sha"]==source and cold["producer_run"]==IDENTITY[1]
            and cold["receiver_daemon"]==daemon!=expected.producer_daemon
            and cold["bom_sha256"]==expected.bom_sha and cold["archive_sha256"]==expected.archive_sha
            and cold["result"]=="PASS" and cold["classification"]=="V3_FULL_ENTERPRISE_COLD_OCI_READBACK_ONLY"
            and cold["images"]==cold["restored_manifests"]==24
            and all(cold[k] is True for k in ("signature_verified","sbom_verified","support_verified"))
            and cold["application_containers_started"]==0 and cold["production_authorized"] is False
            and docker("info","--format","{{.DockerRootDir}}")==str(root/"docker-data"),
            "foreign cold restore")
    named=json.loads(read_regular(root/"named-receiver-profile"/"receipt.json",65536))
    require(named["classification"]=="V3_E17_SIGNED_NAMED_RENDER_ONLY"
            and named["source_sha"]==source and named["bom_sha256"]==expected.bom_sha
            and named["result"]=="PASS" and named["production_authorized"] is False
            and not docker("container","ls","-aq"),"foreign base render or receiver not fresh")
    args=(pins,digest)

    def snapshot():
        report=status(root,PROJECT,common_pins=args)
        require(report["source_sha"]==source and report["base_ready"] is True
                and set(report["services"])==set(SERVICES) and len(SERVICES)==9,
                "signed base services are not healthy")
        ids={n:r["id"] for n,r in report["services"].items()}
        require(len(set(ids.values()))==9 and set(docker("container","ls","--no-trunc","-aq").splitlines())
                ==set(ids.values()),"foreign receiver services")
        for service,cid in ids.items():
            row,=json.loads(docker("inspect","--type","container",cid))
            ports=[host for bindings in (row["NetworkSettings"]["Ports"] or {}).values()
                   for host in (bindings or [])]
            require(ports==([{"HostIp":"127.0.0.1","HostPort":"18080"}] if service=="gamma" else []),
                    "unexpected host exposure")
        require(docker("info","--format","{{.ID}}")==daemon,"daemon changed")
        return ids

    operate(SimpleNamespace(operation="install",receiver=root,project=PROJECT),common_pins=args)
    before=snapshot()
    path=root/"storage-p2b-joined-result.json"
    subprocess.run(["node",str(NODE),before["core"],before["evidence"],str(path)],
                   timeout=120,check=True)
    require(before==snapshot(),"receiver changed during storage recipe")
    content=read_regular(path,65536)
    stage=json.loads(content)
    require(stage["classification"]=="V3_COMMON_SIGNED_STORAGE_P2B_LAB_ONLY"
            and stage["production_authorized"] is False and stage["remediation_executed"] is False,
            "result scope differs")
    final=dict(stage,result="PASS",source_sha=source,receiver_checkout=os.getenv("GITHUB_SHA"),
               producer_run=IDENTITY[1],receiver_daemon=daemon,bom_sha256=expected.bom_sha,
               archive_sha256=expected.archive_sha,restored_images=24,services_unchanged=9,
               result_sha256=hashlib.sha256(content).hexdigest(),
               l4_qualified=False,production_authorized=False)
    with (root/"storage-p2b-signed-receipt.json").open("x") as f:
        json.dump(final,f,sort_keys=True)
        f.write("\n")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("pins",type=Path)
    p.add_argument("digest")
    p.add_argument("--authorized-lab",action="store_true",required=True)
    a=p.parse_args()
    os.umask(0o077)
    run(a.pins,a.digest)
