"""Check E32 compatibility of the common signed OCI LAB without granting or executing action."""
import argparse
import json
import os
from pathlib import Path
from types import SimpleNamespace
import subprocess

from common_oci_cold_receiver import COLD, E32_PREFLIGHT_BRANCH, IDENTITY, exact_pins, require_disposable
from e32_full_launch_context import prepare_launch_context
from e32_full_owner_imports import MODULES
from e32_cache_receiver_overlay import ROLES
from runtime_payload import read_regular, require

def verify(pins_path,digest):
    require_disposable(E32_PREFLIGHT_BRANCH)
    pins,_=exact_pins(pins_path,digest)
    source,producer,_=IDENTITY
    args=SimpleNamespace(key_sha=pins["public_der_sha256"],producer_daemon=pins["producer_daemon_id"],
                         bom_sha=pins["bom_sha256"],archive_sha=pins["content_tar_sha256"])
    def admit(root,expected):
        require(root==COLD.ROOT and expected is args,"foreign admission input")
        return COLD.admit(root,expected,source=source,named_e17=True)
    cold=SimpleNamespace(ROOT=COLD.ROOT, docker=COLD.docker, admit=admit,
                         SOURCE=source,PRODUCER_RUN=producer)
    seed=json.loads(read_regular(COLD.ROOT/"full-receiver-proof"/"receipt.json",8192))
    print("E32_COMMON_ADMIT_SIGNED_STOCK_AND_PROBE_OWNER",flush=True)
    plan=prepare_launch_context(args,cold,source=source,producer_run=producer,
                                receiver_daemon=seed["receiver_daemon"])
    require(tuple(plan["start_services"])==ROLES
            and plan["owner_import_only"]["modules"]==sorted(MODULES)
            and plan["action_authorized"] is plan["runtime_qualified"] is plan["production_authorized"] is False,
            "unexpected preflight scope")
    # Keep a compact witness, never an executable overlay or one-shot claim.
    result={k:plan[k] for k in ("source_sha","producer_run","bom_sha256","archive_sha256",
                                "signed_support_sha256","signed_compose_sha256","start_services")}
    result.update(classification="V3_COMMON_E32_ADMISSION_PREFLIGHT_ONLY",result="PASS",
                  reviewed_pins_sha256=digest,receiver_daemon=seed["receiver_daemon"],
                  producer_daemon=args.producer_daemon,restored_images=24,
                  owner_modules=sorted(MODULES),owner_network="none",owner_import_only=True,
                  application_containers_started=0,volumes_created=False,claim_created=False,
                  incident_replayed=False,action_authorized=False,remediation_executed=False,
                  production_authorized=False,runtime_qualified=False)
    print(json.dumps(result,sort_keys=True),flush=True)
    with (COLD.ROOT/"common-e32-preflight-receipt.json").open("x") as f:
        json.dump(result,f,sort_keys=True,indent=2);f.write("\n")

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("pins",type=Path)
    p.add_argument("digest")
    p.add_argument("--authorized-lab",action="store_true",required=True)
    a=p.parse_args()
    os.umask(0o077)
    try:
        verify(a.pins,a.digest)
    except (OSError,ValueError,TypeError,KeyError,subprocess.SubprocessError) as err:
        if isinstance(err,ValueError) and str(err) in {
            "Owner probe left state or crossed receivers","incomplete Owner probe",
            "signed runtime is incomplete","foreign Worker boundary","stock must not pre-authorize E32",
            "unexpected signed state or helper","backend must be private","signed Compose changed after admission",
            "foreign or unqualified cold receipt","foreign admitted BOM","wrong full image inventory",
        }:
            raise SystemExit("V3_COMMON_E32_PREFLIGHT_REJECTED: "+str(err)) from None
        raise SystemExit("V3_COMMON_E32_PREFLIGHT_REJECTED: "+type(err).__name__) from None
