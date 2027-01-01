"""Bounded Demo orchestration of the existing AIOps Twin and Copilot previews.

This is an integration seam for the Gamma fork's guided telemetry workflow,
not a new telemetry store, RCA engine, source connector, or authority path.
"""
import re

from copilot_context import answer as copilot_answer
from enterprise_context import digest
from enterprise_correlation import preview as correlation_preview
from evidence_retrieval import index_references
from ingestion_demo import ingest


_CI_PAIR = (r"RUN-CI-[0-9a-f]{16}", r"INC-CI-[0-9a-f]{32}")
_CMDB_PAIR = (r"RUN-[A-F0-9]{16}", r"INC-CI-INGEST-[0-9a-f]{32}")


def _matches(run_id, incident_id, pair):
    return all(isinstance(value, str) and re.fullmatch(pattern, value)
               for value, pattern in zip((run_id, incident_id), pair))


def _cmdb_projection(run, context, records, graph):
    """Rebuild the four phases from the submitted batch and its scoped receipts.

    The archive checksum is a consistency check. It conveys no identity or rights.
    """
    if len(records) != 4 or context.get("rca") != "UNKNOWN":
        raise ValueError("complete modeled CMDB window required")
    incidents = ingest(records)["incidents"]
    if len(incidents) != 1:
        raise ValueError("one CMDB incident required")
    incident = incidents[0]
    root = incident["resource"]
    if (context.get("root") != root
            or run["incident_id"] != "INC-CI-INGEST-" + digest(incident)[:32]):
        raise ValueError("foreign CMDB incident")
    refs = index_references(context.get("evidence"))
    signals = {
        digest(dict(run_id=run["run_id"], incident_id=run["incident_id"], signal=signal,
                    correlation_id=incident["id"], resource=root)): signal
        for signal in incident["evidence"]
    }
    if (len(refs) != 4 or len(signals) != 4
            or any(not re.fullmatch(r"EVD-[A-F0-9]{16}", key) for key in refs)
            or set(signals) != {ref["payload_hash"] for ref in refs.values()}):
        raise ValueError("foreign CMDB evidence")
    details = dict(root=root, run_id=run["run_id"], policy="DENY", production_authorized=False,
                   evidence=list(refs.values()), verified_signals=[
                       dict(ref, signal=signals[ref["payload_hash"]]) for ref in refs.values()])
    projection = graph.project(details, run)
    bindings = projection.get("scenario_bindings", [])
    if (len(bindings) != 1 or bindings[0]["state"] != "COMPLETE_MODELED_WINDOW"
            or projection["causality_established"] is not False
            or projection["production_authorized"] is not False
            or projection["operational_decision"] != "DENY"
            or digest(projection) != context.get("projection_sha256")):
        raise ValueError("unverified CMDB projection")
    return projection


def run_demo_preview(core, context, records, graph, *, window_seconds=120):
    """Compose read-only previews after binding every signal to this DEMO run."""
    if not isinstance(core, dict) or not isinstance(context, dict):
        raise ValueError("verified DEMO core and context required")
    run = core.get("run")
    if not isinstance(run, dict):
        raise ValueError("verified DEMO run required")

    run_id = run.get("run_id")
    incident_id = run.get("incident_id")
    cmdb = _matches(run_id, incident_id, _CMDB_PAIR)
    if (run.get("mode") != "DEMO"
            or not (cmdb or _matches(run_id, incident_id, _CI_PAIR))
            or (not cmdb and "projection_sha256" in context)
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

    projection = _cmdb_projection(run, context, records, graph) if cmdb else None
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
        **({"enterprise_context": projection} if cmdb else {}),
        "inference_performed": False,
        "causality_established": False,
        "incident_created": False,
        "operational_decision": "DENY",
        "production_authorized": False,
    }
