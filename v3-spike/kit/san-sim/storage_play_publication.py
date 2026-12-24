"""Explicit bridge for observed Storage play and existing synthetic Core/Evidence publication.

The model publisher accepts a four-alert synthetic batch; the separate explicit
observed handoff uses caller-owned callbacks and is never implicitly invoked.
Keep both proof classes separate.
"""

import hashlib
import json
import re

from storage_play_binding import bind_play_receipt


def publish_bound_model(receipt, scenario_id, tick, core_port, evidence_port,
                        token, *, publisher):
    """Preflight observed play before one explicitly injected publication attempt.

    The caller owns authorization, idempotency and recovery of uncertain writes.
    Never retry here. The returned receipt never claims observed drafts were
    persisted or that GAMMA readback was qualified.
    """
    manifest = observed_evidence_manifest(receipt, scenario_id)
    if publisher is None or not callable(publisher):
        raise ValueError("explicit trusted publisher required")
    if type(tick) is not int or not 1 <= tick <= 10000:
        raise ValueError("invalid bounded tick")
    # Import lazily so offline preflight remains independent of Enterprise code.
    from storage_ingestion_adapter import publish_lab
    publication = publish_lab(scenario_id, tick, core_port, evidence_port,
                              token, publisher=publisher)
    if (not isinstance(publication, dict)
            or publication.get("schema") != "aiops.demo.storage-publication-receipt.v1"
            or publication.get("scenario_id") != scenario_id
            or type(publication.get("tick")) is not int or publication["tick"] != tick
            or publication.get("classification") != "SYNTHETIC_LAB_PUBLICATION"
            or publication.get("production_authorized") is not False
            or publication.get("gamma_readback_qualified") is not False
            or publication.get("verify_qualified") is not False
            or publication.get("core_evidence_readback_reported") is not True
            or type(publication.get("evidence_count")) is not int
            or publication["evidence_count"] != 4
            or not isinstance(publication.get("run_id"), str)
            or not re.fullmatch(r"RUN-[A-F0-9]{16}", publication["run_id"])
            or publication["run_id"] == manifest["sim_run_id"]
            or not isinstance(publication.get("incident_id"), str)
            or not re.fullmatch(r"INC-CI-INGEST-[a-f0-9]{32}", publication["incident_id"])):
        raise ValueError("unexpected synthetic publication classification")
    return {
        "schema": "aiops.demo.storage-play-publication-link.v1",
        "classification": "OBSERVED_PLAY_WITH_MODEL_GENERATED_CORE_BATCH",
        "scenario_id": scenario_id,
        "sim_run_id": manifest["sim_run_id"],
        "play_receipt_sha256": manifest["play_receipt_sha256"],
        "observed_evidence_manifest": manifest,
        "core_run_id": publication["run_id"],
        "core_incident_id": publication["incident_id"],
        "core_evidence_count": publication["evidence_count"],
        "observed_drafts_persisted": False,
        "core_evidence_readback_reported": publication["core_evidence_readback_reported"],
        "gamma_readback_qualified": False,
        "verify_qualified": False,
        "production_authorized": False,
    }


def observed_evidence_manifest(receipt, scenario_id):
    """Read-only identity manifest; never claim Enterprise persistence."""
    binding = bind_play_receipt(receipt, scenario_id)
    entries = []
    for phase in receipt["phases"]:
        request = phase["draft"]["evidence_request"]
        payload = request["payload"]
        provenance = request["provenance"]
        entries.append({
            "phase": phase["phase"],
            "revision": phase["revision"],
            "external_id": request["external_id"],
            "source": request["source"],
            "input_sha256": payload["input_sha256"],
            "source_contract": provenance["source_contract"],
            "scope": provenance["scope"],
            "synthetic": True,
        })
    canonical = json.dumps(entries, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    return {
        "schema": "aiops.demo.storage-observed-evidence-manifest.v1",
        "observations_sha256": hashlib.sha256(canonical).hexdigest(),
        "scenario_id": scenario_id,
        "sim_run_id": binding["sim_run_id"],
        "play_receipt_sha256": binding["play_receipt_sha256"],
        "observations": entries,
        "enterprise_publication_performed": False,
        "observed_drafts_persisted": False,
        "gamma_readback_qualified": False,
        "production_authorized": False,
    }


def prepare_observed_evidence_handoff(receipt, scenario_id):
    """Prepare exact observed drafts for an authorized future Evidence transport.

    No endpoint, credentials, I/O, automatic retry or Enterprise write. Consumers
    must negotiate and validate the actual Evidence API before sending anything.
    """
    manifest = observed_evidence_manifest(receipt, scenario_id)
    drafts = []
    for phase, identity in zip(receipt["phases"], manifest["observations"]):
        request = phase["draft"]["evidence_request"]
        # Deep copy JSON data to prevent caller mutations changing the receipt.
        copied = json.loads(json.dumps(request, sort_keys=True))
        if (copied.get("external_id") != identity["external_id"]
                or copied.get("source") != identity["source"]
                or copied["payload"]["input_sha256"] != identity["input_sha256"]):
            raise ValueError("observed Evidence identity changed")
        drafts.append(copied)
    if len(drafts) != 3:
        raise ValueError("unexpected observed Evidence draft count")
    return {
        "schema": "aiops.demo.storage-observed-evidence-handoff.v1",
        "classification": "SYNTHETIC_LAB_OBSERVED_DRAFTS",
        "scenario_id": scenario_id,
        "sim_run_id": manifest["sim_run_id"],
        "play_receipt_sha256": manifest["play_receipt_sha256"],
        "observations_sha256": manifest["observations_sha256"],
        "evidence_requests": drafts,
        "transport_contract_qualified": False,
        "enterprise_publication_performed": False,
        "observed_drafts_persisted": False,
        "gamma_readback_qualified": False,
        "production_authorized": False,
    }


def verify_observed_evidence_readback(handoff, items):
    """Compare independent Evidence readback against all three observed packets.

    This validates content identity only; it cannot establish server authenticity,
    tenant authorization or GAMMA visibility. No network I/O occurs here.
    """
    if (not isinstance(handoff, dict)
            or handoff.get("schema") != "aiops.demo.storage-observed-evidence-handoff.v1"
            or handoff.get("classification") != "SYNTHETIC_LAB_OBSERVED_DRAFTS"
            or handoff.get("production_authorized") is not False
            or handoff.get("enterprise_publication_performed") is not False
            or handoff.get("observed_drafts_persisted") is not False):
        raise ValueError("unqualified observed handoff")
    drafts = handoff.get("evidence_requests")
    if (not isinstance(drafts, list) or len(drafts) != 3
            or not isinstance(items, list) or len(items) != 3):
        raise ValueError("observed Evidence readback count mismatch")
    expected = {}
    for draft in drafts:
        if not isinstance(draft, dict) or not isinstance(draft.get("payload"), dict):
            raise ValueError("invalid observed Evidence draft")
        key = draft.get("external_id")
        if not isinstance(key, str) or key in expected:
            raise ValueError("duplicate observed Evidence identity")
        expected[key] = draft
    seen = set()
    for item in items:
        if not isinstance(item, dict):
            raise ValueError("invalid observed Evidence readback")
        key = item.get("external_id")
        if not isinstance(key, str) or key in seen or key not in expected:
            raise ValueError("foreign or duplicate observed Evidence")
        original = expected[key]
        if (item.get("source") != original.get("source")
                or item.get("claim") != original.get("claim")
                or type(item.get("confidence")) is not type(original.get("confidence"))
                or item.get("confidence") != original.get("confidence")
                or json.dumps(item.get("provenance"), sort_keys=True, allow_nan=False)
                   != json.dumps(original.get("provenance"), sort_keys=True, allow_nan=False)
                or json.dumps(item.get("payload"), sort_keys=True, allow_nan=False)
                   != json.dumps(original.get("payload"), sort_keys=True, allow_nan=False)):
            raise ValueError("observed Evidence readback content mismatch")
        seen.add(key)
    if seen != set(expected):
        raise ValueError("incomplete observed Evidence readback")
    return {
        "schema": "aiops.demo.storage-observed-evidence-readback-check.v1",
        "classification": "CONTENT_MATCH_ONLY",
        "scenario_id": handoff["scenario_id"],
        "sim_run_id": handoff["sim_run_id"],
        "observations_sha256": handoff["observations_sha256"],
        "matched_count": 3,
        "authenticated_server_readback_qualified": False,
        "gamma_readback_qualified": False,
        "production_authorized": False,
    }


def check_legacy_evidence_transport_bounds(handoff):
    """Fail closed before any write to the existing 64 KiB legacy Evidence API.

    Match the existing legacy transport JSON encoding exactly (default separators).\n    This is only a size preflight, not endpoint compatibility or authorization.
    Do not silently drop source_packet_base64: it is needed for provenance.
    """
    if (not isinstance(handoff, dict)
            or handoff.get("schema") != "aiops.demo.storage-observed-evidence-handoff.v1"
            or handoff.get("classification") != "SYNTHETIC_LAB_OBSERVED_DRAFTS"
            or handoff.get("enterprise_publication_performed") is not False
            or handoff.get("production_authorized") is not False):
        raise ValueError("unqualified observed handoff")
    drafts = handoff.get("evidence_requests")
    if not isinstance(drafts, list) or len(drafts) != 3:
        raise ValueError("invalid observed draft count")
    sizes = []
    for draft in drafts:
        if not isinstance(draft, dict):
            raise ValueError("invalid observed draft")
        try:
            raw = json.dumps(draft, allow_nan=False).encode("utf-8")
        except (TypeError, ValueError, OverflowError) as exc:
            raise ValueError("invalid observed JSON") from exc
        sizes.append(len(raw))
    if any(size > 65536 for size in sizes):
        raise ValueError("observed packet exceeds existing Evidence transport bounds")
    return {
        "schema": "aiops.demo.storage-evidence-transport-bounds.v1",
        "request_sizes_bytes": sizes,
        "max_request_bytes": 65536,
        "size_preflight_passed": True,
        "endpoint_contract_qualified": False,
        "publication_performed": False,
        "production_authorized": False,
    }


def prepare_compact_observed_evidence(receipt, scenario_id):
    """Lossless-reference compact Evidence preview; original packets stay in handoff.

    This is NOT a substitute for the full source packet: downstream consumers
    need access to the separately retained original and must verify its SHA256.
    No publication, API negotiation or server-side retrieval is implied.
    """
    handoff = prepare_observed_evidence_handoff(receipt, scenario_id)
    compact = []
    for phase, request in zip(("BASELINE", "DEGRADED", "RESTORED"),
                              handoff["evidence_requests"]):
        payload = request["payload"]
        source_packet = payload["source_packet_base64"]
        if not isinstance(source_packet, str) or not source_packet:
            raise ValueError("missing original observed source packet")
        record = {
            "source": request["source"],
            "external_id": request["external_id"],
            "phase": phase,
            "provenance": request["provenance"],
            "payload": {key: value for key, value in payload.items()
                        if key != "source_packet_base64"},
            "source_packet_reference": {
                "encoding": "base64",
                "input_sha256": payload["input_sha256"],
                "original_retained_in_handoff": True,
                "external_retrieval_qualified": False,
            },
        }
        compact.append(record)
    sizes = [len(json.dumps(row, allow_nan=False, separators=(",", ":")).encode())
             for row in compact]
    if any(size > 65536 for size in sizes):
        raise ValueError("compact observed Evidence exceeds legacy bounds")
    return {
        "schema": "aiops.demo.storage-observed-evidence-compact-preview.v1",
        "classification": "SYNTHETIC_LAB_COMPACT_REFERENCE_ONLY",
        "scenario_id": scenario_id,
        "sim_run_id": handoff["sim_run_id"],
        "play_receipt_sha256": handoff["play_receipt_sha256"],
        "observations_sha256": handoff["observations_sha256"],
        "records": compact,
        "request_sizes_bytes": sizes,
        "source_packet_transport_qualified": False,
        "enterprise_publication_performed": False,
        "gamma_readback_qualified": False,
        "production_authorized": False,
    }


def verify_observed_readback_against_play(receipt, scenario_id, items):
    """Anchor a readback comparison to the independently validated source play.

    Never accept a caller-supplied handoff as its own authority: reconstruct
    expected requests and hashes from the original ONTAP simulator receipt.
    """
    handoff = prepare_observed_evidence_handoff(receipt, scenario_id)
    result = verify_observed_evidence_readback(handoff, items)
    return {
        **result,
        "play_receipt_sha256": handoff["play_receipt_sha256"],
        "source_play_revalidated": True,
        "authenticated_server_readback_qualified": False,
        "gamma_readback_qualified": False,
        "production_authorized": False,
    }


def submit_observed_evidence_once(receipt, scenario_id, *, submit, readback):
    """Explicit, non-retrying observed Evidence handoff through caller-owned transport.

    The caller must independently authenticate/authorize its Enterprise session
    and resolve uncertain partial writes. This helper cannot certify the server
    identity, tenant ACL or GAMMA visibility. No default endpoint is provided.
    """
    if not callable(submit) or not callable(readback):
        raise ValueError("explicit Evidence submit and readback required")
    handoff = prepare_observed_evidence_handoff(receipt, scenario_id)
    # Reject duplicate or malformed external identities before any write.
    identities = [draft.get("external_id") for draft in handoff["evidence_requests"]]
    if (any(not isinstance(identity, str) or not identity for identity in identities)
            or len(set(identities)) != len(identities)):
        raise ValueError("duplicate or invalid observed Evidence external identity")
    # Reject incompatible legacy requests before the first irreversible write.
    check_legacy_evidence_transport_bounds(handoff)
    submitted = []
    for request in handoff["evidence_requests"]:
        # Exactly one call per phase; an exception terminates without retry.
        result = submit(json.loads(json.dumps(request, allow_nan=False)))
        if (type(result) is not dict
                or result.get("external_id") != request["external_id"]
                or not isinstance(result.get("evidence_id"), str)
                or not re.fullmatch(r"[A-Za-z0-9_.-]{1,128}", result["evidence_id"])
                or any(result["evidence_id"] == row["evidence_id"] for row in submitted)):
            raise ValueError("unverified observed Evidence submission receipt")
        submitted.append({"external_id": request["external_id"],
                          "evidence_id": result["evidence_id"]})
    # Readback is independent of the submit response and must carry the
    # original full source packet, not just its hash or compact reference.
    items = readback(tuple(row["evidence_id"] for row in submitted))
    if type(items) is not list or len(items) != len(submitted):
        raise ValueError("observed Evidence readback IDs mismatch")
    expected_ids = {row["evidence_id"] for row in submitted}
    actual_ids = set()
    for row in items:
        if (type(row) is not dict or type(row.get("evidence_id")) is not str
                or row["evidence_id"] not in expected_ids
                or row["evidence_id"] in actual_ids):
            raise ValueError("observed Evidence readback IDs mismatch")
        actual_ids.add(row["evidence_id"])
    if actual_ids != expected_ids:
        raise ValueError("observed Evidence readback IDs mismatch")
    # Bind each persisted ID to the same external identity as its submission.
    # A set-only check permits cross-wired IDs while content still matches.
    expected_by_id = {row["evidence_id"]: row["external_id"] for row in submitted}
    if any(row.get("external_id") != expected_by_id[row["evidence_id"]]
           for row in items):
        raise ValueError("observed Evidence readback identity mismatch")
    # A caller callback can mutate the shared receipt object between submission
    # and verification. Never accept a newly substituted play as the authority.
    check = verify_observed_readback_against_play(receipt, scenario_id, items)
    if check["play_receipt_sha256"] != handoff["play_receipt_sha256"]:
        raise ValueError("observed source play changed during Evidence handoff")
    return {
        "schema": "aiops.demo.storage-observed-explicit-handoff-result.v1",
        "classification": "CALLER_TRANSPORT_CONTENT_CHECK_ONLY",
        "scenario_id": scenario_id,
        "sim_run_id": handoff["sim_run_id"],
        "play_receipt_sha256": handoff["play_receipt_sha256"],
        "submission_receipts": submitted,
        "content_check": check,
        "authenticated_server_readback_qualified": False,
        "tenant_acl_qualified": False,
        "gamma_readback_qualified": False,
        "production_authorized": False,
    }
