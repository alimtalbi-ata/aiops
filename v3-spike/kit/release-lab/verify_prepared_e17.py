"""Verify the prepared E17 payload and render its signed profile; no Docker."""
import argparse
import hashlib
from importlib import import_module
import json
import os
from pathlib import Path
import stat
from types import SimpleNamespace

from full_enterprise_producer_pins import (
    NAMED_SOURCE, NAMED_RUN, RETAINED_NAMED_PINS_SHA256, read_json, require,
)
from oci_envelope import unpack

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receiver", type=Path)
    parser.add_argument("--qualified-gamma", action="store_true")
    args = parser.parse_args()
    os.umask(0o077)
    try:
        require(os.getuid() != 0, "non-root LAB account required")
        root = args.receiver.absolute()
        info = root.stat()
        require(root.resolve() == root and stat.S_ISDIR(info.st_mode)
                and info.st_uid == os.getuid() and stat.S_IMODE(info.st_mode) == 0o700,
                "private receiver required")
        pin_name = "full-enterprise-19b752ae.json" if args.qualified_gamma else "e17-named-ab91c2c9.json"
        pins = read_json(Path(__file__).resolve().parents[3] / ".github/lab-pins" / pin_name)
        source, run = ("19b752ae6429ca9b847b78ce6b30865d3e87e235", 50346794493) if args.qualified_gamma else (NAMED_SOURCE, NAMED_RUN)
        canonical = json.dumps(pins, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
        require(pins["source_sha"] == pins["producer_checkout_sha"] == source and pins["producer_run"] == run, "wrong delivery identity")
        if not args.qualified_gamma:
            require(hashlib.sha256(canonical.encode()).hexdigest() == RETAINED_NAMED_PINS_SHA256,
                    "unreviewed delivery pins")
        for name in ("receiver-inbox", "receiver-archive"):
            path = root / name
            require(path.is_dir() and not path.is_symlink(), "invalid prepared directory")
        expected = SimpleNamespace(key_sha=pins["public_der_sha256"],
                                   producer_daemon=pins["producer_daemon_id"],
                                   bom_sha=pins["bom_sha256"], archive_sha=pins["content_tar_sha256"])
        cold = import_module("full-enterprise-cold-oci")
        cold.admit(root, expected, source=source, named_e17=True)
        content = root / "full-receiver-content"
        require(not os.path.lexists(content), "content already exists")
        require(not os.path.lexists(root / "named-receiver-profile"), "profile already exists")
        result = unpack(root / "receiver-archive/content.tar", content,
                        expected.archive_sha, expected.bom_sha)
        require(result["source_sha"] == source and result["images"] == 24,
                "wrong payload scope")
        from named_e17_signed_render import main as render
        inbox = root / "receiver-inbox"
        proof = inbox / "proof"
        auth = proof / "auth"
        render(inbox / "bundle", proof / "full-enterprise-support.py",
               auth / "manifest.json", auth / "manifest.sig", auth / "public.der",
               expected.key_sha, source, expected.producer_daemon,
               root / "named-receiver-profile")
    except (OSError, ValueError, TypeError, KeyError):
        raise SystemExit("V3_E17_PREPARED_PAYLOAD_REJECTED") from None
    print(json.dumps({"stage": "SIGNED_OCI_PAYLOAD_VERIFIED_OFFLINE",
                      "source_sha": source, "producer_run": run,
                      "images": 24, "archive_sha256": expected.archive_sha,
                      "bom_sha256": expected.bom_sha, "signature_verified": True,
                      "oci_payload_verified": True, "named_profile_rendered": True, "application_containers_started": 0,
                      "cold_install_qualified": False, "production_authorized": False},
                     sort_keys=True))

if __name__ == "__main__":
    main()
