"""Offline projection only; does not register documents or modify historical storage."""
from enterprise_context import digest
from sre_skill_candidate import candidate

def project(resource, historical_tick, activation_tick):
    for tick in (historical_tick, activation_tick):
        if type(tick) is not int or tick < 1:
            raise ValueError("invalid logical tick")
    row = candidate(resource)
    refs = [] if historical_tick < activation_tick else [row]
    result = {"classification": "UNAPPROVED_SRE_ACTIVATION_PROTOTYPE",
              "resource": resource, "historical_tick": historical_tick,
              "activation_tick": activation_tick, "references": refs,
              "runtime_registered": False, "production_authorized": False,
              "operational_decision": "DENY"}
    return {**result, "sha256": digest(result)}
