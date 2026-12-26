"""Offline synthetic Keep envelope adapter. No transport or LIVE admission."""
import hashlib
import json
import re
from datetime import datetime

_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}")
_DOMAINS = {"system", "storage", "network", "application", "endpoint", "cloud", "virtualization", "database"}
_STATUSES = {"firing", "resolved", "acknowledged", "suppressed", "pending", "maintenance"}
_SEVERITIES = {"critical", "high", "warning", "info", "low"}

def normalize_with_evidence(payload, *, tenant, instance, ci, domain, delivery_id, at):
    """Scope, delivery ID and time are supplied by trusted synthetic caller."""
    for value in (tenant, instance, ci, delivery_id):
        if not isinstance(value, str) or not _ID.fullmatch(value):
            raise ValueError("invalid trusted identity")
    if domain not in _DOMAINS:
        raise ValueError("invalid domain")
    if not isinstance(at, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(\.[0-9]{1,6})?Z", at):
        raise ValueError("invalid UTC time")
    datetime.fromisoformat(at.replace("Z", "+00:00"))
    if not isinstance(payload, dict) or payload.get("status") not in _STATUSES or payload.get("severity") not in _SEVERITIES:
        raise ValueError("invalid alert")
    if not isinstance(payload.get("name"), str) or not payload["name"].strip():
        raise ValueError("missing alert name")
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode("utf-8")
    if len(raw) > 65536:
        raise ValueError("oversized alert")
    envelope = dict(tenant=tenant, instance=instance, event=delivery_id, domain=domain,
                ci=ci, mode="SYNTHETIC", at=at, digest=hashlib.sha256(raw).hexdigest())


    return envelope, raw

def normalize(payload, **scope):
    return normalize_with_evidence(payload, **scope)[0]

def verify_evidence(envelope, raw):
    """Verify canonical payload bytes before forwarding to an evidence sink."""
    return isinstance(raw, bytes) and len(raw) <= 65536 and hashlib.sha256(raw).hexdigest() == envelope.get("digest")
