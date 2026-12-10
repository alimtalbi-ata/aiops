"""Read-only admission of the signed observability overlay; no Docker or startup."""
import argparse
import hashlib
from importlib import import_module
import json
import os
from pathlib import Path
import stat
from types import SimpleNamespace
from full_enterprise_producer_pins import (
    NAMED_SOURCE, RETAINED_NAMED_PINS_SHA256, read_json, require,
)
from runtime_payload import read_regular, safe_path, sha, json_unique
from oci_size_report import GROUPS

HERE = Path(__file__).resolve().parent
ASSETS = import_module("assemble-console-addon").ASSETS

def inspect(root):
    st = root.stat()
    require(os.getuid() != 0 and root.resolve() == root and stat.S_ISDIR(st.st_mode)
            and st.st_uid == os.getuid() and stat.S_IMODE(st.st_mode) == 0o700,
            "private non-root LAB receiver required")
    pins = read_json(HERE.parents[2] / ".github/lab-pins/e17-named-ab91c2c9.json")
    canonical = json.dumps(pins, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    require(hashlib.sha256(canonical.encode()).hexdigest() == RETAINED_NAMED_PINS_SHA256,
            "unreviewed delivery pins")
    expected = SimpleNamespace(key_sha=pins["public_der_sha256"],
                               producer_daemon=pins["producer_daemon_id"],
                               bom_sha=pins["bom_sha256"], archive_sha=pins["content_tar_sha256"])
    signed, _, bom, _ = import_module("full-enterprise-cold-oci").admit(
        root, expected, source=NAMED_SOURCE, named_e17=True)
    bundle = root / "receiver-inbox" / "bundle"
    raw = read_regular(safe_path(bundle, "console-distribution-manifest.json"))
    require(sha(raw) == signed["statement"]["support_manifest_sha256"], "support changed")
    files = json_unique(raw)["files"]
    def sealed(name):
        data = read_regular(safe_path(bundle, name))
        require(sha(data)[7:] == files[name], "unsealed support: " + name)
        return data
    profile = json_unique(sealed("compose.consoles.yml"))
    roles = GROUPS["observability"]
    require(set(profile["services"]) == roles, "unexpected observability service set")
    for role, service in profile["services"].items():
        require(service["image"] == bom["images"][role]["reference"]
                and not service.get("privileged") and "build" not in service
                and not service.get("network_mode"), "unsafe image binding: " + role)
        require(all(isinstance(port, str) and port.startswith("127.0.0.1:")
                    for port in service.get("ports", [])), "non-loopback port")
    asset_hashes = {name: sha(sealed(name)) for name in ASSETS}
    return {"classification": "V3_SIGNED_OBSERVABILITY_PREFLIGHT_ONLY",
            "source_sha": NAMED_SOURCE, "bom_sha256": expected.bom_sha,
            "profile_sha256": sha(sealed("compose.consoles.yml")),
            "services": sorted(roles), "assets": asset_hashes,
            "docker_checked": False, "runtime_qualified": False,
            "production_authorized": False}

if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("receiver", type=Path)
    args = p.parse_args()
    try:
        print(json.dumps(inspect(args.receiver.absolute()), sort_keys=True, indent=2))
    except (OSError, ValueError, TypeError, KeyError) as error:
        raise SystemExit("V3_OBSERVABILITY_PREFLIGHT_REJECTED: " + type(error).__name__) from None
