"""Validate a synthetic Datacenter signal campaign; never claim Enterprise ingestion."""
import argparse
import hashlib
import json
from pathlib import Path

ROLES = {"esxi", "nova", "neutron", "san", "nas", "load-balancer", "firewall", "object-storage"}
KINDS = {"metric_nominal", "metric_incident", "log", "event"}

def receipt(document):
    if document.get("classification") != "MODEL_GENERATED":
        raise ValueError("not a synthetic Demo campaign")
    if document.get("production_authorized") is not False:
        raise ValueError("unsafe campaign authority")
    batches = document.get("batches")
    if not isinstance(batches, list) or len(batches) != 8:
        raise ValueError("expected exactly eight Datacenter batches")
    records = []
    scenario_ids = set()
    for batch in batches:
        if not isinstance(batch, dict) or not isinstance(batch.get("scenario_id"), str):
            raise ValueError("missing scenario identity")
        scenario_id = batch["scenario_id"]
        if scenario_id in scenario_ids:
            raise ValueError("duplicate scenario")
        scenario_ids.add(scenario_id)
        signals = batch.get("signals")
        if not isinstance(signals, list) or len(signals) != 4:
            raise ValueError("expected four signals per scenario")
        for signal in signals:
            if not isinstance(signal, dict) or signal.get("classification") != "MODEL_GENERATED":
                raise ValueError("foreign or unclassified signal")
            if not isinstance(signal.get("tenant"), str) or not signal["tenant"]:
                raise ValueError("missing tenant")
            records.append(signal)
    return {"classification": "DEMO_SYNTHETIC_CAMPAIGN_RECEIPT",
            "scenarios": len(scenario_ids), "signals": len(records),
            "source_sha256": hashlib.sha256(json.dumps(document, sort_keys=True, separators=(",", ":")).encode()).hexdigest(),
            "enterprise_ingested": False, "runtime_qualified": False,
            "production_authorized": False}

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    args = parser.parse_args()
    print(json.dumps(receipt(json.loads(args.input.read_text())), sort_keys=True))

if __name__ == "__main__":
    main()
