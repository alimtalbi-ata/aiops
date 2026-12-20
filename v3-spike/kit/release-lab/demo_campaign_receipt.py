"""Fail-closed receipt for the actual Demo Datacenter generator JSON shape.

Eight batches of four records, not dicts with a 'signals' field.
No Docker, Enterprise write, or remediation authority.
"""
import argparse
import hashlib
import json
from pathlib import Path

EXPECTED_KINDS = ("metric", "metric", "log", "event")
TENANT = "synthetic-demo"

def receipt(document):
    if not isinstance(document, dict) or document.get("classification") != "MODEL_GENERATED":
        raise ValueError("not a synthetic Demo campaign")
    if document.get("production_authorized") is not False:
        raise ValueError("unsafe campaign authority")
    batches = document.get("batches")
    if not isinstance(batches, list) or len(batches) != 8:
        raise ValueError("expected exactly eight Datacenter batches")
    identifiers = set()
    scenario_ids = set()
    campaign_tick = None
    for batch in batches:
        if not isinstance(batch, list) or len(batch) != 4:
            raise ValueError("expected four records per scenario")
        if tuple(r.get("kind") if isinstance(r, dict) else None for r in batch) != EXPECTED_KINDS:
            raise ValueError("unexpected record kinds or order")
        scenario = None
        for expected_phase, record in zip(("baseline", "incident", "log", "event"), batch):
            envelope = record.get("enterprise")
            metadata = envelope.get("scenario") if isinstance(envelope, dict) else None
            if (not isinstance(metadata, dict) or metadata.get("classification") != "MODEL_GENERATED"
                    or metadata.get("campaign") != "ENTERPRISE_DATACENTER_V3"
                    or metadata.get("phase") != expected_phase):
                raise ValueError("invalid scenario provenance or phase")
            scenario_id = metadata.get("scenario_id")
            tick = metadata.get("tick")
            if not isinstance(scenario_id, str) or not scenario_id or type(tick) is not int or not 1 <= tick <= 10000:
                raise ValueError("invalid scenario identity or tick")
            if scenario is None:
                scenario = (scenario_id, tick, envelope.get("asset_id"))
            if (scenario_id, tick, envelope.get("asset_id")) != scenario or record.get("resource") != envelope.get("asset_id"):
                raise ValueError("mixed scenario or asset")
            if campaign_tick is None:
                campaign_tick = tick
            elif tick != campaign_tick:
                raise ValueError("mixed campaign ticks")
            if record.get("synthetic") is not True or record.get("tenant") != TENANT:
                raise ValueError("foreign or non-synthetic record")
            identifier = record.get("id")
            if not isinstance(identifier, str) or not identifier or identifier in identifiers:
                raise ValueError("missing or duplicate record ID")
            identifiers.add(identifier)
        if scenario[0] in scenario_ids:
            raise ValueError("duplicate scenario identity")
        scenario_ids.add(scenario[0])
    raw = json.dumps(document, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    return {"classification": "DEMO_SYNTHETIC_CAMPAIGN_RECEIPT",
            "scenarios": 8, "signals": len(identifiers),
            "source_sha256": hashlib.sha256(raw).hexdigest(),
            "tenant": TENANT, "enterprise_ingested": False,
            "runtime_qualified": False, "production_authorized": False}

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    args = parser.parse_args()
    print(json.dumps(receipt(json.loads(args.input.read_text())), sort_keys=True))

if __name__ == "__main__":
    main()
