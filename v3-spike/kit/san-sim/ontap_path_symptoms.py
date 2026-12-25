"""Read-only ONTAP path symptoms derived from a revalidated original Demo play.

This is simulator telemetry, not Enterprise Evidence, Core admission or GAMMA.
"""
from storage_play_binding import bind_play_receipt

SCENARIO = "storage.block.ontap.path-loss"


def project_ontap_path_symptoms(receipt):
    binding = bind_play_receipt(receipt, SCENARIO)
    observations = []
    for phase in receipt["phases"]:
        payload = phase["draft"]["evidence_request"]["payload"]
        active = payload["signals"]["active_paths"]
        observations.append({
            "phase": phase["phase"],
            "active_paths": active,
            "expected_paths": 2,
            "redundancy_degraded": active < 2,
            "service_availability_verified": False,
        })
    return {
        "schema": "aiops.demo.ontap-path-symptoms.v1",
        "classification": "SYNTHETIC_SIMULATOR_TELEMETRY_ONLY",
        "sim_run_id": binding["sim_run_id"],
        "play_receipt_sha256": binding["play_receipt_sha256"],
        "observations": observations,
        "business_impact_qualified": False,
        "root_cause_qualified": False,
        "remediation_executed": False,
        "enterprise_readback_qualified": False,
        "gamma_integration_qualified": False,
        "production_authorized": False,
    }
