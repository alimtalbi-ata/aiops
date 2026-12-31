"""Fail-closed reference verifier for signed AIOps context envelopes."""
import hashlib
import hmac
import json
import re
from collections.abc import Mapping

RUN = re.compile(r"RUN-CI-[0-9a-f]{16}")
INCIDENT = re.compile(r"INC-CI-[0-9a-f]{32}")
DIGEST = re.compile(r"[0-9a-f]{64}")
NONCE = re.compile(r"[A-Za-z0-9_-]{22,128}")
FIELDS = {"issuer", "tenant_id", "actor_id", "run_id", "incident_id",
          "issued_at", "expires_at", "nonce", "evidence_refs"}


class EnvelopeRejected(ValueError):
    pass


def canonical(payload):
    try:
        return json.dumps(payload, sort_keys=True, separators=(",", ":"),
                          ensure_ascii=False, allow_nan=False).encode("utf-8")
    except (TypeError, ValueError, UnicodeError) as exc:
        raise EnvelopeRejected("invalid canonical JSON") from exc


def sign_payload(payload, key):
    if not isinstance(key, bytes) or len(key) < 32:
        raise EnvelopeRejected("key must contain at least 256 bits")
    return hmac.new(key, canonical(payload), hashlib.sha256).hexdigest()


def verify_context_envelope(envelope, *, trusted_keys, expected_tenant,
                            expected_actor, now, consumed_nonces,
                            evidence_lookup, max_ttl_seconds=300,
                            clock_skew_seconds=30):
    """Dependencies must be server-owned; this primitive grants no LIVE authority."""
    if not isinstance(envelope, Mapping) or set(envelope) != {"key_id", "payload", "signature"}:
        raise EnvelopeRejected("invalid envelope schema")
    key_id, payload, signature = envelope["key_id"], envelope["payload"], envelope["signature"]
    if not isinstance(key_id, str) or key_id not in trusted_keys:
        raise EnvelopeRejected("unknown issuer key")
    key = trusted_keys[key_id]
    if not isinstance(key, bytes) or len(key) < 32:
        raise EnvelopeRejected("invalid trusted key")
    if not isinstance(payload, Mapping) or set(payload) != FIELDS:
        raise EnvelopeRejected("invalid payload schema")
    if not isinstance(signature, str) or not re.fullmatch(r"[0-9a-f]{64}", signature):
        raise EnvelopeRejected("invalid signature encoding")
    expected = hmac.new(key, canonical(payload), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(signature, expected):
        raise EnvelopeRejected("signature mismatch")
    if payload["issuer"] != key_id:
        raise EnvelopeRejected("issuer/key mismatch")
    if payload["tenant_id"] != expected_tenant or payload["actor_id"] != expected_actor:
        raise EnvelopeRejected("tenant or actor mismatch")
    run_id, incident_id = payload["run_id"], payload["incident_id"]
    if not isinstance(run_id, str) or not RUN.fullmatch(run_id):
        raise EnvelopeRejected("invalid run id")
    if not isinstance(incident_id, str) or not INCIDENT.fullmatch(incident_id):
        raise EnvelopeRejected("invalid incident id")
    issued, expires = payload["issued_at"], payload["expires_at"]
    if any(type(x) is not int for x in (issued, expires, now)):
        raise EnvelopeRejected("timestamps must be integer Unix seconds")
    if expires <= issued or expires - issued > max_ttl_seconds:
        raise EnvelopeRejected("invalid lifetime")
    if issued > now + clock_skew_seconds or expires <= now:
        raise EnvelopeRejected("expired or not-yet-valid envelope")
    nonce = payload["nonce"]
    if not isinstance(nonce, str) or not NONCE.fullmatch(nonce):
        raise EnvelopeRejected("invalid nonce")
    if nonce in consumed_nonces:
        raise EnvelopeRejected("replayed nonce")
    refs = payload["evidence_refs"]
    if not isinstance(refs, list) or not refs:
        raise EnvelopeRejected("evidence refs required")
    seen = set()
    for ref in refs:
        if not isinstance(ref, Mapping) or set(ref) != {"evidence_id", "sha256"}:
            raise EnvelopeRejected("invalid evidence reference")
        eid, digest = ref["evidence_id"], ref["sha256"]
        if not isinstance(eid, str) or not eid or eid in seen:
            raise EnvelopeRejected("duplicate or invalid evidence id")
        if not isinstance(digest, str) or not DIGEST.fullmatch(digest):
            raise EnvelopeRejected("invalid evidence digest")
        stored = evidence_lookup(eid)
        if (not isinstance(stored, Mapping) or stored.get("sha256") != digest
                or stored.get("tenant_id") != expected_tenant
                or stored.get("run_id") != run_id
                or stored.get("incident_id") != incident_id
                or stored.get("verified") is not True):
            raise EnvelopeRejected("evidence missing, cross-tenant, or unverified")
        seen.add(eid)
    # Production storage must make this check-and-consume atomic across workers.
    consumed_nonces.add(nonce)
    return {"issuer": key_id, "tenant_id": expected_tenant,
            "actor_id": expected_actor, "run_id": run_id,
            "incident_id": incident_id, "verified": True,
            "envelope_digest": hashlib.sha256(canonical(payload)).hexdigest(),
            "production_authorized": False}
