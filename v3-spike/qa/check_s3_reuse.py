"""Replay a pinned private LAB case, without executing any service or model."""
from contextlib import closing
from datetime import datetime, timedelta
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import sys
import zipfile

from autonomous_resolution_memory import catalog_for_run, load
from enterprise_context import digest
from learned_rag_references import NOVASHOP, references

SOURCE = "785d062ecd9143fd98f504f043009b8aaf7e5ac2"
ARCHIVE = "80d1f3f878e6a3111ec56194a7576562e80f9713b54ccd611aaf4dcf1e79ec16"


def require(condition, label):
    if not condition:
        raise ValueError(label)


class Snapshot:
    def __init__(self, data):
        self.data = data

    def connect(self):
        db = sqlite3.connect(":memory:")
        db.deserialize(self.data)
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("PRAGMA query_only=ON")
        return db


def replay(path):
    with path.open("rb") as stream:
        require(sha256(stream.read()).hexdigest() == ARCHIVE, "archive digest")
        with zipfile.ZipFile(stream) as z:
            require(z.testzip() is None, "archive integrity")
            report = json.loads(z.read("e34.json"))
            require(report["source_sha"] == z.read("sha.txt").decode().strip() == SOURCE, "source")
            clock = Snapshot(z.read("e34.sqlite3"))
    for flag in ("policy_admission_consumed", "aiops_worker_executed", "private_verify_attested"):
        require(report[flag] is True, flag)
    for flag in ("aiops_verify_attested", "learn_eligible", "production_authorized"):
        require(report[flag] is False, flag)
    checks = report["private_verify"]["checks"]
    require(len(checks) == 5 and all(v is True for v in checks.values()), "private checks")
    require(report["result"] == report["private_learn_result"] ==
            report["private_core_closure_result"] == "PASS", "private closure")
    case = report["private_learn"]["case"]
    ident = case["case_id"]
    sha = digest(case)
    require(load(clock, ident) == case and sha == report["private_learn"]["case_sha256"], "case")
    source = case["source_run_id"]
    comparison = case["comparison_run_id"]
    require(source == report["temporal_history"]["workflow_id"] ==
            report["original_run_readback"]["run_id"], "workflow binding")
    require(comparison == report["verify_comparison"]["comparison_run"]["run_id"] and
            case["verification_sha256"] == report["private_verify_sha256"], "comparison")
    with closing(clock.connect()) as db:
        require(db.execute("PRAGMA integrity_check").fetchall() == [("ok",)], "database")
        require(db.execute("SELECT run_id, consumed_at IS NOT NULL FROM lab_admissions").fetchall()
                == [(source, 1)], "admission")
    for run in (source, comparison):
        require(catalog_for_run(clock, run)["cases"] == [{"case": case, "case_sha256": sha}], "catalog")

    learned = datetime.fromisoformat(case["learned_at"])
    current = "RUN-9999999999999999"
    fresh = dict(run_id=current, evidence_id="EVD-9999999999999999",
                 payload_hash=digest({"synthetic": True}),
                 occurred_at=(learned + timedelta(seconds=2)).strftime("%Y-%m-%dT%H:%M:%SZ"))

    def lookup(items, run=current):
        return references(clock, NOVASHOP, [run], items)

    citation, = lookup([fresh])
    require(citation["citation_id"] == "REF-" + digest(
        {"learned_case": ident, "sha256": sha, "resource": NOVASHOP}) and
        citation["observed_evidence"] is False and citation["run_id"] == source and
        citation["reference_id"] == ident and citation["sha256"] == sha and
        case["action"] not in citation["excerpt"], "reference only")
    for run in (source, comparison):
        require(not lookup([dict(fresh, run_id=run)], run), "same run")
    require(not lookup([dict(fresh, occurred_at=learned.strftime("%Y-%m-%dT%H:%M:%SZ"))]), "cutoff")
    old = case["original_evidence"] + case["comparison_evidence"]
    for ref in old:
        require(not lookup([fresh, dict(fresh, evidence_id=ref["evidence_id"])]), "replayed evidence")
    require(load(clock, ident) == case, "case changed")
    return dict(source_sha=SOURCE, archive_sha256=ARCHIVE, private_case_sha256=sha,
                citation_id=citation["citation_id"], synthetic_lookup=True, new_model_calls=0,
                historical_ids_excluded=len(old), historical_runs_excluded=2,
                cutoff_excluded=True, production_authorized=False, l4="HOLD")


if __name__ == "__main__":
    print(json.dumps(replay(Path(sys.argv[1])), sort_keys=True))
