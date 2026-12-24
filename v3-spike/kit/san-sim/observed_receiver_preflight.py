"""Fail-closed, offline observed Storage receiver request preflight.

No HTTP, credentials, publication or Enterprise/GAMMA qualification occurs here.
"""
import base64
import binascii
import hashlib
import json
import re

MAX_PACKET_BYTES = 65536
MAX_BATCH_BYTES = 262144
PHASES = ("BASELINE", "DEGRADED", "RESTORED")


def prepare_receiver_batch(handoff, tenant_id, core_run_id):
    """Validate immutable packet bytes and canonical identities before any I/O."""
    if (not isinstance(handoff, dict)
            or handoff.get("schema") != "aiops.demo.storage-observed-evidence-handoff.v1"
            or handoff.get("classification") != "SYNTHETIC_LAB_OBSERVED_DRAFTS"
            or handoff.get("enterprise_publication_performed") is not False
            or handoff.get("production_authorized") is not False):
        raise ValueError("unqualified observed handoff")
    if (not isinstance(tenant_id, str)
            or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", tenant_id)
            or not isinstance(core_run_id, str)
            or not re.fullmatch(r"RUN-[A-F0-9]{16}", core_run_id)
            or core_run_id == handoff.get("sim_run_id")):
        raise ValueError("invalid tenant or canonical Core Run identity")
    sim_run_id = handoff.get("sim_run_id")
    if not isinstance(sim_run_id, str) or not re.fullmatch(r"RUN-[A-F0-9]{16}", sim_run_id):
        raise ValueError("invalid simulator Run identity")
    rows = handoff.get("evidence_requests")
    if not isinstance(rows, list) or len(rows) != 3:
        raise ValueError("expected three observed packets")
    result = []
    total = 0
    identities = set()
    for phase, row in zip(PHASES, rows):
        if not isinstance(row, dict):
            raise ValueError("invalid observed packet")
        provenance = row.get("provenance")
        payload = row.get("payload")
        if (not isinstance(provenance, dict) or not isinstance(payload, dict)
                or provenance.get("synthetic") is not True
                or provenance.get("scope") != "LAB"
                or not isinstance(provenance.get("source_contract"), str)
                or provenance["source_contract"] != "aiops-storage-mock/v1"
                or row.get("source") != "aiops-storage-sim-lab/v1"
                or not isinstance(row.get("external_id"), str)
                or not row["external_id"]
                or row["external_id"] in identities):
            raise ValueError("missing observed provenance or duplicate identity")
        identities.add(row["external_id"])
        encoded = payload.get("source_packet_base64")
        digest = payload.get("input_sha256")
        if (not isinstance(encoded, str)
                or len(encoded) > ((MAX_PACKET_BYTES + 2) // 3) * 4
                or not isinstance(digest, str)
                or not re.fullmatch(r"[a-f0-9]{64}", digest)):
            raise ValueError("invalid or oversized source packet")
        try:
            packet = base64.b64decode(encoded, validate=True)
        except (binascii.Error, ValueError) as exc:
            raise ValueError("invalid source packet base64") from exc
        if not packet or len(packet) > MAX_PACKET_BYTES:
            raise ValueError("source packet size")
        if hashlib.sha256(packet).hexdigest() != digest:
            raise ValueError("source packet digest mismatch")
        revision = payload.get("revision")
        if (row.get("phase", phase) != phase
                or provenance.get("input_sha256") != digest
                or provenance.get("profile") != "ontap"
                or payload.get("schema") != "aiops-storage-evidence-draft/v1"
                or payload.get("profile") != "ontap"
                or payload.get("scenario") != "path-loss"
                or payload.get("production_authorized") is not False
                or payload.get("physical_io_verified") is not False
                or row["external_id"] != (sim_run_id + ":" +
                    str(payload.get("simulator_instance")) + ":" + str(len(result) + 1))
                or type(revision) is not int or revision != len(result) + 1
                or provenance.get("revision") != revision
                or payload.get("sim_run_id") != handoff.get("sim_run_id")
                or provenance.get("sim_run_id") != handoff.get("sim_run_id")
                or not isinstance(payload.get("simulator_instance"), str)
                or not payload["simulator_instance"]
                or provenance.get("simulator_instance") != payload["simulator_instance"]):
            raise ValueError("observed phase, revision or simulator identity mismatch")
        try:
            canonical = json.dumps(row, sort_keys=True, separators=(",", ":"),
                                   ensure_ascii=False, allow_nan=False).encode()
        except (ValueError, TypeError) as exc:
            raise ValueError("invalid observed JSON") from exc
        total += len(canonical)
        if total > MAX_BATCH_BYTES:
            raise ValueError("observed batch size")
        result.append({"phase": phase, "external_id": row["external_id"],
                       "source_sha256": digest, "request_bytes": len(canonical),
                       "idempotency_key": hashlib.sha256(json.dumps(
                           [tenant_id, core_run_id, phase, revision,
                            digest], separators=(",", ":")).encode()).hexdigest()})
    return {"schema": "aiops.demo.observed-receiver-preflight.v1",
            "tenant_id": tenant_id, "core_run_id": core_run_id,
            "sim_run_id": handoff.get("sim_run_id"), "observations": result,
            "batch_bytes": total, "packet_count": 3,
            "publication_performed": False,
            "authenticated_readback_qualified": False,
            "gamma_readback_qualified": False,
            "production_authorized": False}


def prepare_receiver_batch_from_play(receipt, scenario_id, tenant_id, core_run_id):
    """Anchor a receiver candidate to a fully revalidated original Storage play.

    Unlike a caller-provided handoff, this path reconstructs all three drafts
    from the immutable source receipt, including source packet JSON semantics.
    This remains offline; no Enterprise authorization or write is performed.
    """
    from storage_play_publication import prepare_observed_evidence_handoff

    handoff = prepare_observed_evidence_handoff(receipt, scenario_id)
    candidate = prepare_receiver_batch(handoff, tenant_id, core_run_id)
    return {**candidate,
            "source_play_revalidated": True,
            "play_receipt_sha256": handoff["play_receipt_sha256"],
            "observations_sha256": handoff["observations_sha256"]}
