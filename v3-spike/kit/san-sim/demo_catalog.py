"""Offline catalog adapter; no Enterprise writes or action authority."""
import argparse
import csv
import json
from pathlib import Path
from enterprise_scenarios import batches, describe
import enterprise_datacenter_scenarios as dc

def catalog():
    with Path(__file__).with_name("scenario-matrix.csv").open(newline="") as f:
        rows = list(csv.DictReader(f))
    ids = {r["scenario_id"] for r in rows}
    assert len(ids) == len(rows) == 32
    assert {r["scenario_id"] for r in describe()} <= ids
    return {"classification":"MODEL_GENERATED", "production_authorized":False,
            "scenarios":rows, "generator_scenarios":describe()}

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--tick", type=int)
    p.add_argument("--datacenter", action="store_true")
    p.add_argument("--at", default="2026-01-01T12:00:00Z")
    a = p.parse_args()
    if a.tick is None:
        result = dc.definitions() if a.datacenter else catalog()
    else:
        if not 1 <= a.tick <= 10000:
            p.error("tick outside supported range")
        records = [dc.batch(row["scenario_id"], a.tick, a.at) for row in dc.definitions()["items"]] if a.datacenter else batches({"tick":a.tick,"simulated_at":a.at})
        result = {"classification":"MODEL_GENERATED", "production_authorized":False,
                  "batches":records}
    print(json.dumps(result, sort_keys=True))

if __name__ == "__main__":
    main()
