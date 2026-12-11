"""Exact GAMMA status V2 cold image readback for the C-owned receiver job."""
import argparse
import hashlib
from importlib import import_module
import json
from pathlib import Path
import subprocess
import os
from types import SimpleNamespace

from distribution_manifest import read_regular
from full_enterprise_producer_pins import require
from verify_gamma_status_v2_transport import IDENTITY, PINS_SHA256

COLD = import_module("full-enterprise-cold-oci")
RECEIVER_BRANCH = "archive/v3-oci-gamma-v2-receiver-stage-20261211"

def launch(pins_file):
    require(os.environ.get("GITHUB_ACTIONS")=="true"
            and os.environ.get("RUNNER_ENVIRONMENT")=="github-hosted"
            and os.environ.get("GITHUB_REPOSITORY")=="alimtalbi-ata/aiops"
            and os.environ.get("GITHUB_REF_NAME")==RECEIVER_BRANCH
            and os.environ.get("GITHUB_RUN_ATTEMPT")=="1",
            "exact C-owned disposable receiver required")
    require(subprocess.check_output(["git","rev-parse","HEAD"],text=True,timeout=10).strip()
            ==os.environ.get("GITHUB_SHA"),"receiver checkout changed")
    raw=read_regular(pins_file,65536)
    require(hashlib.sha256(raw).hexdigest()==PINS_SHA256,"changed V2 pins")
    p=json.loads(raw)
    source,run,_=IDENTITY
    require(p["source_sha"]==p["producer_checkout_sha"]==source and p["producer_run"]==run,
            "wrong exact V2 tuple")
    args=SimpleNamespace(key_sha=p["public_der_sha256"],producer_daemon=p["producer_daemon_id"],
                         bom_sha=p["bom_sha256"],archive_sha=p["content_tar_sha256"])
    return COLD.readback(args,source=source,producer_run=run,branch=RECEIVER_BRANCH,named_e17=True)

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("pins",type=Path)
    p.add_argument("--authorized-lab",action="store_true",required=True)
    a=p.parse_args()
    launch(a.pins)
