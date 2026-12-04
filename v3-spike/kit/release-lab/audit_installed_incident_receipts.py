"""Audit downloaded CI receipts offline; no install, network, or incident execution."""
import argparse
from hashlib import sha256
import io
import json
from pathlib import Path
import re
from zipfile import ZipFile

from verify_installed_n8n_binding import verify_binding

MAX_ZIP = 256 * 1024
MAX_FLAT = 1024 * 1024
TECHNICAL_SOURCE = "5d2c44a6fbf96bd6f5b4ebcd6042f69cd201c9a6"
TECHNICAL_ARCHIVE = "sha256:41856b3f043e54d9318a4e21c030b1447a910d1166178052528fa62830c4e6c8"


def require(condition, label):
    if not condition:
        raise ValueError(label)


def unique_pairs(items):
    result = {}
    for key,value in items:
        require(key not in result, "duplicate JSON key")
        result[key]=value
    return result


def audit(data, expected_zip_sha, receiver_sha, *, glpi=False):
    require(re.fullmatch(r"[a-f0-9]{64}",expected_zip_sha) and
            0<len(data)<=MAX_ZIP and sha256(data).hexdigest()==expected_zip_sha, "archive identity")
    with ZipFile(io.BytesIO(data)) as archive:
        entries=archive.infolist()
        names=[x.filename for x in entries]
        require(len(names)<=32 and len(names)==len(set(names))
                and all(re.fullmatch(r"[a-z0-9][a-z0-9-]*\.json",name) for name in names)
                and sum(info.file_size for info in entries)<=MAX_FLAT, "invalid receipt archive members")
        require(archive.testzip() is None, "invalid receipt CRC")
        def read(name):
            require(name in names, "missing receipt: "+name)
            value=json.loads(archive.read(name),object_pairs_hook=unique_pairs)
            require(type(value) is dict, "receipt object required")
            return value
        technical=read("receipt.json")
        startup=read("business-startup.json")
        gamma=read("installed-incident.json")
        n8n=read("installed-n8n.json")
        joined=read("installed-incident-binding.json")
        require("cold-startup-failure.json" not in names,"conflicting startup failure")
        require(technical.get("classification")=="V3_TECHNICAL_CONSOLE_COLD_RECEIVER"
                and technical.get("result")=="PASS" and technical.get("source_sha")==TECHNICAL_SOURCE
                and technical.get("archive_sha256")==TECHNICAL_ARCHIVE
                and technical.get("images")==technical.get("containers")==13
                and technical.get("product_build") is False
                and technical.get("production_authorized") is False, "wrong signed technical baseline")
        daemon=technical.get("receiver_daemon")
        require(startup.get("classification")=="V3_OCI_BUSINESS_STARTUP_ONLY" and startup.get("result")=="PASS"
                and startup.get("receiver_daemon")==daemon and startup.get("technical_containers")==13
                and startup.get("addon_containers")==7 and startup.get("technical_ids_unchanged") is True
                and startup.get("execution_submitted") is False
                and startup.get("production_authorized") is False, "unverified business startup")
        computed=verify_binding(gamma,n8n,receiver_sha=receiver_sha,receiver_daemon=daemon)
        require(joined==computed, "published binding differs from recomputed binding")
        require(all(re.fullmatch(r"EVD-[A-F0-9]{16}",eid) for eid in joined["evidence"]), "noncanonical evidence ids")
        result=dict(joined,archive_sha256=expected_zip_sha,technical_containers=13,addon_containers=7,
                    glpi_verified=False)
        if glpi:
            ticket=read("installed-glpi.json")
            require(ticket.get("classification")=="V3_INSTALLED_GLPI_SYNTHETIC_PROJECTION"
                    and ticket.get("result")=="PASS"
                    and all(ticket.get(k)==joined[k] for k in (
                        "receiver_sha","receiver_daemon","run_id","incident_id","evidence"))
                    and ticket.get("native_fixture_created") is True and ticket.get("rest_readback_unchanged") is True
                    and ticket.get("copilot_followup_posted") is False
                    and ticket.get("execution_submitted") is False and ticket.get("production_authorized") is False
                    and type(ticket.get("ticket_id")) is int and ticket["ticket_id"]>0,
                    "GLPI receipt does not match installed incident")
            result.update(glpi_verified=True,ticket_id=ticket["ticket_id"])
        return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive",type=Path)
    parser.add_argument("--zip-sha256",required=True)
    parser.add_argument("--receiver-sha",required=True)
    parser.add_argument("--glpi",action="store_true",help="require a matching real GLPI receipt")
    args=parser.parse_args()
    with args.archive.open("rb") as f:
        data=f.read(MAX_ZIP+1)
    print(json.dumps(audit(data,args.zip_sha256,args.receiver_sha,glpi=args.glpi),sort_keys=True,indent=2))


if __name__=="__main__":
    main()
