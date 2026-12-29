"""Verify what each restored #845 Chromium conflict fixture actually exercises."""
import argparse
from contextlib import closing
from pathlib import Path

from autonomous_dispatch import read_dispatch, read_verification
from autonomous_resolution_memory import _decode_case
from enterprise_clock import EnterpriseClock


def load(root, run):
    clock = EnterpriseClock.open_historical(root)
    with closing(clock.connect()) as db:
        dispatch = read_dispatch(db, run)
        verify = read_verification(db, run, dispatch)
        row = db.execute(
            "SELECT case_id,source_run_id,payload,payload_hash FROM measured_resolution_memory WHERE source_run_id=?",
            (run,),
        ).fetchone()
        learn = _decode_case(*row)
    assert learn["source_run_id"] == verify["original_run_id"] == run
    assert learn["action_receipt_sha256"] == verify["action_receipt_sha256"]
    return verify, learn


def without_identity(case, *fields):
    return {name: value for name, value in case.items() if name not in ("case_id", *fields)}


def check_fixture_set(roots, run):
    witness, pair, verdict, measurement = [load(root, run) for root in roots]
    receipt, learn = witness
    assert receipt["status"] == learn["outcome"] == "RECOVERED"
    assert receipt["comparison_run_id"] == learn["comparison_run_id"]
    assert receipt["measurements"] == learn["measurements"]

    pair_receipt, pair_learn = pair
    assert pair_receipt == receipt
    assert pair_learn["comparison_run_id"] not in (run, receipt["comparison_run_id"])
    assert without_identity(pair_learn, "comparison_run_id") == without_identity(learn, "comparison_run_id")

    verdict_receipt, verdict_learn = verdict
    assert verdict_learn == learn
    assert verdict_receipt["status"] == "NOT_RECOVERED"
    assert verdict_receipt["measurements"]["within_baseline_tolerance"] is False
    assert {
        key: value for key, value in verdict_receipt.items() if key not in ("status", "measurements")
    } == {
        key: value for key, value in receipt.items() if key not in ("status", "measurements")
    }

    measurement_receipt, measurement_learn = measurement
    assert measurement_receipt == receipt
    assert without_identity(measurement_learn, "measurements") == without_identity(learn, "measurements")
    expected = learn["measurements"]
    observed = measurement_learn["measurements"]
    assert set(observed) == set(expected)
    assert {key for key in expected if expected[key] != observed[key]} == {"recovery_ms"}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run")
    parser.add_argument("positive", type=Path)
    parser.add_argument("pair", type=Path)
    parser.add_argument("verdict", type=Path)
    parser.add_argument("measurement", type=Path)
    args = parser.parse_args()
    check_fixture_set([args.positive, args.pair, args.verdict, args.measurement], args.run)
    print("Three distinct fixture contracts PASS")
