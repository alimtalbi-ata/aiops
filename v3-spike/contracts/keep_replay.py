"""Synthetic replay binding; retain native content and stable normalized fields."""
import hashlib
import json
from keep_adapter import normalize_with_evidence

def normalize_native_delivery(native, dto, **scope):
    if not isinstance(native, dict):
        raise ValueError("native object required")
    encoded = json.dumps(native, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode("utf-8")
    if len(encoded) > 65536:
        raise ValueError("native object too large")
    stable = {key: dto[key] for key in ("name", "status", "severity")}
    stable["native_sha256"] = hashlib.sha256(encoded).hexdigest()
    return normalize_with_evidence(stable, **scope)
