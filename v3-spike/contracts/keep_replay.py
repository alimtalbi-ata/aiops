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
    # Only an explicitly supplied provider fingerprint may group deliveries.
    # Never substitute the alert name or Keep's generated delivery UUID.
    fingerprint = scope.pop("provider_fingerprint", None)
    if fingerprint is not None:
        stable["lifecycle_id"] = lifecycle_identity(tenant=scope["tenant"],
            instance=scope["instance"], ci=scope["ci"], provider_fingerprint=fingerprint)
    stable["native_sha256"] = hashlib.sha256(encoded).hexdigest()
    return normalize_with_evidence(stable, **scope)

def lifecycle_identity(*, tenant, instance, ci, provider_fingerprint):
    """Scoped grouping key, not a delivery ID or proof of recovery."""
    from keep_adapter import _ID
    for value in (tenant, instance, ci):
        if not isinstance(value,str) or not _ID.fullmatch(value):
            raise ValueError("invalid lifecycle scope")
    if (not isinstance(provider_fingerprint,str) or not 1<=len(provider_fingerprint)<=256
            or any(not 33<=ord(c)<=126 for c in provider_fingerprint)):
        raise ValueError("invalid provider fingerprint")
    encoded=json.dumps(["keep-lifecycle-v1",tenant,instance,ci,provider_fingerprint],
                       separators=(",",":"),ensure_ascii=True).encode("ascii")
    return hashlib.sha256(encoded).hexdigest()

def native_fingerprint(provider, native):
    """Single-alert native payload only; absent identity means no correlation."""
    if type(native) is not dict:
        raise ValueError("native object required")
    if provider == "prometheus":
        value = native.get("fingerprint")
    elif provider == "grafana":
        # Grafana webhook groups must be split by the trusted caller.
        if "alerts" in native:
            raise ValueError("single Grafana alert required")
        value = native.get("fingerprint")
    elif provider == "zabbix":
        # Event IDs can differ between problem and recovery; do not guess.
        return None
    else:
        raise ValueError("unsupported provider")
    if value is None:
        return None
    if not isinstance(value,str) or not 1<=len(value)<=256 or any(not 33<=ord(c)<=126 for c in value):
        raise ValueError("invalid native fingerprint")
    return value
