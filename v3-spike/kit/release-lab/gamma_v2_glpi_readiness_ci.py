"""LAB-only proof of signed GLPI availability linked to the exact V2 receiver."""
import argparse
from pathlib import Path
import json
import os
from time import monotonic, sleep
from types import SimpleNamespace

from assemble import SERVICES
from bind_gamma_v2_status_acceptance import read_json
from cold_gamma_v2_receiver import COLD
from e17_lab_status import docker
from gamma_v2_base_identity import base_identity
from gamma_v2_n8n_readiness_ci import ROLES as N8N, counts, run as run_n8n
from gamma_v2_observability_ci import PORTS, PROJECT, snapshot
from glpi_http_probe import probe_glpi_http
from glpi_lab_lifecycle import operate
from oci_transport import require
from runtime_payload import json_unique, read_regular, safe_path, sha
from verify_gamma_status_v2_transport import IDENTITY

HERE=Path(__file__).resolve().parent
PORT=18081
ROLES={"db":"glpi-db","glpi":"glpi"}


def admit(root, pins, *, common_pins=None):
    from common_oci_business_scope import common_profile
    require(common_pins is None or pins is None,"ambiguous profile")
    source,expected=common_profile(common_pins) if common_pins else base_identity(HERE.parents[2]/".github/lab-pins/e17-named-ab91c2c9.json",v2_pins=pins)
    signed,_,bom,_=COLD.admit(root,expected,source=source,named_e17=True)
    inbox=root/"receiver-inbox"/"bundle"
    raw=read_regular(safe_path(inbox,"console-distribution-manifest.json"))
    require(sha(raw)==signed["statement"]["support_manifest_sha256"],"foreign support")
    profile=read_regular(safe_path(inbox,"compose.glpi.yml"))
    require(sha(profile)[7:]==json_unique(raw)["files"]["compose.glpi.yml"],"unsigned GLPI profile")
    services=json_unique(profile)["services"]
    require(set(services)==set(ROLES),"wrong GLPI inventory")
    for role,svc in services.items():
        require(svc["image"]==bom["images"][ROLES[role]]["reference"] and
                not any(svc.get(k) for k in ("privileged","build","network_mode")),"foreign GLPI profile")
    require(not services["db"].get("ports") and len(services["glpi"]["ports"])==1
            and services["glpi"]["ports"][0].startswith("127.0.0.1:"),"wrong GLPI port scope")
    return sha(profile)


def confirm_binding(report,images):
    for role,bom_role in ROLES.items():
        cid=report["services"][role]["id"]
        row,=json.loads(docker("inspect","--type","container",cid))
        labels=row["Config"]["Labels"]
        require(row["Id"]==cid and labels.get("com.docker.compose.project")==PROJECT+"-glpi"
                and labels.get("com.docker.compose.service")==role and row["State"]["Running"] is True
                and row["Image"]==images[bom_role]["engine_image_id"]
                and row["Config"]["Image"]==images[bom_role]["reference"],"foreign GLPI container")
        active={k:v for k,v in (row["NetworkSettings"]["Ports"] or {}).items() if v}
        if role=="db":
            require(not active,"database exposed")
        else:
            require(set(active)=={"80/tcp"} and active["80/tcp"]==[{"HostIp":"127.0.0.1","HostPort":str(PORT)}],
                    "foreign GLPI host binding")


def run(pins, *, common_pins=None):
    from common_oci_cold_receiver import IDENTITY as COMMON
    identity=COMMON if common_pins else IDENTITY
    historical=None if common_pins else pins
    root=COLD.ROOT
    profile=admit(root,historical,common_pins=common_pins)
    run_n8n(historical,common_pins=common_pins)  # includes the exact official branch, CI and same-daemon gate
    cold=read_json(root/"full-receiver-proof"/"receipt.json")
    images=read_json(root/"full-receiver-proof"/"cold-images.json")
    daemon=cold["receiver_daemon"]
    roles=set(SERVICES)|set(PORTS)|N8N
    before=snapshot(images,roles,daemon)
    before_counts=counts(before["postgres"][0])
    def lifecycle(op,port=None):
        return operate(SimpleNamespace(operation=op,receiver=root,project=PROJECT,module="glpi",
                                       port=port,binding_dir=None),v2_pins=historical,common_pins=common_pins)
    starts=lifecycle("enable",PORT)
    confirm_binding(starts,images)
    cutoff=monotonic()+80
    while monotonic()<cutoff:
        http=probe_glpi_http(PORT)
        if http["http_verified"]:
            break
        sleep(3)
    else:
        raise ValueError("signed GLPI HTTP did not respond")
    latest=lifecycle("status")
    confirm_binding(latest,images)
    require({k:v["id"] for k,v in starts["services"].items()} ==
            {k:v["id"] for k,v in latest["services"].items()},"GLPI container recreated")
    require(before==snapshot(images,roles,daemon),"existing container changed")
    after_counts=counts(before["postgres"][0])
    require(after_counts==before_counts,"unexpected Core database writes")
    report={"classification":"V3_SIGNED_GLPI_HTTP_REACHABILITY_ONLY","source_sha":identity[0],
            "receiver_daemon":daemon,"profile_sha256":profile,"http":http,
            "loopback_only":True,"database_host_ports":0,"previous_containers_preserved":len(roles),
            "glpi_containers_preserved":len(ROLES),"core_counts_before":before_counts,
            "core_counts_after":after_counts,"ticket_created":False,"workflow_executed":False,
            "incident_replayed":False,"functional_qualification":False,"production_authorized":False}
    with (root/"gamma-v2-glpi-readiness-receipt.json").open("x") as f:
        json.dump(report,f,indent=2,sort_keys=True)
    print(json.dumps(report,sort_keys=True))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("pins",type=Path)
    p.add_argument("--authorized-lab",action="store_true",required=True)
    a=p.parse_args()
    os.umask(0o077)
    run(a.pins)
