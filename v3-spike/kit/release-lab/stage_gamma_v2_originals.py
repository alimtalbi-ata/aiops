"""Stage the two exact OCI/GAMMA V2 originals; never run Docker or start services."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import stat
from zipfile import BadZipFile

from full_enterprise_producer_pins import _verify_for_exact_producer, read_json, require
from full_enterprise_receiver_stage import _stage_verified
from verify_gamma_status_v2_transport import IDENTITY, PINS_SHA256

def stage(pins_file, run_file, listing_file, zip_dir, root):
    root_stat=root.stat()
    require(root.resolve()==root and stat.S_ISDIR(root_stat.st_mode)
            and root_stat.st_uid==os.getuid() and stat.S_IMODE(root_stat.st_mode)==0o700,
            "private absolute receiver root required")
    with pins_file.open("rb") as f:
        raw=f.read(65536)
    require(hashlib.sha256(raw).hexdigest()==PINS_SHA256,"changed V2 pins")
    run=read_json(run_file)
    require(run.get("workflow_id")==445877760,"wrong V2 producer workflow")
    verified=_verify_for_exact_producer(json.loads(raw),run,read_json(listing_file),IDENTITY,zip_dir=zip_dir)
    require(verified["stage"]=="ZIP_BYTES_VERIFIED","both original ZIPs required")
    return _stage_verified(zip_dir,root,verified)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("pins","run","artifacts","zip_dir","root"):
        p.add_argument(name,type=Path)
    a=p.parse_args()
    os.umask(0o077)
    try:
        # A separate admission step must verify the signature, BOM and TAR.
        result=stage(a.pins,a.run,a.artifacts,a.zip_dir,a.root)
        print(json.dumps({**result,"stage":"V2_ORIGINALS_STAGED_ONLY","docker_started":False,
                          "cold_install_qualified":False},sort_keys=True))
    except (OSError,ValueError,TypeError,KeyError,BadZipFile,NotImplementedError):
        raise SystemExit("V2_RECEIVER_STAGING_REJECTED") from None

if __name__=="__main__":
    main()
