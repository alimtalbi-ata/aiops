"""Qualify base LAB health and persistent restart on the exact common OCI candidate."""
import argparse
from http.client import HTTPConnection
import json
import os
from pathlib import Path
from types import SimpleNamespace

from assemble import SERVICES
from common_oci_cold_receiver import COLD, IDENTITY, base_identity
from e17_base_lifecycle import VOLUMES, operate
from e17_lab_status import docker, status
from runtime_payload import read_regular, require

PROJECT="v3-lab-common-1b71a834"

def run(pins, digest):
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
            and named["result"]=="PASS" and named["production_authorized"] is False,
            "foreign signed base render")
    args=(pins,digest)
    def lifecycle(op):
        operate(SimpleNamespace(operation=op,receiver=root,project=PROJECT),common_pins=args)
    def probe():
        report=status(root,PROJECT,common_pins=args)
        require(report["source_sha"]==source and report["base_ready"] is True
                and set(report["services"])==set(SERVICES) and len(SERVICES)==9,
                "signed base services are not healthy")
        ids={n:r["id"] for n,r in report["services"].items()}
        require(len(set(ids.values()))==9,"duplicate container IDs")
        mounts=set()
        for service,cid in ids.items():
            row,=json.loads(docker("inspect","--type","container",cid))
            ports=[(key, host) for key,bindings in (row["NetworkSettings"]["Ports"] or {}).items()
                   for host in (bindings or [])]
            if service=="gamma":
                require(len(ports)==1 and ports[0][1]=={"HostIp":"127.0.0.1","HostPort":"18080"},"foreign GAMMA binding")
            else:
                require(not ports,"unexpected host exposure")
            for m in row["Mounts"]:
                if m["Type"]=="volume":
                    mounts.add(m["Name"])
        require(mounts=={PROJECT+"_"+n for n in VOLUMES},"signed project volumes changed")
        conn=HTTPConnection("127.0.0.1",18080,timeout=8)
        try:
            conn.request("GET","/")
            response=conn.getresponse()
            require(response.status==200,"GAMMA root did not return HTTP 200")
            body=response.read(262145)
            require(0<len(body)<=262144,"invalid GAMMA response")
        finally:
            conn.close()
        require(docker("info","--format","{{.ID}}")==daemon,"daemon changed")
        return {"containers":ids,"volumes":sorted(mounts),"gamma_http":200}
    lifecycle("install")
    fresh=probe()
    lifecycle("stop")
    lifecycle("start")
    after=probe()
    require(fresh==after,"persistent restart recreated or replaced resources")
    receipt={"classification":"V3_COMMON_SIGNED_BASE_INSTALL_RESTART_ONLY","result":"PASS",
             "source_sha":source,"producer_run":IDENTITY[1],"receiver_daemon":daemon,
             "producer_daemon":expected.producer_daemon,"bom_sha256":expected.bom_sha,
             "archive_sha256":expected.archive_sha,"restored_images":24,"initial":fresh,
             "restarted":after,"incident_replayed":False,"functional_qualification":False,
             "production_authorized":False}
    with (root/"common-oci-base-runtime-receipt.json").open("x") as f:
        json.dump(receipt,f,sort_keys=True,indent=2); f.write("\n")

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pins",type=Path)
    parser.add_argument("digest")
    parser.add_argument("--authorized-lab",action="store_true",required=True)
    arg=parser.parse_args()
    os.umask(0o077)
    run(arg.pins,arg.digest)
