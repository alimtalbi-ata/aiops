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

def observe_resolution(envelope, evidence, *, tenant, instance):
    """Read-only observation; no correlation or incident closure authority."""
    VALIDATOR.validate(envelope)
    if (envelope["tenant"], envelope["instance"]) != (tenant, instance):
        raise PermissionError("source scope mismatch")
    if not verify_evidence(envelope, evidence):
        raise ValueError("invalid evidence")
    dto = json.loads(evidence)
    if type(dto) is not dict or dto.get("status") != "resolved":
        raise ValueError("resolved alert required")
    from keep_adapter import normalize_with_evidence
    checked, canonical = normalize_with_evidence(dto, tenant=tenant, instance=instance,
        ci=envelope["ci"], domain=envelope["domain"], delivery_id=envelope["event"], at=envelope["at"])
    if checked != envelope or canonical != evidence:
        raise ValueError("noncanonical resolution")
    return {"tenant": tenant, "instance": instance, "event": envelope["event"],
            "resource": envelope["ci"], "at": envelope["at"], "digest": envelope["digest"],
            "state": "SOURCE_RESOLVED", "incident_state": "UNKNOWN",
            "production_authorized": False, "incident_closure_authorized": False}

def lifecycle_snapshot(deliveries, *, tenant, instance, ci, lifecycle_id):
    """Pure bounded replay of verified evidence; no incident mutation."""
    import re
    from datetime import datetime
    from keep_adapter import normalize_with_evidence
    if not isinstance(lifecycle_id,str) or not re.fullmatch(r"[a-f0-9]{64}",lifecycle_id):
        raise ValueError("invalid lifecycle identity")
    if type(deliveries) is not list or not 1<=len(deliveries)<=100:
        raise ValueError("invalid lifecycle history")
    seen={}
    timeline=[]
    for envelope,evidence in deliveries:
        VALIDATOR.validate(envelope)
        if (envelope["tenant"],envelope["instance"],envelope["ci"])!=(tenant,instance,ci):
            raise PermissionError("lifecycle scope mismatch")
        if not verify_evidence(envelope,evidence):
            raise ValueError("invalid evidence")
        dto=json.loads(evidence)
        if type(dto) is not dict or dto.get("lifecycle_id")!=lifecycle_id or dto.get("status") not in ("firing","resolved"):
            raise ValueError("invalid lifecycle evidence")
        checked,canonical=normalize_with_evidence(dto,tenant=tenant,instance=instance,ci=ci,
            domain=envelope["domain"],delivery_id=envelope["event"],at=envelope["at"])
        if checked!=envelope or canonical!=evidence:
            raise ValueError("noncanonical lifecycle evidence")
        event=envelope["event"]
        if event in seen:
            if seen[event]!=envelope:
                raise ValueError("identity conflict")
            continue
        seen[event]=envelope
        timeline.append((datetime.fromisoformat(envelope["at"].replace("Z","+00:00")),dto["status"]))
    latest=max(at for at,_ in timeline)
    states={status for at,status in timeline if at==latest}
    state="AMBIGUOUS" if len(states)>1 else ("SOURCE_FIRING" if "firing" in states else "SOURCE_RESOLVED")
    return {"lifecycle_id":lifecycle_id,"state":state,"observations":len(timeline),
            "latest_at":latest.isoformat(),"incident_state":"UNKNOWN",
            "incident_closure_authorized":False,"production_authorized":False}
