"""Cross-check archived NAS readback; does not open a database or start services."""

import hashlib
import json
import sys
import zipfile
from datetime import datetime
from pathlib import Path

SOURCE = "cd6e3dba6dd20b5295c1d80f69829d1dd7cad337"
ARCHIVE = "d29de7dcd026e559444d59dd5388a5fcfbf91d1c7af3addf22701ad94f687aad"
RUN = "RUN-C8E424DE1D38BF1D"
FILES = (
    "enterprise-replay-before.json", "enterprise-replay-after.json",
    "enterprise-restart-report.json", "enterprise-measured-binding.json",
    "enterprise-worker-report.json", "enterprise-temporal-readback.json",
)
READONLY = ("new_actions_by_reader", "new_inferences_by_reader", "new_submissions_by_reader")


def require(ok, label):
    if not ok:
        raise ValueError(label)


def lookup(rows):
    matches = [r for r in rows if r.get("run_id") == RUN]
    require(len(matches) == 1, "wrong or duplicate NAS run")
    return matches[0]


def check(before, after, restart, binding, report, temporal):
    require(before == after == restart["replay"], "replay receipts differ")
    require(all(x["source_sha"] == SOURCE for x in (before, after, binding, report, temporal)), "wrong source")
    require(all(x["production_authorized"] is False for x in (before, after, restart, report, temporal)), "unexpected scope")
    require(before["result"] == restart["result"] == temporal["result"] == "PASS", "non-passing receipt")
    require(restart["service_restart_qualified"] is True and restart["owner_and_models_stopped"] is True, "restart boundary not verified")
    require(all(type(before[key]) is int and before[key] == 0 for key in READONLY), "historical read had side effects")
    layers = restart["services"]
    services = {"core", "evidence", "policy", "postgres", "temporal", "temporal-postgres", "twin", "worker"}
    require(all(set(layers[s]) == services for s in ("before", "stopped", "after")), "service inventory changed")
    for svc in services:
        start, stop, end = [layers[stage][svc] for stage in ("before", "stopped", "after")]
        require(start["id"] == stop["id"] == end["id"] and start["running"] is True and
                stop["running"] is False and end["running"] is True, f"invalid restart witness for {svc}")
        require(datetime.fromisoformat(end["started_at"]) > datetime.fromisoformat(start["started_at"]),
                f"restart timestamp did not advance for {svc}")
    row, proof, worker, workflow = [lookup(doc[key]) for doc, key in
                                    ((before, "cases"), (binding, "cases"), (report, "cases"), (temporal, "workflows"))]
    require(row["verdict"] == proof["verdict"] == workflow["verdict"] == worker["comparison"]["component_verdict"] ==
            "NOT_RECOVERED", "verdict changed")
    require(row["history_sha256"] == proof["history_sha256"] == workflow["history_sha256"] and
            workflow["workflow_id"] == RUN and workflow["incident_id"] == proof["incident_id"], "Temporal identity changed")
    require(workflow["activity_attempt"] == 1 and workflow["history_events"] == 11, "Temporal count changed")
    require(row["admission_id"] == worker["admission_id"] == worker["action"]["admission_id"] and
            row["comparison_run_id"] == proof["comparison_run_id"] == worker["comparison"]["comparison_run_id"], "admission or comparison changed")
    require(proof["original_evidence"] == worker["comparison"]["original_evidence"] and
            proof["comparison_evidence"] == worker["comparison"]["comparison_evidence"] and
            len(proof["original_evidence"]) == 4 and len(proof["comparison_evidence"]) == 3, "Evidence does not match")
    require(all(x["learn_case_sha256"] is None for x in (row, proof)), "unexpected Learn entry")
    db = before["database_sha256"]
    target = worker["action"]["binding"]["lab_action"]["target_id"]
    matched = [f"{target}/{name}.db" for name in ("admission", "authority", "witness")]
    require(len(db) == 19 and all(k in db for k in matched+["enterprise-e2/world.sqlite3"]), "SQLite footprint changed")
    return {"run_id": RUN, "verdict": row["verdict"], "service_restart_count": len(services),
            "sqlite_fingerprints_unchanged": len(db), "nas_sqlite_journals_unchanged": len(matched),
            "temporal_events": workflow["history_events"], "prior_activity_attempts": workflow["activity_attempt"],
            "new_actions": 0, "direct_postgresql_row_read": False, "runtime_qualified": False}


def read_archive(path):
    require(hashlib.sha256(path.read_bytes()).hexdigest() == ARCHIVE, "archive identity mismatch")
    with zipfile.ZipFile(path) as archive:
        require(archive.testzip() is None, "archive CRC mismatch")
        return [json.loads(archive.read(name)) for name in FILES]


if __name__ == "__main__":
    print(json.dumps(check(*read_archive(Path(sys.argv[1]))), sort_keys=True))
