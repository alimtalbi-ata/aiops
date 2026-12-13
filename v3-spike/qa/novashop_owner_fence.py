"""Read-only owner fence at the boundary of a future versioned Swarm effect.
No command execution or authority from caller-supplied consumption JSON.
"""
from datetime import datetime, timezone
import math
import re
import time
from enterprise_context import digest
from novashop_admission_contract import PROFILE, RESOURCE, ACTION

def read_effect_fence(admission_id,admission_sha256,candidate,ledger,renewal,read_policy,read_target,*,clock=time.time):
    if (not re.fullmatch(r"LAB-[a-f0-9]{32}",admission_id)
        or not re.fullmatch(r"[a-f0-9]{64}",admission_sha256)
        or not callable(read_policy) or not callable(read_target)):
        raise ValueError("invalid owner effect identity")
    target=candidate["target"]
    rid=candidate["run_id"]
    stored=read_policy(admission_id)
    row=stored["record"]
    expected={"review_id":ledger["review_id"],"run_id":rid,"incident_id":candidate["incident_id"],
              "workflow_id":rid,"plan_sha256":candidate["candidate_sha256"],
              "context_sha256":candidate["context_sha256"],"review_receipt_sha256":ledger["receipt_sha256"],
              "renewal_sha256":renewal["revalidation_sha256"],
              "observations_expire_at_unix":renewal["observations_expire_at_unix"],
              "lab_action":{"action":ACTION,"resource":RESOURCE,
                            "target_id":digest([target["service_id"],target["service_version"]])[:32]},
              "rule":PROFILE,"profile":PROFILE,"incident_type":"NOVASHOP_REDIS_DOWN","max_attempts":1}
    if (stored["admission_sha256"]!=admission_sha256 or digest(row)!=admission_sha256
        or row["classification"]!="LAB_POLICY_ADMISSION" or row["admission_id"]!=admission_id
        or row["binding"]!=expected or row["ttl_seconds"]!=60
        or row["production_authorized"] is not False or row["operational_decision"]!="DENY"
        or row["executed_on_host"] is not False or stored["consumed_at"] is None
        or target["service_name"]!="novashop_redis" or target["stack"]!="novashop"
        or target["desired_replicas"]!=0 or target["resource"]!=RESOURCE
        or target["action_authorized"] is not False or target["production_authorized"] is not False):
        raise ValueError("foreign or unconsumed owner effect")
    issued=datetime.fromisoformat(row["issued_at"])
    consumed=datetime.fromisoformat(stored["consumed_at"])
    if issued.utcoffset()!=timezone.utc.utcoffset(None) or consumed.utcoffset()!=timezone.utc.utcoffset(None):
        raise ValueError("invalid admission clock")
    if read_target()!=target or read_policy(admission_id)!=stored:
        raise ValueError("owner target or Policy receipt changed")
    now=clock()
    if (type(now) not in (int,float) or not math.isfinite(now)
        or not renewal["checked_at"]<=issued.timestamp()<=consumed.timestamp()<=now
        or now>=min(issued.timestamp()+60,renewal["observations_expire_at_unix"])):
        raise ValueError("owner effect fence expired")
    body={"classification":"NOVASHOP_OWNER_EFFECT_FENCE_READONLY","admission_id":admission_id,
          "admission_sha256":admission_sha256,"run_id":rid,"incident_id":candidate["incident_id"],
          "target":target,"renewal_sha256":renewal["revalidation_sha256"],
          "checked_at":now,"expires_at_unix":min(issued.timestamp()+60,renewal["observations_expire_at_unix"]),
          "action_authorized":False,"production_authorized":False,"executed_on_host":False,
          "operational_decision":"DENY"}
    return {**body,"fence_sha256":digest(body)}
