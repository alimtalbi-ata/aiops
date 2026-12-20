"""Offline catalog adapter; no Enterprise writes or action authority."""
import argparse
import csv
import json
from pathlib import Path
from enterprise_scenarios import batches, describe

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
    p.add_argument("--at", default="2026-01-01T12:00:00Z")
    a = p.parse_args()
    if a.tick is None:
        result = catalog()
    else:
        if not 1 <= a.tick <= 10000:
            p.error("tick outside supported range")
        result = {"classification":"MODEL_GENERATED", "production_authorized":False,
                  "batches":batches({"tick":a.tick,"simulated_at":a.at})}
    print(json.dumps(result, sort_keys=True))

if __name__ == "__main__":
    main()
