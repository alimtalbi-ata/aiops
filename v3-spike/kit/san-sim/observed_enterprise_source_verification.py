"""Read-only verification of three Enterprise packets against the original Demo play.

This proves content equality only. It never writes, retries or fabricates a
server-side provenance envelope, authentication qualification or GAMMA status.
"""
import hashlib

from observed_receiver_preflight import prepare_receiver_batch_from_play
from storage_play_publication import prepare_observed_evidence_handoff


def verify_enterprise_source_packets(receipt, scenario_id, tenant_id, core_run_id,
                                     *, adapter):
    plan = prepare_receiver_batch_from_play(receipt, scenario_id, tenant_id, core_run_id)
    if adapter is None or any(not callable(getattr(adapter, name, None))
                              for name in ("authorize", "read_source")):
        raise ValueError("explicit authorized source-only adapter required")
    authorization = adapter.authorize(tenant_id, core_run_id)
    if (type(authorization) is not dict
            or set(authorization) != {"tenant_id", "core_run_id", "authorized"}
            or authorization["authorized"] is not True
            or authorization["tenant_id"] != tenant_id
            or authorization["core_run_id"] != core_run_id):
        raise ValueError("Enterprise authorization denied")
    handoff = prepare_observed_evidence_handoff(receipt, scenario_id)
    if (handoff["play_receipt_sha256"] != plan["play_receipt_sha256"]
            or handoff["observations_sha256"] != plan["observations_sha256"]):
        raise ValueError("original play changed")
    if (len(plan["observations"]) != 3 or len(handoff["evidence_requests"]) != 3):
        raise ValueError("expected three original phases")
    for expected, draft in zip(plan["observations"], handoff["evidence_requests"]):
        if (draft.get("external_id") != expected["external_id"]
                or draft.get("payload", {}).get("input_sha256")
                   != expected["source_sha256"]):
            raise ValueError("original handoff identity mismatch")
        result = adapter.read_source(tenant_id, core_run_id, expected["external_id"])
        if (type(result) is not dict or result.get("tenant_id") != tenant_id
                or result.get("core_run_id") != core_run_id
                or result.get("external_id") != expected["external_id"]
                or result.get("source_sha256") != expected["source_sha256"]
                or not isinstance(result.get("source_bytes"), bytes)
                or hashlib.sha256(result["source_bytes"]).hexdigest()
                   != expected["source_sha256"]):
            raise ValueError("Enterprise original source packet mismatch")
    final = prepare_receiver_batch_from_play(receipt, scenario_id, tenant_id, core_run_id)
    if (final["play_receipt_sha256"] != plan["play_receipt_sha256"]
            or final["observations_sha256"] != plan["observations_sha256"]):
        raise ValueError("source changed during independent readback")
    return {"schema": "aiops.demo.enterprise-source-only-readback.v1",
            "tenant_id": tenant_id, "core_run_id": core_run_id,
            "matched_count": 3, "write_attempts": 0,
            "source_packet_bytes_verified": True,
            "full_provenance_envelope_verified": False,
            "authenticated_server_readback_qualified": False,
            "gamma_readback_qualified": False,
            "production_authorized": False}
