"""Verify the reviewed named E17 support ZIP offline, before the OCI payload.

No registry, Docker, OCI transport, service, or executable from the ZIP is run.
The audited cold receiver's existing admission function checks the signature,
the signed support, the BOM and the saved SBOM reports.
"""
import argparse
import hashlib
from importlib import import_module
import json
import os
from pathlib import Path
import stat
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import zipfile

from full_enterprise_producer_pins import (
    NAMED_SOURCE, NAMED_RUN, NAMES, RETAINED_NAMED_PINS_SHA256,
    check_zip, read_json, require,
)
from full_enterprise_receiver_stage import extract

cold = import_module("full-enterprise-cold-oci")


def check(pin_path, original, *, qualified_gamma=False):
    pins = read_json(pin_path)
    canonical = json.dumps(pins, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    if qualified_gamma:
        reviewed = read_json(Path(__file__).resolve().parents[3] / ".github/lab-pins/full-enterprise-19b752ae.json")
        require(pins == reviewed, "unreviewed GAMMA delivery pins")
        source, run = "19b752ae6429ca9b847b78ce6b30865d3e87e235", 50346794493
    else:
        require(hashlib.sha256(canonical.encode()).hexdigest() == RETAINED_NAMED_PINS_SHA256,
                "unreviewed delivery pins")
        source, run = NAMED_SOURCE, NAMED_RUN
    row = pins["artifacts"][NAMES[0]]
    args = SimpleNamespace(key_sha=pins["public_der_sha256"],
                           producer_daemon=pins["producer_daemon_id"],
                           bom_sha=pins["bom_sha256"], archive_sha=pins["content_tar_sha256"])
    with TemporaryDirectory(prefix="v3-e17-support-") as work:
        root = Path(work)
        staged = root / "support.zip"
        fd = os.open(original, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as archive_stream, staged.open("xb") as target:
            info = os.fstat(archive_stream.fileno())
            require(stat.S_ISREG(info.st_mode) and info.st_size == row["size_in_bytes"],
                    "wrong original length or type")
            remaining = row["size_in_bytes"]
            while remaining:
                data = archive_stream.read(min(1024**2, remaining))
                require(data, "truncated original")
                target.write(data)
                remaining -= len(data)
            require(not archive_stream.read(1), "original grew while copying")
        check_zip(staged, row)
        extract(staged, root / "receiver-inbox", oci=False)
        signed, support, bom, sbom = cold.admit(root, args, source=source, named_e17=True)
        return {
            "stage": "SIGNED_SUPPORT_VERIFIED_ONLY",
            "source_sha": source, "producer_run": run,
            "support_zip_sha256": row["digest"],
            "statement_sha256": signed["statement_sha256"],
            "bom_sha256": support["bom_sha256"],
            "images_in_bom": len(bom["images"]), "images_in_saved_sbom": len(sbom["images"]),
            "signature_verified": True, "saved_sbom_verified": True,
            "oci_payload_verified": False, "cold_install_qualified": False,
            "application_containers_started": 0, "production_authorized": False,
        }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pins", type=Path)
    parser.add_argument("support_zip", type=Path)
    parser.add_argument("--qualified-gamma", action="store_true")
    args = parser.parse_args()
    try:
        result = check(args.pins, args.support_zip, qualified_gamma=args.qualified_gamma)
    except (OSError, ValueError, TypeError, KeyError, zipfile.BadZipFile):
        raise SystemExit("V3_E17_SIGNED_SUPPORT_REJECTED") from None
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
