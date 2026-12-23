"""Projection only: no Core writes, no recovery claims, no LIVE."""
import hashlib
import json
from keep_adapter import verify_evidence
from event_store import VALIDATOR

def project_firing(envelope, evidence, *, tenant, instance):
    VALIDATOR.validate(envelope)
    if (envelope["tenant"], envelope["instance"]) != (tenant, instance):
        raise PermissionError("source scope mismatch")
    if not verify_evidence(envelope, evidence):
        raise ValueError("invalid evidence")
    dto = json.loads(evidence)
    if dto.get("status") != "firing":
        raise ValueError("only firing alerts can enter incident projection")
    identity = json.dumps([tenant, instance, envelope["event"], envelope["digest"]], separators=(",", ":"))
    return {"id": "keep-"+hashlib.sha256(identity.encode()).hexdigest()[:32],
            "source": "keep-"+instance, "resource": envelope["ci"],
            "severity": "critical" if dto["severity"] == "critical" else "warning",
            "tenant": "synthetic-demo", "synthetic": True, "kind": "event"}

def project_batch(deliveries, *, tenant):
    """One trusted tenant per synthetic publication; reject conflicting retries."""
    if type(deliveries) is not list or not 1 <= len(deliveries) <= 20:
        raise ValueError("invalid publication batch size")
    rows = []
    seen = {}
    resource = None
    for envelope, evidence, instance in deliveries:
        row = project_firing(envelope, evidence, tenant=tenant, instance=instance)
        key = (instance, envelope["event"])
        if key in seen:
            if seen[key] != envelope:
                raise ValueError("conflicting delivery identity")
            continue
        if resource is not None and resource != row["resource"]:
            raise ValueError("one resource per publication")
        resource = row["resource"]
        seen[key] = dict(envelope)
        rows.append(row)
    return rows
