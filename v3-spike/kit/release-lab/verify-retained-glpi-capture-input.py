"""Bind installed n8n and GLPI receipts before a read-only capture.

This verifies offline receipt consistency only. The caller must independently
supply the checked receiver daemon and Run. It does not open GLPI, authenticate
an operator, attest a live ticket, authorize an action or produce a screenshot.
"""
import argparse
from importlib import import_module
import json
from pathlib import Path
import re

from full_enterprise_producer_pins import require
from runtime_payload import json_unique, read_regular, sha

projection = import_module("full-enterprise-glpi-intake")


def verify(intake_raw, ticket_raw, daemon, run_id):
    intake = json_unique(intake_raw)
    ticket = json_unique(ticket_raw)
    title = projection.project_retained_named(intake, daemon, run_id)["name"]
    identity = {
        "classification": "V3_FULL_ENTERPRISE_NATIVE_GLPI_INTAKE_PROJECTION_ONLY",
        "result": "PASS",
        "source_sha": intake["source_sha"],
        "receiver_daemon": daemon,
        "bom_sha256": intake["bom_sha256"],
        "archive_sha256": intake["archive_sha256"],
        "intake_receipt_sha256": sha(intake_raw),
        "run_id": run_id,
        "incident_id": intake["canonical"]["incident_id"],
        "ticket_status": 1,
        "native_rest_created": True,
        "native_rest_readback": True,
        "root_cause": "UNKNOWN",
        "action_authorized": False,
        "production_authorized": False,
        "runtime_qualified": False,
    }
    require(type(ticket) is dict and set(ticket) == set(identity) | {"ticket_id", "native_ticket_sha256"}
            and all(type(ticket[k]) is type(v) and ticket[k] == v for k, v in identity.items()),
            "ticket is not bound to the exact intake")
    require(type(ticket["ticket_id"]) is int and ticket["ticket_id"] > 0
            and type(ticket["native_ticket_sha256"]) is str
            and re.fullmatch(r"[a-f0-9]{64}", ticket["native_ticket_sha256"]) is not None,
            "invalid ticket identity")
    return {
        "classification": "V3_RETAINED_GLPI_CAPTURE_INPUT_BOUND",
        "run_id": run_id,
        "incident_id": identity["incident_id"],
        "ticket_id": ticket["ticket_id"],
        "ticket_title": title,
        "native_ticket_sha256": ticket["native_ticket_sha256"],
        "ticket_receipt_sha256": sha(ticket_raw),
        "intake_receipt_sha256": identity["intake_receipt_sha256"],
        "capture_performed": False,
        "live_readback_performed": False,
        "production_authorized": False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("intake", type=Path)
    parser.add_argument("ticket", type=Path)
    parser.add_argument("--verified-daemon", required=True)
    parser.add_argument("--expected-run", required=True)
    args = parser.parse_args()
    try:
        result = verify(read_regular(args.intake, 65536), read_regular(args.ticket, 65536),
                        args.verified_daemon, args.expected_run)
    except (OSError, ValueError, TypeError, KeyError):
        raise SystemExit("V3_RETAINED_GLPI_CAPTURE_INPUT_REJECTED") from None
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
