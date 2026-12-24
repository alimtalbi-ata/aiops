"""Offline bridge to existing GAMMA canonical ingestion; no HTTP writes."""
import copy
from demo_campaign_receipt import receipt


def prepare_batches(document):
    validated = receipt(document)
    return {"classification": "DEMO_CANONICAL_INGEST_PREPARED",
            "source_sha256": validated["source_sha256"],
            "batches": copy.deepcopy(document["batches"]),
            "scenarios": validated["scenarios"],
            "signals": validated["signals"],
            "enterprise_ingested": False,
            "production_authorized": False}


def validate_result(result, expected_count=4):
    import re
    if not isinstance(result, dict) or type(expected_count) is not int or expected_count != 4:
        raise ValueError("Invalid canonical ingestion envelope")
    core = result.get("core")
    if not isinstance(core, dict) or not isinstance(core.get("run"), dict):
        raise ValueError("Invalid canonical core or run")
    run = core["run"]
    evidence = result.get("stored_evidence")
    def matches(pattern, value):
        return isinstance(value, str) and re.fullmatch(pattern, value) is not None
    if (result.get("production_authorized") is not False
            or core.get("production_authorized") is not False
            or core.get("classification") != "SYNTHETIC_CANONICAL_RUN"
            or core.get("policy") != "DENY" or core.get("rca") != "UNKNOWN"
            or run.get("mode") != "DEMO"
            or not matches(r"RUN-[A-F0-9]{16}", run.get("run_id", ""))
            or not matches(r"INC-CI-INGEST-[a-f0-9]{32}", run.get("incident_id", ""))
            or not isinstance(evidence, list) or len(evidence) != expected_count):
        raise ValueError("Invalid canonical ingestion result")
    ids = set()
    for item in evidence:
        if not isinstance(item, dict):
            raise ValueError("Invalid Evidence record")
        eid = item.get("evidence_id", "")
        if (not matches(r"EVD-[A-F0-9]{16}", eid) or eid in ids
                or not matches(r"[a-f0-9]{64}", item.get("payload_hash", ""))):
            raise ValueError("Invalid Evidence citation")
        ids.add(eid)
    return {"run_id": run["run_id"], "incident_id": run["incident_id"],
            "evidence_count": len(ids), "response_shape_valid": True,
            "readback_verified": False, "production_authorized": False}


def prepare_selections(document):
    """Prepare native GAMMA requests without sending or admitting any run."""
    validated = receipt(document)
    selections = []
    for batch in document["batches"]:
        scenario = batch[0]["enterprise"]["scenario"]
        selections.append({"campaign": "ENTERPRISE_DATACENTER_V3",
                           "scenario_id": scenario["scenario_id"],
                           "tick": scenario["tick"]})
    return {"classification": "DEMO_NATIVE_SELECTIONS_PREPARED",
            "source_sha256": validated["source_sha256"],
            "selections": selections, "enterprise_ingested": False,
            "production_authorized": False}



def publish_lab_batches(document, submit):
    """Explicit eight-scenario LAB bridge; caller supplies the existing trusted publisher.

    No built-in network transport or Enterprise dependency. A failure stops immediately;
    never retry an ambiguous write. Result shape validation is not independent readback.
    """
    if not callable(submit):
        raise ValueError("Trusted LAB publisher required")
    prepared = prepare_batches(document)
    results = []
    runs = set()
    incidents = set()
    for batch in prepared["batches"]:
        response = validate_result(submit(copy.deepcopy(batch)))
        if response["run_id"] in runs or response["incident_id"] in incidents:
            raise ValueError("Duplicate canonical identity")
        runs.add(response["run_id"])
        incidents.add(response["incident_id"])
        results.append(response)
    return {"classification": "DEMO_CANONICAL_LAB_SUBMISSION_RESPONSES",
            "source_sha256": prepared["source_sha256"],
            "results": results, "submitted_count": len(results),
            "independent_readback_qualified": False,
            "gamma_browser_readback_qualified": False,
            "production_authorized": False}

def exercise_fixture(document, submit):
    """Exercise an injected LAB fixture only; no network client is supplied."""
    prepared = prepare_selections(document)
    results = []
    runs = set()
    incidents = set()
    for selection in prepared["selections"]:
        result = validate_result(submit(copy.deepcopy(selection)))
        if result["run_id"] in runs or result["incident_id"] in incidents:
            raise ValueError("Duplicate canonical identity")
        runs.add(result["run_id"])
        incidents.add(result["incident_id"])
        results.append({"selection": selection, "result": result})
    return {"classification": "DEMO_CANONICAL_FIXTURE_RESPONSES",
            "source_sha256": prepared["source_sha256"], "results": results,
            "enterprise_ingested": False, "readback_verified": False,
            "production_authorized": False}
