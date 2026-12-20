#!/usr/bin/env python3
"""Read-only incident playability audit. Never infer physical proof from modeled tests."""
import argparse
import csv
import json
from collections import Counter
from pathlib import Path

MATRIX = Path(__file__).with_name("scenario-matrix.csv")
NON_PLAYABLE = {"NOT_IMPLEMENTED_FOR_THIS_SCENARIO", "DOCUMENTED_ONLY"}

def measured_duration(value):
    """Require a finite, non-negative measured number of seconds."""
    try:
        duration = float(value)
    except (TypeError, ValueError):
        return False
    return 0 <= duration < float("inf")


def audit(path=MATRIX):
    with open(path, newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    ids = [r["scenario_id"] for r in rows]
    if not ids or len(ids) != len(set(ids)):
        raise ValueError("empty matrix or duplicate scenario_id")
    results = []
    for row in rows:
        mode = row["execution_mode"].strip()
        recovery = row["actual_recovery"].strip()
        duration = row["actual_duration_s"].strip()
        source = row["evidence_source"].strip()
        qualified = (
            mode not in NON_PLAYABLE and mode not in ("", "N/M")
            and recovery.upper() in ("RECOVERED", "VERIFIED")
            and measured_duration(duration)
            and bool(source) and source.upper() not in ("N/M", "N/A", "NONE")
            and row["evidence_class"].strip().upper() not in ("", "MODEL_GENERATED", "N/M")
        )
        results.append({
            "scenario_id": row["scenario_id"],
            "execution_mode": mode,
            "playability": "EVIDENCE_REVIEW_REQUIRED" if qualified else "NOT_PROVEN_END_TO_END",
            "evidence_source": source,
        })
    counts = dict(Counter(x["playability"] for x in results))
    return {"total": len(results), "counts": counts, "scenarios": results}

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--matrix", type=Path, default=MATRIX)
    parser.add_argument("--strict", action="store_true", help="exit nonzero unless every scenario has reviewable execution evidence")
    args = parser.parse_args()
    result = audit(args.matrix)
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return int(args.strict and result["counts"].get("NOT_PROVEN_END_TO_END", 0) > 0)

if __name__ == "__main__":
    raise SystemExit(main())
