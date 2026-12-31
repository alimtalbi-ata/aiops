"""Bounded Demo orchestration of the existing AIOps Twin and Copilot previews.

This is an integration seam for the Gamma fork's guided telemetry workflow,
not a new telemetry store, RCA engine, source connector, or authority path.
"""
import re

from copilot_context import answer as copilot_answer
from enterprise_correlation import preview as correlation_preview


_RUN_ID = re.compile(r"RUN-CI-[0-9a-f]{16}")
_INCIDENT_ID = re.compile(r"INC-CI-[0-9a-f]{32}")


def _valid_identifier(value, pattern):
    return isinstance(value, str) and pattern.fullmatch(value) is not None


def run_demo_preview(core, context, records, graph, *, window_seconds=120):
    """Compose read-only previews after binding every signal to this DEMO run."""
    if not isinstance(core, dict) or not isinstance(context, dict):
        raise ValueError("verified DEMO core and context required")
    run = core.get("run")
    if not isinstance(run, dict):
        raise ValueError("verified DEMO run required")

    run_id = run.get("run_id")
    incident_id = run.get("incident_id")
    if (run.get("mode") != "DEMO"
            or not _valid_identifier(run_id, _RUN_ID)
            or not _valid_identifier(incident_id, _INCIDENT_ID)
            or core.get("production_authorized") is not False
            or context.get("classification") != "SYNTHETIC_LAB_CONTEXT"
            or context.get("production_authorized") is not False
            or context.get("policy") != "DENY"
            or context.get("run_id") != run_id
            or context.get("incident_id") != incident_id):
        raise ValueError("unverified or cross-run DEMO context")

    # The correlation preview validates synthetic tenant and topology scope,
    # but does not bind observations to the Copilot Run/incident. Require that
    # binding at this orchestration boundary before any signal is correlated.
    if not isinstance(records, list) or not records:
        raise ValueError("run-bound synthetic signals required")
    for record in records:
        if (not isinstance(record, dict)
                or record.get("synthetic") is not True
                or record.get("tenant") != "synthetic-demo"
                or record.get("run_id") != run_id
                or record.get("incident_id") != incident_id):
            raise ValueError("signal missing matching DEMO run/incident binding")

    correlation = correlation_preview(records, graph, window_seconds)
    copilot = copilot_answer(core, context)
    if (correlation.get("classification") != "SYNTHETIC_TEMPORAL_CORRELATION_PREVIEW"
            or correlation.get("tenant") != "synthetic-demo"
            or correlation.get("causality_established") is not False
            or correlation.get("incidents_created") is not False
            or correlation.get("production_authorized") is not False
            or copilot.get("root_cause") != "UNKNOWN"
            or copilot.get("operational_decision") != "DENY"
            or copilot.get("production_authorized") is not False):
        raise ValueError("preview authority or classification invariant failed")

    return {
        "classification": "AIOPS_V3_GAMMA_DEMO_TWIN_BENCH_BRIDGE",
        "run_id": run_id,
        "incident_id": incident_id,
        "correlation": correlation,
        "copilot": copilot,
        "inference_performed": False,
        "causality_established": False,
        "incident_created": False,
        "operational_decision": "DENY",
        "production_authorized": False,
    }
