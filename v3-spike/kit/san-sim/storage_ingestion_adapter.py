"""Bounded Storage Demo adapter for the existing Enterprise synthetic ingestion schema.

Preview is offline and read-only. The explicit publish_lab function performs LAB
Core/Evidence writes only when called with a trusted receiver and token.
No automatic Demo startup publication or production action authority.
"""
import argparse
import hashlib
import json
import re
from gamma_storage_catalog import view
from multivendor_catalog import catalog

def records(scenario_id, tick=1):
    if type(tick) is not int or not 1 <= tick <= 10000:
        raise ValueError("invalid bounded tick")
    approved = view(catalog())["scenarios"]
    match = [row for row in approved if row["id"] == scenario_id]
    if len(match) != 1:
        raise ValueError("unknown or unqualified Storage scenario")
    scenario = match[0]
    # Correlation and Core incident identity include resource: isolate fault campaigns.
    resource = "demo-storage-" + scenario_id.removeprefix("storage.").replace(".", "-") + f"-tick-{tick}"
    prefix = hashlib.sha256(f"{scenario_id}:{tick}".encode()).hexdigest()[:20]
    return [
        {"id":f"storage-{prefix}-{i}", "synthetic":True, "tenant":"synthetic-demo",
         "kind":kind, "source":"demo-storage-model-v1", "resource":resource,
         "severity":"warning" if i == 0 else "critical"}
        for i,kind in enumerate(("metric","metric","log","event"))
    ]

def publish_lab(scenario_id, tick, core_port, evidence_port, token, *, publisher=None):
    """Explicit, single-run LAB publication through the existing Core/Evidence API.

    No CLI exposure or implicit network call. The caller must supply a trusted,
    isolated receiver and valid scoped credential; no Demo service opens ports.
    """
    if type(core_port) is not int or type(evidence_port) is not int:
        raise ValueError("invalid LAB ports")
    if not 1024 <= core_port <= 65535 or not 1024 <= evidence_port <= 65535:
        raise ValueError("invalid LAB ports")
    if core_port == evidence_port or core_port in (7770, 7777, 7790) or evidence_port in (7770, 7777, 7790):
        raise ValueError("unsafe LAB port")
    if not isinstance(token, str) or not 32 <= len(token) <= 256 or any(not 33 <= ord(c) <= 126 for c in token):
        raise ValueError("invalid scoped Core token")
    batch = records(scenario_id, tick)
    # Preflight the canonical validator before any publisher can perform a write.
    # The standalone Demo addon intentionally ships no Enterprise source modules.
    from pathlib import Path
    vertical = Path(__file__).resolve().parents[2] / "vertical"
    if not all((vertical / name).is_file() for name in ("ingestion_demo.py", "evidence_retrieval.py")):
        raise ValueError("Enterprise canonical validators unavailable; publication refused before write")
    if publisher is None:
        # Reuse the pre-existing authenticated Core -> Evidence -> readback -> Policy path.
        from pathlib import Path
        import sys
        vertical = Path(__file__).resolve().parents[2] / "vertical"
        if not (vertical / "core_ingest.py").is_file():
            raise ValueError("Enterprise publisher unavailable; explicit trusted publisher required")
        sys.path.insert(0, str(vertical))
        from core_ingest import create_and_persist
        publisher = create_and_persist
    receipt = publisher(batch, core_port, token, evidence_port)
    if not isinstance(receipt, dict) or not isinstance(receipt.get("core"), dict):
        raise ValueError("missing canonical Core receipt")
    core = receipt["core"]
    run = core.get("run")
    if (not isinstance(run, dict) or run.get("mode") != "DEMO"
            or not isinstance(run.get("run_id"), str)
            or not re.fullmatch(r"RUN-[A-F0-9]{16}", run["run_id"])
            or not isinstance(run.get("incident_id"), str)
            or not re.fullmatch(r"INC-CI-INGEST-[a-f0-9]{32}", run["incident_id"])):
        raise ValueError("invalid canonical Core run readback")
    correlation = receipt.get("correlation")
    if (not isinstance(correlation, dict)
            or not isinstance(correlation.get("incidents"), list)
            or len(correlation["incidents"]) != 1
            or correlation["incidents"][0].get("resource") != batch[0]["resource"]
            or correlation["incidents"][0].get("alert_count") != 4):
        raise ValueError("Core receipt does not match Storage campaign")
    from pathlib import Path
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "vertical"))
    from ingestion_demo import ingest
    if correlation != ingest(batch):
        raise ValueError("Core correlation differs from canonical Storage batch")
    expected_digest = hashlib.sha256(json.dumps(
        correlation["incidents"][0], sort_keys=True, separators=(",", ":")
    ).encode()).hexdigest()
    if run["incident_id"] != "INC-CI-INGEST-" + expected_digest[:32]:
        raise ValueError("Core incident identity does not match canonical correlation")
    evidence = receipt.get("stored_evidence")
    if not isinstance(evidence, list) or len(evidence) != 4:
        raise ValueError("invalid Evidence readback count")
    from evidence_retrieval import index_references
    if len(index_references(evidence)) != 4:
        raise ValueError("invalid or duplicate Evidence references")
    if (core.get("production_authorized") is not False
            or core.get("classification") != "SYNTHETIC_CANONICAL_RUN"
            or core.get("tenant_acl_qualified") is not False):
        raise ValueError("unqualified Core receipt")
    return {"schema": "aiops.demo.storage-publication-receipt.v1",
            "classification": "SYNTHETIC_LAB_PUBLICATION",
            "scenario_id": scenario_id, "tick": tick,
            "run_id": run["run_id"], "incident_id": run.get("incident_id"),
            "evidence_count": len(receipt["stored_evidence"]),
            "core_evidence_readback_reported": True,
            "gamma_readback_qualified": False, "verify_qualified": False,
            "production_authorized": False}

def preview(scenario_id,tick=1):
    batch=records(scenario_id,tick)
    return {"schema":"aiops.demo.storage-ingestion-preview.v1",
            "classification":"MODEL_GENERATED",
            "scenario_id":scenario_id,"tick":tick,"records":batch,
            "records_sha256":hashlib.sha256(json.dumps(batch,sort_keys=True,separators=(",",":")).encode()).hexdigest(),
            "enterprise_publication_performed":False,"enterprise_readback_qualified":False,
            "enterprise_verify_qualified":False,"production_authorized":False}

if __name__ == "__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--scenario",required=True)
    parser.add_argument("--tick",type=int,default=1)
    args=parser.parse_args()
    print(json.dumps(preview(args.scenario,args.tick),sort_keys=True))
