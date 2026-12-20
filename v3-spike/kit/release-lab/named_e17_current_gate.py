"""Offline E17 transport gate for the current signed LAB producer.
Does not authorize runtime, modify historical pins or start containers.
"""
from pathlib import Path
import json
import sys
from full_enterprise_producer_pins import (
    read_json, require, verify_qualified_gamma_oci,
)

SOURCE = "e4e006cff5cd36828135a31c550b767aaad444d3"
RUN = 50549280079
RECEIVER = "lab/e17-current-pin-gate-20261220"


def select_runtime_tuple(profile, receiver):
    from full_enterprise_producer_pins import NAMED_SOURCE, NAMED_RUN, NAMED_RECEIVER
    require(profile in ("historical", "current"), "unknown signed profile")
    selected = (SOURCE, RUN, RECEIVER) if profile == "current" else (
        NAMED_SOURCE, NAMED_RUN, NAMED_RECEIVER)
    require(receiver == selected[2], "foreign signed receiver")
    return selected


def verify(pins, run, listing, *, zip_dir, receiver):
    require(receiver == RECEIVER, "foreign receiver")
    require(pins.get("source_sha") == SOURCE and
            pins.get("producer_run") == RUN, "foreign E17 producer")
    require(isinstance(zip_dir, Path) and zip_dir.is_dir(),
            "both original ZIPs required")
    result = verify_qualified_gamma_oci(pins, run, listing, zip_dir=zip_dir)
    require(result["stage"] == "ZIP_BYTES_VERIFIED" and
            result["production_authorized"] is False, "transport gate failed")
    return dict(result, profile="E17_CURRENT_LAB",
                runtime_authorized=False)

# The exact profile digest is also enforced by the current sealed-render CI.
PROFILE_SHA256 = "sha256:ff4cbc53183f5ca2c141def907fbd40dbfa59341a3f1ceac5134048b95b39d58"
PINS_PATH = Path(__file__).resolve().parents[3] / ".github/lab-pins/full-enterprise-e4e006c.json"


def verify_current_runtime_receipts(cold, sealed, daemon):
    """Check current receipt's pinned tuple before the first service launch.

    This is additional to the launcher checks of the local daemon, profile
    bytes, manifests and image identities. It grants no action authority.
    Historical retained mode deliberately does not call this helper.
    """
    pins = read_json(PINS_PATH)
    require(pins["source_sha"] == SOURCE and pins["producer_run"] == RUN,
            "foreign current pin tuple")
    require(type(cold) is dict and type(sealed) is dict, "receipt objects required")
    require(cold.get("classification") == "V3_FULL_ENTERPRISE_COLD_OCI_READBACK_ONLY"
            and cold.get("result") == "PASS"
            and cold.get("source_sha") == SOURCE
            and type(cold.get("producer_run")) is int and cold["producer_run"] == RUN
            and cold.get("producer_daemon") == pins["producer_daemon_id"]
            and cold.get("archive_sha256") == pins["content_tar_sha256"]
            and cold.get("bom_sha256") == pins["bom_sha256"]
            and type(daemon) is str and bool(daemon)
            and cold.get("receiver_daemon") == daemon
            and daemon != pins["producer_daemon_id"],
            "cold receipt does not match reviewed current producer/receiver")
    require(all(type(cold.get(key)) is int and cold[key] == expected
                for key, expected in (("images", 24), ("restored_manifests", 24),
                                      ("application_containers_started", 0)))
            and all(cold.get(key) is True for key in
                    ("signature_verified", "support_verified", "sbom_verified"))
            and all(cold.get(key) is False for key in
                    ("product_build", "cold_install_qualified", "runtime_qualified",
                     "production_authorized")), "cold receipt scope")
    require(sealed.get("classification") == "V3_E17_SIGNED_NAMED_RENDER_ONLY"
            and sealed.get("result") == "PASS"
            and sealed.get("source_sha") == SOURCE
            and sealed.get("bom_sha256") == pins["bom_sha256"]
            and sealed.get("profile_sha256") == PROFILE_SHA256
            and all(sealed.get(key) is False for key in
                    ("cold_install_qualified", "runtime_qualified", "production_authorized")),
            "sealed receipt does not match reviewed current profile")


def main():
    if len(sys.argv) != 6:
        raise SystemExit("usage: named_e17_current_gate.py PINS RUN LISTING ZIP_DIR RECEIVER")
    try:
        result = verify(*(read_json(Path(p)) for p in sys.argv[1:4]),
                        zip_dir=Path(sys.argv[4]), receiver=sys.argv[5])
    except (OSError, ValueError, TypeError, KeyError):
        raise SystemExit("E17_CURRENT_GATE_REJECTED") from None
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
