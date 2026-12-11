"""Reconstruct the retained common LAB receiver without Actions metadata or Docker."""
import argparse
from importlib import import_module
import json
import os
from pathlib import Path
from types import SimpleNamespace
from zipfile import BadZipFile

from common_oci_cold_receiver import IDENTITY, LINEAGE, checked_lineage, exact_pins
from full_enterprise_producer_pins import NAMES, check_zip, require
from full_enterprise_receiver_stage import _stage_verified
from stage_gamma_v2_retained import private_dir

COLD=import_module("full-enterprise-cold-oci")

def stage(pins_file,digest,zip_dir,root):
    require(os.getuid()!=0,"non-root LAB required")
    private_dir(zip_dir)
    private_dir(root)
    require(root not in zip_dir.parents and zip_dir not in root.parents and zip_dir!=root,
            "originals and receiver must be separate")
    pins,lineage=exact_pins(pins_file,digest)
    require(set(pins["artifacts"])==set(NAMES) and
            {p.name for p in zip_dir.iterdir()}=={name+".zip" for name in (*NAMES,LINEAGE)},
            "unexpected retained input inventory")
    for n in NAMES:
        check_zip(zip_dir/(n+".zip"),pins["artifacts"][n])
    checked_lineage(zip_dir,lineage)
    expected=SimpleNamespace(key_sha=pins["public_der_sha256"],producer_daemon=pins["producer_daemon_id"],
                             bom_sha=pins["bom_sha256"],archive_sha=pins["content_tar_sha256"])
    source,run,_=IDENTITY
    result={"classification":"V3_COMMON_OCI_OFFLINE_SIGNED_STAGE_ONLY","stage":"REVIEWED_ORIGINALS_HASHED",
            "source_sha":source,"producer_run":run,"producer_lineage_verified":True,
            "artifact_ids":{**{n:pins["artifacts"][n]["id"] for n in NAMES},LINEAGE:lineage["id"]},
            "live_github_metadata_checked":False,"docker_started":False,
            "cold_install_qualified":False,"production_authorized":False}
    _stage_verified(zip_dir,root,result)
    _,proof,bom,_=COLD.admit(root,expected,source=source,named_e17=True)
    require(proof["images"]==len(bom["images"])==24,"signed inventory")
    tar=root/"receiver-archive"/"content.tar"
    check_zip(tar,{"size_in_bytes":tar.stat().st_size,"digest":expected.archive_sha})
    result.update(stage="SIGNED_RECEIVER_STAGED_WITHOUT_DOCKER",images=24,
                  bom_sha256=expected.bom_sha,archive_sha256=expected.archive_sha,
                  signature_verified=True,sbom_verified=True)
    return result

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("pins",type=Path)
    p.add_argument("digest")
    p.add_argument("zip_dir",type=Path)
    p.add_argument("root",type=Path)
    p.add_argument("--authorized-lab",action="store_true",required=True)
    a=p.parse_args()
    os.umask(0o077)
    try:
        print(json.dumps(stage(a.pins,a.digest,a.zip_dir,a.root),sort_keys=True))
    except (OSError,ValueError,TypeError,KeyError,BadZipFile,NotImplementedError):
        raise SystemExit("V3_COMMON_OCI_OFFLINE_STAGE_REJECTED; retain original archives") from None
