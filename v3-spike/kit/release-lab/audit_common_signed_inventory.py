"""Audit the retained signed d482ff84 LAB inventory. Never emit a product BOM."""
import argparse
import hashlib
import json
from pathlib import Path
import tempfile
from zipfile import ZipFile

from distribution_manifest import FULL_ENTERPRISE_CLASSIFICATION, verify
from product_topology_candidate import RUNTIME, QUALIFICATION, document, read, require, sha
from product_topology_compose import validate

SOURCE = "d482ff8405a3acca208f6e854a6483528a4c061a"
PINS_SHA = "sha256:ccb35f987dfccd1e21271c55b730233802fd36e32029504161b330499c7e609e"
QA_EXTRA = frozenset(("enterprise-browser", "enterprise-owner"))
APPLIANCES = frozenset(("alertmanager","glpi","glpi-db","grafana","mattermost","mattermost-callback",
                       "mattermost-db","n8n","n8n-intake","prometheus","temporal-ui"))


def audit(zip_path, pin_path):
    pin_raw=pin_path.read_bytes()
    require(sha(pin_raw)==PINS_SHA,"reviewed pin differs")
    pins=document(pin_raw)
    require(pins["source_sha"]==pins["producer_checkout_sha"]==SOURCE and pins["producer_run"]==48977570435,
            "wrong exact source or run")
    artifact=pins["artifacts"]["v3-full-enterprise-release-signed-producer"]
    with zip_path.open("rb") as f:
        require(zip_path.stat().st_size==artifact["size_in_bytes"],"wrong producer artifact size")
        require("sha256:"+hashlib.file_digest(f,"sha256").hexdigest()==artifact["digest"],"wrong producer artifact digest")
        f.seek(0)
        with ZipFile(f) as z:
            return _checked(z,pins,artifact)


def _checked(z,pins,artifact):
    with tempfile.TemporaryDirectory() as tmp:
        auth=Path(tmp)
        for name in ("manifest.json","manifest.sig","public.der"):
            (auth/name).write_bytes(read(z,"proof/auth/"+name))
        verified=verify(auth/"manifest.json",auth/"manifest.sig",auth/"public.der",
                        pins["public_der_sha256"],SOURCE,pins["producer_daemon_id"],
                        classification=FULL_ENTERPRISE_CLASSIFICATION)
    statement=document(read(z,"proof/auth/manifest.json"))
    require(statement["archive_sha256"]==pins["content_tar_sha256"] and statement["bom_sha256"]==pins["bom_sha256"]
            and statement["production_authorized"] is False,"signed distribution pin mismatch")
    sources={"bom":read(z,"proof/image-bom.json"),"index":read(z,"proof/sbom/index.json"),
             "support":read(z,"bundle/console-distribution-manifest.json")}
    for label,key in (("bom","bom_sha256"),("index","sbom_index_sha256"),("support","support_manifest_sha256")):
        require(sha(sources[label])==statement[key],"signed member mismatch: "+label)
    bom,index,support=(document(sources[n]) for n in ("bom","index","support"))
    require(all(x["source_sha"]==SOURCE and x["production_authorized"] is False for x in (bom,index,support)),
            "inconsistent source or authorization")
    compose=read(z,"bundle/compose.yml")
    runtime_raw=read(z,"bundle/image-bom.json")
    for p,b in (("compose.yml",compose),("image-bom.json",runtime_raw)):
        require(sha(b)=="sha256:"+support["files"][p],"support member mismatch: "+p)
    runtime_doc=document(runtime_raw)
    require(runtime_doc["source_sha"]==SOURCE and runtime_doc["production_authorized"] is False,"runtime BOM scope")
    full=bom["images"]
    require(set(full)==set(index["images"])==RUNTIME | QUALIFICATION | QA_EXTRA | APPLIANCES
            and set(runtime_doc["images"])==RUNTIME and index["bom_sha256"]==statement["bom_sha256"]
            and index["vulnerability_scan"]=="NOT_RUN","unexpected distribution inventory")
    inventory={}
    for name,row in sorted(full.items()):
        entry=index["images"][name]
        require(all(entry[k]==row[k] for k in ("reference","manifest_digest","config_digest","engine_image_id"))
                and row["os"]=="linux" and row["architecture"]=="amd64","image identity mismatch: "+name)
        require(sha(read(z,"proof/sbom/"+name+".spdx.json"))==entry["report_sha256"],"SPDX hash mismatch: "+name)
        if name in RUNTIME:
            require(runtime_doc["images"][name]==row,"runtime BOM drift: "+name)
        scope=("RUNTIME" if name in RUNTIME else "V2_QUALIFICATION_ONLY" if name in QUALIFICATION
               else "LAB_QA_EXTRA" if name in QA_EXTRA else "LAB_APPLIANCE")
        inventory[name]={"scope":scope,**row,"spdx_sha256":entry["report_sha256"],"packages":entry["packages"]}
    boundary=validate(compose.decode(),runtime_doc["images"],named_e17_schema=True)
    return {"classification":"V3_PINNED_LAB_INVENTORY_NOT_PRODUCT_BOM","source_sha":SOURCE,
            "result":"PASS_SIGNED_LAB_INVENTORY","artifact":{"id":artifact["id"],"sha256":artifact["digest"]},
            "signature":verified,"counts":{"runtime":len(RUNTIME),"v2_qualification":len(QUALIFICATION),
                                           "lab_extra_qa":len(QA_EXTRA),"lab_appliance":len(APPLIANCES)},
            "base_compose":boundary,"images":inventory,"vulnerability_scan":"NOT_RUN",
            "image_layers_checked_by_this_audit":False,"registry_verified_by_this_audit":False,
            "product_bom":"NOT_QUALIFIED","production_authorized":False}


if __name__ == "__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("producer_zip",type=Path)
    ap.add_argument("reviewed_pins",type=Path)
    args=ap.parse_args()
    print(json.dumps(audit(args.producer_zip,args.reviewed_pins),indent=2,sort_keys=True))
