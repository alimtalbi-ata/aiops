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
