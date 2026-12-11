"""Bind two read-only installed GAMMA observations to the exact V2 cold restore."""
import argparse
from datetime import datetime
import hashlib
import json
from pathlib import Path
import re

from distribution_manifest import read_regular
from oci_transport import FULL_ENTERPRISE_SERVICES, read_bom, require
from verify_gamma_status_v2_transport import IDENTITY, PINS_SHA256

OBS = "V3_INSTALLED_GAMMA_STATUS_OBSERVATION_ONLY"
COLD = "V3_FULL_ENTERPRISE_COLD_OCI_READBACK_ONLY"
SHA = r"sha256:[a-f0-9]{64}"
PAIRED = ("source_sha","project","daemon","gamma_container","gamma_image","snapshot_sha256","collected_at")

def pinned_document(path):
    raw=read_regular(path,65536)
    require(hashlib.sha256(raw).hexdigest()==PINS_SHA256,"changed V2 pins")
    return json.loads(raw)

def read_json(path):
    return json.loads(read_regular(path,65536))

def bind(pins,cold,images,bom,fresh,expired):
    source,run,_=IDENTITY
    require(cold["classification"]==COLD and cold["result"]=="PASS" and
            cold["source_sha"]==bom["source_sha"]==pins["source_sha"]==source and
            cold["producer_run"]==pins["producer_run"]==run and
            cold["producer_daemon"]==pins["producer_daemon_id"] and
            cold["bom_sha256"]==pins["bom_sha256"] and cold["archive_sha256"]==pins["content_tar_sha256"] and
            cold["images"]==cold["restored_manifests"]==24 and cold["application_containers_started"]==0 and
            all(cold[k] is True for k in ("signature_verified","support_verified","sbom_verified")) and
            all(cold[k] is False for k in ("runtime_qualified","cold_install_qualified","product_build","production_authorized")),
            "foreign or incomplete cold receipt")
    daemon=cold["receiver_daemon"]
    require(isinstance(daemon,str) and 1<=len(daemon)<=128 and daemon!=cold["producer_daemon"],"not a cold receiver")
    inventory=bom["images"]
    require(set(inventory)==set(images)==FULL_ENTERPRISE_SERVICES and all(
        images[k]["reference"]==inventory[k]["reference"] and
        images[k]["config_digest"]==inventory[k]["config_digest"] and re.fullmatch(SHA,images[k]["engine_image_id"])
        for k in inventory),"restored images differ from the pinned BOM")
    for row,stage,http in ((fresh,"fresh",200),(expired,"expired",503)):
        require(row["classification"]==OBS and row["stage"]==stage and row["http"]==http and
                row["production_authorized"] is row["functional_qualification"] is False and
                row["source_sha"]==source and row["daemon"]==daemon and
                row["gamma_image"]==images["gamma"]["engine_image_id"] and
                re.fullmatch(r"[a-f0-9]{64}",row["gamma_container"]) and
                re.fullmatch(r"[a-f0-9]{64}",row["snapshot_sha256"]) and
                re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,62}",row["project"]) and
                datetime.fromisoformat(row["collected_at"]).utcoffset() is not None, "foreign GAMMA observation")
    require(all(fresh[k]==expired[k] for k in PAIRED),"publication or installation was replaced")
    return {"classification":"V3_GAMMA_V2_STATUS_BOUND_ACCEPTANCE_ONLY","result":"PASS",
            "source_sha":source,"producer_run":run,"receiver_daemon":daemon,
            "project":fresh["project"],"gamma_container":fresh["gamma_container"],"gamma_image":fresh["gamma_image"],
            "snapshot_sha256":fresh["snapshot_sha256"],"fresh_http":200,"expired_http":503,
            "production_authorized":False,"functional_qualification":False}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("pins","receiver","fresh","expired"):
        p.add_argument(name,type=Path)
    p.add_argument("--authorized-lab",action="store_true",required=True)
    a=p.parse_args()
    try:
        pins=pinned_document(a.pins)
        proof=a.receiver/"full-receiver-proof"
        raw=read_regular(a.receiver/"receiver-inbox"/"bundle"/"full-enterprise-bom.json",1024**2)
        require("sha256:"+hashlib.sha256(raw).hexdigest()==pins["bom_sha256"],"changed signed BOM bytes")
        result=bind(pins,read_json(proof/"receipt.json"),read_json(proof/"cold-images.json"),
                    read_bom(raw),read_json(a.fresh),read_json(a.expired))
        print(json.dumps(result,sort_keys=True))
    except (OSError,ValueError,TypeError,KeyError,AttributeError) as e:
        raise SystemExit("V3_GAMMA_V2_STATUS_PAIR_REFUSED: "+type(e).__name__) from None

if __name__=="__main__":
    main()
