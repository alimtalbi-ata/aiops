"""No-incident V2 base install, one GAMMA publication and persistent restart proof."""
import argparse
from datetime import datetime, timezone
from functools import partial
import json
import os
from pathlib import Path
import subprocess
from time import sleep
from types import SimpleNamespace

from assemble import SERVICES
from bind_gamma_v2_status_acceptance import bind,pinned_document,read_json
from cold_gamma_v2_receiver import COLD, RECEIVER_BRANCH
from enterprise_status import collect_bound
from enterprise_status_publish import publish
from e17_base_lifecycle import operate
from e17_lab_status import docker, status
from oci_transport import require, read_bom
from runtime_payload import read_regular, sha
from verify_gamma_status_v2_transport import IDENTITY
from verify_installed_gamma_status import inspect

PROJECT="v3-lab-gamma-v2"

def observe_lifecycle(lifecycle, publication, inspect_phase, clock, pause):
    lifecycle("install")
    stamp=publication()["collected_at"]
    fresh=inspect_phase(stamp,"fresh")
    lifecycle("stop")
    lifecycle("start")
    restarted=inspect_phase(stamp,"fresh")
    require(restarted==fresh,"container, daemon, or publication changed during persistent restart")
    age=(clock()-datetime.fromisoformat(stamp)).total_seconds()
    require(0<=age<300,"snapshot expired before restart measurement")
    pause(302-age)
    expired=inspect_phase(stamp,"expired",fresh)
    return fresh,restarted,expired

def run(pins_file):
    require(os.getenv("GITHUB_ACTIONS")=="true" and os.getenv("RUNNER_ENVIRONMENT")=="github-hosted"
            and os.getenv("GITHUB_REPOSITORY")=="alimtalbi-ata/aiops"
            and os.getenv("GITHUB_REF_NAME")==RECEIVER_BRANCH and os.getenv("GITHUB_RUN_ATTEMPT")=="1"
            and subprocess.check_output(["git","rev-parse","HEAD"],text=True,timeout=10).strip()==os.getenv("GITHUB_SHA")
            and os.getenv("V3_ROOT")==str(COLD.ROOT),"exact disposable V2 receiver required")
    root=COLD.ROOT
    pins=pinned_document(pins_file)
    native=root/"full-receiver-proof"
    cold=read_json(native/"receipt.json")
    images=read_json(native/"cold-images.json")
    raw=read_regular(root/"receiver-inbox"/"bundle"/"full-enterprise-bom.json",1024**2)
    require(sha(raw)==pins["bom_sha256"],"signed BOM changed")
    bom=read_bom(raw)
    require(cold["source_sha"]==pins["source_sha"]==IDENTITY[0]
            and cold["producer_run"]==IDENTITY[1] and cold["application_containers_started"]==0
            and cold["signature_verified"] is True and cold["images"]==cold["restored_manifests"]==len(images)==24
            and cold["receiver_daemon"]==docker("info","--format","{{.ID}}")
            and docker("info","--format","{{.DockerRootDir}}")==str(root/"docker-data"),
            "foreign cold restore")
    select=partial(status,v2_pins=pins_file)
    def collect(r,p):
        data=collect_bound(r,p,base_status=select)
        require(data[0]["base_ready"] is True and data[2]==cold["receiver_daemon"],"base readiness or identity changed")
        return data
    def lifecycle(op):
        return operate(SimpleNamespace(operation=op, receiver=root,project=PROJECT),v2_pins=pins_file)
    def phase(stamp,stage,previous=None):
        return inspect(root,PROJECT,IDENTITY[0],stamp,stage,previous,collector=collect)
    observations=observe_lifecycle(lifecycle,lambda:publish(root,PROJECT,collector=collect),
                                  phase,lambda:datetime.now(timezone.utc),sleep)
    result=bind(pins,cold,images,bom,observations[0],observations[2])
    report={"acceptance":result,"application_services":sorted(SERVICES),
            "fresh":observations[0],"after_stop_start":observations[1],"expired":observations[2],
            "publications":1,"incident_replayed":False,"application_restart_verified":True,
            "production_authorized":False,"functional_qualification":False}
    out=root/"gamma-v2-installed-receipt.json"
    with out.open("x") as f:
        json.dump(report,f,sort_keys=True,indent=2);f.write("\n")
    print(json.dumps(result,sort_keys=True))

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("pins",type=Path)
    p.add_argument("--authorized-lab",action="store_true",required=True)
    a=p.parse_args()
    os.umask(0o077)
    run(a.pins)
