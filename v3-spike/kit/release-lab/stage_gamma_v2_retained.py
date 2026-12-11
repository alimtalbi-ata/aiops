"""Admit the two reviewed V2 originals offline without GitHub API or Docker."""
import argparse
import hashlib
from pathlib import Path
import json
import os
import stat
from zipfile import BadZipFile
from importlib import import_module

from full_enterprise_producer_pins import NAMES, check_zip, require
from full_enterprise_receiver_stage import _stage_verified
from gamma_v2_base_identity import base_identity
from runtime_payload import read_regular
from verify_gamma_status_v2_transport import IDENTITY, PINS_SHA256

COLD=import_module("full-enterprise-cold-oci")
HERE=Path(__file__).resolve().parent


def private_dir(path):
    s=path.lstat()
    require(path.is_absolute() and path.resolve()==path and stat.S_ISDIR(s.st_mode)
            and s.st_uid==os.getuid() and stat.S_IMODE(s.st_mode)==0o700,"private absolute directory required")


def check_originals(zip_dir, pins):
    require(set(pins["artifacts"]) == set(NAMES),"unexpected reviewed ZIP inventory")
    for n in NAMES:
        check_zip(zip_dir/(n+".zip"),pins["artifacts"][n])


def stage(pins_file,zip_dir,root):
    require(os.getuid()!=0,"non-root LAB required")
    private_dir(zip_dir)
    private_dir(root)
    require(root not in zip_dir.parents and zip_dir not in root.parents and zip_dir != root,
            "originals and receiver must be separate")
    raw=read_regular(pins_file,65536)
    require(hashlib.sha256(raw).hexdigest()==PINS_SHA256,"changed reviewed pins")
    pins=json.loads(raw)
    source,expected=base_identity(HERE.parents[2]/".github/lab-pins/e17-named-ab91c2c9.json",v2_pins=pins_file)
    require(source==IDENTITY[0] and pins["producer_run"]==IDENTITY[1],"foreign retained tuple")
    check_originals(zip_dir,pins)
    result={"classification":"V3_GAMMA_V2_OFFLINE_RETAINED_ORIGINALS_ONLY",
            "source_sha":source,"producer_run":IDENTITY[1],"stage":"REVIEWED_ORIGINALS_HASHED",
            "artifact_ids":{k:pins["artifacts"][k]["id"] for k in NAMES},
            "live_github_metadata_checked":False,"docker_started":False,
            "cold_install_qualified":False,"production_authorized":False}
    _stage_verified(zip_dir,root,result)
    _,proof,bom,_=COLD.admit(root,expected,source=source,named_e17=True)
    require(proof["images"]==len(bom["images"])==24,"signed inventory")
    # The archive's exact reviewed ZIP digest binds its only TAR member. Verify
    # the signed raw TAR digest as well before returning an admitted receiver.
    tar=root/"receiver-archive"/"content.tar"
    check_zip(tar,{"size_in_bytes":3523973120,"digest":expected.archive_sha})
    result.update(stage="SIGNED_RECEIVER_STAGED_WITHOUT_DOCKER",images=24,
                  bom_sha256=expected.bom_sha,archive_sha256=expected.archive_sha,
                  signature_verified=True,sbom_verified=True)
    return result


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("pins","zip_dir","root"):
        p.add_argument(name,type=Path)
    p.add_argument("--authorized-lab",action="store_true",required=True)
    a=p.parse_args()
    os.umask(0o077)
    try:
        print(json.dumps(stage(a.pins,a.zip_dir,a.root),sort_keys=True))
    except (OSError,ValueError,TypeError,KeyError,BadZipFile,NotImplementedError):
        raise SystemExit("V2_OFFLINE_RETAINED_REJECTED; keep originals, inspect or discard this disposable staging directory") from None
