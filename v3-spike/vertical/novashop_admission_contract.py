"""NovaShop LAB candidate binding. Not a Policy grant or executable plan.
The candidate deliberately remains blocked until independent Policy/owner,
live dual-model review and execution contracts are installed.
"""
import math
import re
import time
from enterprise_context import digest
from novashop_lab import fresh_records, topology_impact

PROFILE="NOVASHOP_REDIS_SWARM_LAB_V1"
RESOURCE="novashop-redis"
ACTION="RESTORE_NOVASHOP_REDIS_ONE_REPLICA"

def prepare_candidate(preflight,target,*,clock=time.time):
    p=preflight
    if (p["classification"]!="NOVASHOP_LIVE_REDIS_PREFLIGHT_READONLY"
        or p["operational_decision"]!="DENY" or p["rca"]!="UNKNOWN"
        or any(p[k] is not False for k in ("action_authorized","production_authorized",
            "policy_admission_issued","worker_executed","verify_attested","learn_eligible"))
        or not re.fullmatch(r"RUN-[A-F0-9]{16}",p["run_id"])
        or not re.fullmatch(r"INC-CI-INGEST-[a-f0-9]{32}",p["incident_id"])
        or not re.fullmatch(r"[a-f0-9]{64}",p["context_sha256"])
        or len(p["evidence"])!=1
        or not re.fullmatch(r"EVD-[A-F0-9]{16}",p["evidence"][0]["evidence_id"])
        or not re.fullmatch(r"[a-f0-9]{64}",p["evidence"][0]["payload_hash"])
        or p["resource"]!=RESOURCE or p["twin_root"]!=topology_impact("NOVASHOP_REDIS_DOWN")["twin_root"]):
        raise ValueError("foreign or unauthorized preflight")
    if (set(target)!={"classification","service_id","service_name","stack","image",
                     "desired_replicas","spec_sha256","service_version","resource","twin_root","action_authorized","production_authorized"}
        or target["classification"]!="NOVASHOP_REDIS_SWARM_TARGET_READONLY"
        or not re.fullmatch(r"[a-z0-9]{25}",target["service_id"])
        or target["service_name"]!="novashop_redis" or target["stack"]!="novashop"
        or not re.fullmatch(r"redis:7\.4-alpine(?:@sha256:[a-f0-9]{64})?",target["image"])
        or type(target["service_version"]) is not int or target["service_version"]<=0
        or type(target["desired_replicas"]) is not int or target["desired_replicas"]!=0
        or not re.fullmatch(r"[a-f0-9]{64}",target["spec_sha256"])
        or target["resource"]!=RESOURCE or target["twin_root"]!=p["twin_root"]
        or target["action_authorized"] is not False or target["production_authorized"] is not False):
        raise ValueError("foreign Redis service target")
    now=clock()
    if type(now) not in (int,float) or not math.isfinite(now) or not 0<=now-p["freshness_checked_at"]<=20:
        raise ValueError("expired preflight")
    for item in (p["original"],p["fresh_redis"]):
        if item["scenario_id"]!="NOVASHOP_REDIS_DOWN" or item["value"]!=0:
            raise ValueError("Redis failure absent")
        fresh_records(item,clock=lambda:now)
    db=p["postgres"]
    if (db["scenario_id"]!="NOVASHOP_POSTGRES_DOWN" or db["resource"]!="novashop-postgres"
        or db["triggered"] is not False or db["value"]!=1 or db["production_authorized"] is not False
        or not 0<=now-db["observed_at"]<=20 or not 0<=now-db["oldest_sample_at"]<=20
        or p["fresh_redis"]["oldest_sample_at"]<=p["original"]["oldest_sample_at"]):
        raise ValueError("invalid independent dependency observations")
    deadline=min(item["oldest_sample_at"]+20 for item in (p["original"],p["fresh_redis"],db))
    body={"classification":"NOVASHOP_POLICY_CANDIDATE_ONLY","profile":PROFILE,
          "run_id":p["run_id"],"incident_id":p["incident_id"],"resource":RESOURCE,
          "twin_root":p["twin_root"],"target":target,"evidence":p["evidence"],
          "preflight_sha256":digest(p),"context_sha256":p["context_sha256"],
          "candidate_action":ACTION,"candidate_replica_target":1,"max_attempts":1,
          "expires_at_unix":deadline,
          "missing_requirements":["INDEPENDENT_LIVE_MODEL_REVIEW","POLICY_OWNER_ADMISSION","PRIVATE_WORKER_TRANSPORT"],
          "operational_decision":"DENY","action_authorized":False,"production_authorized":False,
          "policy_admission_issued":False,"worker_executed":False}
    return {**body,"candidate_sha256":digest(body)}
