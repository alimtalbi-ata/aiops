"""Read-only preflight for a native GLPI ticket on the exact signed LAB candidate.

The caller supplies the receiver identity observed locally. Neither archive data
nor this projection authorize a POST, a change, or a claim of recovery.
"""
import importlib
import json
import re
from oci_transport import digest, require

SOURCE = "b35854e1bca2193b76a65e4ad06cbcb92ab09750"
BOM = "sha256:07f7a914e1bb41b27e3b2c16943442051843580b621a5ab678dc199b5d2f8369"
ARCHIVE = "sha256:3bc78b0e2e78fa7607b0ce30c0209217fcb1bab5b93fb041c1046198688a5fbe"
PRODUCER_DAEMON = "71a26057-ed2b-47ac-97e1-7121523229ca"
TOTAL = "aiops_runs_total"
METRICS = {TOTAL, "aiops_runs_running", "aiops_runs_blocked", "aiops_runs_resolved"}

def _object(raw):
    require(type(raw) is bytes and 0 < len(raw) <= 16384, "receipt size")
    def unique(pairs):
        obj = dict(pairs)
        require(len(obj) == len(pairs), "duplicate receipt key")
        return obj
    def invalid(_value):
        raise ValueError("nonfinite receipt value")
    obj = json.loads(raw, object_pairs_hook=unique, parse_constant=invalid)
    require(type(obj) is dict, "receipt shape")
    return obj

def preview(intake_bytes, observability_bytes, receiver_daemon):
    require(type(receiver_daemon) is str and re.fullmatch(r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}", receiver_daemon)
            and receiver_daemon != PRODUCER_DAEMON, "expected independent receiver")
    intake, obs = _object(intake_bytes), _object(observability_bytes)
    require(intake.get("runtime_qualified") is False
            and intake.get("family") == "VCENTER_API_DOWN"
            and intake.get("workflow_id") == "V3N8NWORKFLOW001"
            and type(intake.get("executions")) is int
            and type(intake.get("execution_receipts")) is int, "intake scope")
    native = importlib.import_module("full-enterprise-glpi-intake")
    fields = native._project(intake, receiver_daemon, BOM, ARCHIVE, SOURCE)
    canon = intake["canonical"]
    intake_sha = digest(intake_bytes)
    require(obs.get("classification") == "V3_FULL_ENTERPRISE_INSTALLED_INTAKE_METRIC_READBACK_ONLY"
            and obs.get("result") == "PASS" and obs.get("source_sha") == SOURCE
            and obs.get("receiver_daemon") == receiver_daemon
            and obs.get("bom_sha256") == BOM and obs.get("archive_sha256") == ARCHIVE
            and obs.get("intake_receipt_sha256") == intake_sha
            and obs.get("run_id") == canon["run_id"] and obs.get("incident_id") == canon["incident_id"]
            and obs.get("aggregation_only") is True and obs.get("action_authorized") is False
            and obs.get("production_authorized") is False and obs.get("metric_comparisons") == 8,
            "foreign Core/SQL observability receipt")
    before, after, seen = (obs.get(k) for k in ("sql_before", "sql_after", "metrics"))
    require(all(type(x) is dict and set(x) == METRICS for x in (before, after, seen)), "metric scope")
    for k in METRICS:
        require(type(before[k]) is int and before[k] >= 0 and type(after[k]) is int
                and after[k] == before[k] + (1 if k == TOTAL else 0), "unexpected SQL delta")
        values = seen[k]
        require(type(values) is dict and set(values) == {"prometheus", "grafana"}
                and all(type(v) in (float, int) and v == after[k] for v in values.values()), "metric readback mismatch")
    return {"classification": "V3_GLPI_CONVERGED_DRAFT_ONLY", "source_sha": SOURCE,
            "receiver_daemon": receiver_daemon, "bom_sha256": BOM, "archive_sha256": ARCHIVE,
            "run_id": canon["run_id"], "incident_id": canon["incident_id"],
            "intake_receipt_sha256": intake_sha, "observability_sha256": digest(observability_bytes),
            "draft": fields, "ticket_created": False, "action_authorized": False, "production_authorized": False}
