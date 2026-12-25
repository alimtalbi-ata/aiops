"""Offline LAB validation only; caller must independently verify canonical Evidence."""
from incident_adapter_contract import validate_observation, ContractError
from sre_vmware_crosswalk import crosswalk

def validate_lab(raw, *, tenant_id, asset_id, run_id, now, expected_incident):
    crosswalk(expected_incident)
    if tenant_id != "synthetic-demo":
        raise ContractError("unsupported LAB tenant")
    observation = validate_observation(raw, tenant_id=tenant_id,
        asset_id=asset_id, run_id=run_id, now=now)
    if observation.incident_type != expected_incident:
        raise ContractError("incident mismatch")
    return observation


def bind_context(raw, load_context, *, tenant_id, asset_id, run_id, now, expected_incident):
    """Trusted reader supplied by caller; no collector authentication claim."""
    from evidence_retrieval import retrieve
    observation = validate_lab(raw, tenant_id=tenant_id, asset_id=asset_id,
        run_id=run_id, now=now, expected_incident=expected_incident)
    core, context = load_context(run_id)
    if (context.get("root") != asset_id or context.get("run_id") != run_id
            or core["run"]["incident_id"] != observation.incident_id):
        raise ContractError("canonical context mismatch")
    result = retrieve(core, context, topic="evidence", limit=20)
    expected = {e.ref_id: e.sha256 for e in observation.evidence}
    actual = {e["evidence_id"]: e["payload_hash"] for e in result["matches"]}
    if result["truncated"] or expected != actual:
        raise ContractError("canonical Evidence mismatch")
    return observation
