"""Explicit bridge for observed Storage play and existing synthetic Core/Evidence publication.

This does NOT publish the observed evidence drafts: the existing publisher only
accepts a model-generated four-alert batch. Keep both proof classes separate.
"""
import hashlib
import json

from storage_play_binding import bind_play_receipt


def publish_bound_model(receipt, scenario_id, tick, core_port, evidence_port,
                        token, *, publisher):
    """Preflight observed play before one explicitly injected publication attempt.

    The caller owns authorization, idempotency and recovery of uncertain writes.
    Never retry here. The returned receipt never claims observed drafts were
    persisted or that GAMMA readback was qualified.
    """
    binding = bind_play_receipt(receipt, scenario_id)
    if publisher is None or not callable(publisher):
        raise ValueError("explicit trusted publisher required")
    if type(tick) is not int or not 1 <= tick <= 10000:
        raise ValueError("invalid bounded tick")
    # Import lazily so offline preflight remains independent of Enterprise code.
    from storage_ingestion_adapter import publish_lab
    publication = publish_lab(scenario_id, tick, core_port, evidence_port,
                              token, publisher=publisher)
    if (publication.get("scenario_id") != scenario_id
            or publication.get("classification") != "SYNTHETIC_LAB_PUBLICATION"
            or publication.get("production_authorized") is not False):
        raise ValueError("unexpected synthetic publication classification")
    return {
        "schema": "aiops.demo.storage-play-publication-link.v1",
        "classification": "OBSERVED_PLAY_WITH_MODEL_GENERATED_CORE_BATCH",
        "scenario_id": scenario_id,
        "sim_run_id": binding["sim_run_id"],
        "play_receipt_sha256": binding["play_receipt_sha256"],
        "core_run_id": publication["run_id"],
        "core_incident_id": publication["incident_id"],
        "core_evidence_count": publication["evidence_count"],
        "observed_drafts_persisted": False,
        "core_evidence_readback_reported": publication["core_evidence_readback_reported"],
        "gamma_readback_qualified": False,
        "verify_qualified": False,
        "production_authorized": False,
    }
