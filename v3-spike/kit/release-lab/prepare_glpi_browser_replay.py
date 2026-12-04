"""Prepare two native GLPI images for capture debugging only. No service is started."""
import argparse
from importlib import import_module
import json
from pathlib import Path
import shutil

from audit_installed_incident_receipts import audit, MAX_ZIP
from qualify_installed_glpi import projection

companion=import_module("assemble-glpi-companion")


def stage(archive, archive_sha, receiver_sha, out):
    with archive.open("rb") as file:
        data=file.read(MAX_ZIP+1)
    proven=audit(data,archive_sha,receiver_sha,glpi=True)
    run,incident,evidence,content=projection(proven,receiver_sha,proven["receiver_daemon"])
    # Compose is the exact pinned companion. No Core, n8n, Worker or other
    # service is pulled, started, copied, or connected in this stage.
    compose=companion.pinned_compose(companion.KIT/"glpi-native.compose.yml")
    receipt={
        "classification":"V3_GLPI_BROWSER_REPLAY_STAGED_ONLY",
        "source_receipt_sha256":archive_sha,"source_receiver_sha":receiver_sha,
        "source_receiver_daemon":proven["receiver_daemon"],
        "source_run_id":run,"source_incident_id":incident,"source_ticket_id":proven["ticket_id"],
        "evidence":evidence,"expected_ticket_text":content,"images":companion.LOCK,
        "full_oci_bundle_required":False,"service_started":False,"browser_started":False,
        "installed_runtime_qualification":False,"production_authorized":False,
    }
    out.mkdir(mode=0o700)
    try:
        (out/"compose.glpi.yml").write_bytes(compose)
        (out/"replay-plan.json").write_text(json.dumps(receipt,sort_keys=True,indent=2)+"\n")
    except OSError:
        shutil.rmtree(out)
        raise
    return receipt


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receipt_archive",type=Path)
    parser.add_argument("new_stage_dir",type=Path)
    parser.add_argument("--receipt-sha256",required=True)
    parser.add_argument("--receiver-sha",required=True)
    args=parser.parse_args()
    print(json.dumps(stage(args.receipt_archive,args.receipt_sha256,args.receiver_sha,args.new_stage_dir),
                     sort_keys=True,indent=2))


if __name__=="__main__":
    main()
