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
