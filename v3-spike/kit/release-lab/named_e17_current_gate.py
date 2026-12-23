"""Offline E17 transport gate for the current signed LAB producer.
Does not authorize runtime, modify historical pins or start containers.
"""
from pathlib import Path
import json
import sys
from full_enterprise_producer_pins import (
    read_json, require, verify_qualified_gamma_oci,
)

SOURCE = "7b3b9c0b1d9d72a3209e8c60ccc960030e2e4c94"
RUN = 50677159799
RECEIVER = "lab/e17-1140-receiver-20261221"
CONVERGED_SOURCE = "628ff586c1acfba02b197a5f92c9bfa1ce9cb930"
CONVERGED_RUN = 51316178003
CONVERGED_RECEIVER = "lab/e17-gamma-converged-receiver-20261223"


RECOVERY_RECEIVER = "lab/e17-named-recovery-20261223"


def select_runtime_tuple(profile, receiver):
    from full_enterprise_producer_pins import NAMED_SOURCE, NAMED_RUN, NAMED_RECEIVER
    profiles = {"current": (SOURCE, RUN, RECEIVER),
                "historical": (NAMED_SOURCE, NAMED_RUN, NAMED_RECEIVER),
                "converged": (CONVERGED_SOURCE, CONVERGED_RUN, CONVERGED_RECEIVER),
                "recovery": (CONVERGED_SOURCE, CONVERGED_RUN, RECOVERY_RECEIVER)}
    require(profile in profiles, "unknown signed profile")
    selected = profiles[profile]
    require(receiver == selected[2], "foreign signed receiver")
    return selected


def check_identity(pins, receiver):
    identities = {RECEIVER: (SOURCE, RUN),
                  CONVERGED_RECEIVER: (CONVERGED_SOURCE, CONVERGED_RUN),
                  RECOVERY_RECEIVER: (CONVERGED_SOURCE, CONVERGED_RUN)}
    require(receiver in identities, "foreign receiver")
    require((pins.get("source_sha"), pins.get("producer_run")) == identities[receiver],
            "foreign E17 producer")


def verify(pins, run, listing, *, zip_dir, receiver):
    check_identity(pins, receiver)
    require(isinstance(zip_dir, Path) and zip_dir.is_dir(),
            "both original ZIPs required")
    result = verify_qualified_gamma_oci(pins, run, listing, zip_dir=zip_dir)
    require(result["stage"] == "ZIP_BYTES_VERIFIED" and
            result["production_authorized"] is False, "transport gate failed")
    return dict(result, profile="E17_CONVERGED_LAB" if receiver in (CONVERGED_RECEIVER, RECOVERY_RECEIVER) else "E17_CURRENT_LAB",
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
