"""Enterprise-owned, transport-independent observed Evidence admission checks.

This module deliberately does not authenticate callers, authorize tenant/Run
ownership, write a database or expose an endpoint. Those MUST be server-owned.
"""
import base64
import binascii
import hashlib
import json
import re

MAX_SOURCE_BYTES = 65536
TENANT_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}\\Z")
RUN_RE = re.compile(r"RUN-[A-F0-9]{16}\\Z")
HEX_RE = re.compile(r"[a-f0-9]{64}\\Z")


def validate_observed_source(*, tenant_id, run_id, external_id,
                             source_base64, source_sha256, idempotency_key):
    """Validate immutable original source bytes before authorized persistence."""
    if not isinstance(tenant_id, str) or not TENANT_RE.fullmatch(tenant_id):
        raise ValueError("invalid tenant identity")
    if not isinstance(run_id, str) or not RUN_RE.fullmatch(run_id):
        raise ValueError("invalid canonical Core Run identity")
    if not isinstance(external_id, str) or not 1 <= len(external_id) <= 256:
        raise ValueError("invalid external evidence identity")
    if not isinstance(source_sha256, str) or not HEX_RE.fullmatch(source_sha256):
        raise ValueError("invalid source digest")
    if not isinstance(idempotency_key, str) or not HEX_RE.fullmatch(idempotency_key):
        raise ValueError("invalid idempotency key")
    if not isinstance(source_base64, str) or len(source_base64) > 4 * ((MAX_SOURCE_BYTES + 2) // 3):
        raise ValueError("oversized encoded source")
    try:
        raw = base64.b64decode(source_base64, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise ValueError("invalid base64 source") from exc
    if not raw or len(raw) > MAX_SOURCE_BYTES:
        raise ValueError("invalid source byte length")
    digest = hashlib.sha256(raw).hexdigest()
    if digest != source_sha256:
        raise ValueError("source digest mismatch")
    return {"tenant_id": tenant_id, "run_id": run_id,
            "external_id": external_id, "source_sha256": digest,
            "source_bytes": raw, "source_size": len(raw),
            "idempotency_key": idempotency_key}


def immutable_conflict(existing, incoming):
    """Same tenant/Run/idempotency key may only replay identical source identity."""
    keys = ("tenant_id", "run_id", "external_id", "source_sha256",
            "source_size", "idempotency_key")
    return any(existing.get(k) != incoming.get(k) for k in keys)
