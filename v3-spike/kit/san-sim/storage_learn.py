"""Persist a bounded LAB learning record after a storage play (success or interruption).

This is the Learn link of the Analyst -> Critic -> Policy -> Temporal Worker -> Verify -> Learn
loop for the storage families (SAN, NAS). It reuses the versioned multivendor catalog to
derive family/profile/simulator scenario, staying inside the Demo-only perimeter:
no Enterprise ingestion, no canonical incident admission, no production_authorized,
no retry, no leak of stderr/arguments/secret.

Designed to remain extensible to the NovaShop, S3 and Datacenter families without touching
OCI images or the Docker lifecycle.
"""
import json
import re
import secrets
from datetime import datetime, timezone
from pathlib import Path

from multivendor_catalog import catalog

ROOT = Path(__file__).resolve().parent
LEARN_DIR = ROOT / "learn"

RUN_RE = re.compile(r"^RUN-[A-F0-9]{16}$")


def _require(ok, message):
    if not ok:
        raise ValueError(message)


def _meta_for(scenario_id):
    """Derive family/profile/simulator scenario from the versioned catalog."""
    rows = [r for r in catalog()["scenarios"] if r["id"] == scenario_id]
    _require(len(rows) == 1, "unknown scenario")
    row = rows[0]
    return {
        "scenario_id": scenario_id,
        "family": row["family"],          # "block" (SAN) or "nas" (NAS)
        "profile": row["profile"],
        "simulator_scenario": row["simulator_scenario"],
    }


def learn_from_play(play_receipt, scenario_id, *, store_dir=None, run_id=None):
    """Persist a learning record from a play receipt.

    Returns the learn record dict. Never sets production_authorized or
    canonical_incident_admitted. Never ingests into Enterprise. Never retries.
    """
    _require(type(play_receipt) is dict, "invalid play receipt")
    meta = _meta_for(scenario_id)
    run = play_receipt.get("sim_run_id") or (run_id or "RUN-" + secrets.token_hex(8).upper())
    _require(isinstance(run, str) and RUN_RE.match(run), "invalid run")
    store = Path(store_dir) if store_dir else LEARN_DIR
    store.mkdir(parents=True, exist_ok=True)
    complete = bool(play_receipt.get("complete"))
    phases = play_receipt.get("phases") or []
    last_phase = phases[-1]["phase"] if phases else None
    cause = None
    if not complete:
        cause = "interrupted at " + (last_phase or "not_started")
    record = {
        "schema": "aiops.demo.storage-learn.v1",
        "classification": "SYNTHETIC_LAB_LEARNING_RECORD",
        "scenario_id": scenario_id,
        "family": meta["family"],
        "profile": meta["profile"],
        "simulator_scenario": meta["simulator_scenario"],
        "sim_run_id": run,
        "complete": complete,
        "last_observed_phase": play_receipt.get("last_observed_phase"),
        "final_phase": play_receipt.get("final_phase"),
        "cause": cause,
        "enterprise_ingested": False,
        "canonical_incident_admitted": False,
        "physical_io_verified": False,
        "production_authorized": False,
        "learned_at": datetime.now(timezone.utc).isoformat(),
    }
    path = store / f"{run}.json"
    path.write_text(json.dumps(record, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    return record


def read_learn(run, store_dir=None):
    """Read back a persisted learning record by run id."""
    _require(isinstance(run, str) and RUN_RE.match(run), "invalid run")
    store = Path(store_dir) if store_dir else LEARN_DIR
    path = store / f"{run}.json"
    _require(path.is_file(), "no learning record for run")
    return json.loads(path.read_text(encoding="utf-8"))
