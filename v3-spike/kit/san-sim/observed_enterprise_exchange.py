"""Optional Demo client for an explicitly authorized Enterprise Evidence adapter.

The adapter must implement authenticated tenant/Run authorization and durable
server-side source-byte storage/readback. No endpoint or credentials are assumed.
Never retry an ambiguous write. This module cannot qualify server authenticity.
"""
from observed_receiver_preflight import prepare_receiver_batch_from_play
from storage_play_publication import prepare_observed_evidence_handoff, verify_observed_readback_against_play


class UnknownPublicationOutcome(RuntimeError):
    """The write may have happened. Reconcile independently; do not retry."""


def publish_observed_once(receipt, scenario_id, tenant_id, core_run_id, *, adapter):
    """Send three validated source packets once each; fail closed on uncertainty.

    Adapter contract:
      authorize(tenant_id, core_run_id) -> exactly {"tenant_id": ..., "core_run_id": ..., "authorized": True}
      submit(tenant_id, core_run_id, idempotency_key, evidence_request) -> receipt dict
      read(tenant_id, core_run_id, external_id) -> stored evidence_request dict

    The adapter is responsible for authenticating credentials, verifying tenant
    ownership of Core Run, durable writes and independent server reads.
    """
    plan = prepare_receiver_batch_from_play(receipt, scenario_id, tenant_id, core_run_id)
    if adapter is None or any(not callable(getattr(adapter, method, None))
                              for method in ("authorize", "submit", "read")):
        raise ValueError("explicit authorized Enterprise adapter required")
    authorization = adapter.authorize(tenant_id, core_run_id)
    if (type(authorization) is not dict
            or set(authorization) != {"tenant_id", "core_run_id", "authorized"}
            or type(authorization.get("authorized")) is not bool
            or authorization["authorized"] is not True
            or authorization.get("tenant_id") != tenant_id
            or authorization.get("core_run_id") != core_run_id):
        raise ValueError("Enterprise tenant/Core Run authorization denied")
    handoff = prepare_observed_evidence_handoff(receipt, scenario_id)
    if (handoff["play_receipt_sha256"] != plan["play_receipt_sha256"]
            or handoff["observations_sha256"] != plan["observations_sha256"]
            or [(row["external_id"], row["payload"]["input_sha256"])
                for row in handoff["evidence_requests"]]
               != [(row["external_id"], row["source_sha256"])
                   for row in plan["observations"]]):
        raise ValueError("observed source changed between preflight and publication")
    receipts = []
    for item, planned in zip(handoff["evidence_requests"], plan["observations"]):
        try:
            ack = adapter.submit(tenant_id, core_run_id,
                                 planned["idempotency_key"], item)
        except Exception as exc:
            raise UnknownPublicationOutcome(
                "unknown Enterprise publication outcome; no automatic retry") from exc
        if (type(ack) is not dict or ack.get("tenant_id") != tenant_id
                or ack.get("core_run_id") != core_run_id
                or ack.get("external_id") != planned["external_id"]
                or ack.get("source_sha256") != planned["source_sha256"]
                or ack.get("idempotency_key") != planned["idempotency_key"]):
            raise UnknownPublicationOutcome(
                "unverified Enterprise acknowledgement; no automatic retry")
        receipts.append(ack)
    try:
        stored = [adapter.read(tenant_id, core_run_id, planned["external_id"])
                  for planned in plan["observations"]]
    except Exception as exc:
        raise UnknownPublicationOutcome(
            "independent Enterprise readback unavailable; reconcile, do not retry") from exc
    try:
        check = verify_observed_readback_against_play(receipt, scenario_id, stored)
    except (ValueError, TypeError, KeyError) as exc:
        raise UnknownPublicationOutcome(
            "Enterprise readback mismatch after write; reconcile, do not retry") from exc
    # The caller-owned play may be mutable while external callbacks execute.
    # Never report a successful readback for a different source snapshot.
    try:
        final_handoff = prepare_observed_evidence_handoff(receipt, scenario_id)
    except (ValueError, TypeError, KeyError) as exc:
        raise UnknownPublicationOutcome(
            "observed source invalidated during Enterprise publication; reconcile, do not retry") from exc
    if (final_handoff["play_receipt_sha256"] != plan["play_receipt_sha256"]
            or final_handoff["observations_sha256"] != plan["observations_sha256"]):
        raise UnknownPublicationOutcome(
            "observed source changed during Enterprise publication; reconcile, do not retry")
    return {"schema": "aiops.demo.observed-enterprise-exchange.v1",
            "tenant_id": tenant_id, "core_run_id": core_run_id,
            "packet_count": 3, "acknowledgements": receipts,
            "content_readback": check,
            "adapter_authentication_independently_qualified": False,
            "gamma_readback_qualified": False,
            "production_authorized": False}


def reconcile_observed_read_only(receipt, scenario_id, tenant_id, core_run_id, *, adapter):
    """Read-only reconciliation after UNKNOWN; never submit or replay a write.

    This checks content against the original play, not independent proof of
    server authentication or durable storage. Adapter authorization is required.
    """
    plan = prepare_receiver_batch_from_play(receipt, scenario_id, tenant_id, core_run_id)
    if adapter is None or any(not callable(getattr(adapter, method, None))
                              for method in ("authorize", "read")):
        raise ValueError("explicit authorized Enterprise read adapter required")
    authorization = adapter.authorize(tenant_id, core_run_id)
    if (type(authorization) is not dict
            or set(authorization) != {"tenant_id", "core_run_id", "authorized"}
            or type(authorization.get("authorized")) is not bool
            or authorization["authorized"] is not True
            or authorization.get("tenant_id") != tenant_id
            or authorization.get("core_run_id") != core_run_id):
        raise ValueError("Enterprise tenant/Core Run authorization denied")
    try:
        stored = [adapter.read(tenant_id, core_run_id, row["external_id"])
                  for row in plan["observations"]]
        content = verify_observed_readback_against_play(receipt, scenario_id, stored)
    except (Exception,) as exc:
        raise UnknownPublicationOutcome(
            "Enterprise reconciliation incomplete or inconsistent; no write attempted") from exc
    return {"schema": "aiops.demo.observed-enterprise-reconciliation.v1",
            "tenant_id": tenant_id, "core_run_id": core_run_id,
            "matched_count": content["matched_count"],
            "write_attempts": 0, "content_readback": content,
            "adapter_authentication_independently_qualified": False,
            "gamma_readback_qualified": False,
            "production_authorized": False}


def reconcile_observed_sources_read_only(receipt, scenario_id, tenant_id,
                                         core_run_id, *, adapter):
    """Reconcile original packet bytes only; never claim full provenance.

    This is the explicit path for the optional HTTP adapter. The legacy
    reconcile_observed_read_only requires a complete stored draft envelope and
    must not be used to fabricate one from local simulator state.
    """
    from observed_enterprise_source_verification import verify_enterprise_source_packets
    try:
        return verify_enterprise_source_packets(
            receipt, scenario_id, tenant_id, core_run_id, adapter=adapter)
    except (ValueError, TypeError, KeyError) as exc:
        raise UnknownPublicationOutcome(
            "Enterprise source-only reconciliation incomplete; no write attempted") from exc


def publish_observed_sources_once(receipt, scenario_id, tenant_id, core_run_id,
                                  *, adapter):
    """Publish original source packets once and verify source-only readback.

    No full provenance, authenticated server or production qualification is
    inferred. Any ambiguous write/read outcome requires read-only reconciliation.
    """
    from observed_enterprise_source_verification import verify_enterprise_source_packets
    plan = prepare_receiver_batch_from_play(receipt, scenario_id, tenant_id, core_run_id)
    if adapter is None or any(not callable(getattr(adapter, method, None))
                              for method in ("authorize", "submit", "read_source")):
        raise ValueError("explicit authorized source-only Enterprise adapter required")
    authorization = adapter.authorize(tenant_id, core_run_id)
    if (type(authorization) is not dict
            or set(authorization) != {"tenant_id", "core_run_id", "authorized"}
            or authorization["authorized"] is not True
            or authorization["tenant_id"] != tenant_id
            or authorization["core_run_id"] != core_run_id):
        raise ValueError("Enterprise tenant/Core Run authorization denied")
    handoff = prepare_observed_evidence_handoff(receipt, scenario_id)
    if (handoff["play_receipt_sha256"] != plan["play_receipt_sha256"]
            or handoff["observations_sha256"] != plan["observations_sha256"]
            or len(plan["observations"]) != 3
            or len(handoff["evidence_requests"]) != 3
            or [(item["external_id"], item["payload"]["input_sha256"])
                for item in handoff["evidence_requests"]]
               != [(item["external_id"], item["source_sha256"])
                   for item in plan["observations"]]):
        raise ValueError("observed source changed between preflight and publication")
    acknowledgements = []
    for draft, planned in zip(handoff["evidence_requests"], plan["observations"]):
        try:
            ack = adapter.submit(tenant_id, core_run_id,
                                 planned["idempotency_key"], draft)
        except Exception as exc:
            raise UnknownPublicationOutcome(
                "unknown Enterprise source publication outcome; no retry") from exc
        if (type(ack) is not dict or ack.get("tenant_id") != tenant_id
                or ack.get("core_run_id") != core_run_id
                or ack.get("external_id") != planned["external_id"]
                or ack.get("source_sha256") != planned["source_sha256"]
                or ack.get("idempotency_key") != planned["idempotency_key"]):
            raise UnknownPublicationOutcome(
                "unverified Enterprise source acknowledgement; no retry")
        acknowledgements.append(ack)
    try:
        readback = verify_enterprise_source_packets(
            receipt, scenario_id, tenant_id, core_run_id, adapter=adapter)
    except Exception as exc:
        raise UnknownPublicationOutcome(
            "source-only readback unavailable; reconcile without writes") from exc
    try:
        final_handoff = prepare_observed_evidence_handoff(receipt, scenario_id)
    except (ValueError, TypeError, KeyError) as exc:
        raise UnknownPublicationOutcome(
            "source-only play invalidated during publication; reconcile without writes") from exc
    if (final_handoff["play_receipt_sha256"] != plan["play_receipt_sha256"]
            or final_handoff["observations_sha256"] != plan["observations_sha256"]):
        raise UnknownPublicationOutcome(
            "source-only play changed during publication; reconcile without writes")
    return {"schema": "aiops.demo.observed-enterprise-source-exchange.v1",
            "tenant_id": tenant_id, "core_run_id": core_run_id,
            "packet_count": 3, "acknowledgements": acknowledgements,
            "source_readback": readback,
            "full_provenance_envelope_verified": False,
            "authenticated_server_readback_qualified": False,
            "gamma_readback_qualified": False,
            "production_authorized": False}
