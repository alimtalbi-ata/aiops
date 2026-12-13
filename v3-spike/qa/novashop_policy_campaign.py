"""Exercise the Policy journal component against a real, still-active CI fault.
No native Policy HTTP mount, no Worker, no execution permission outside this QA.
"""
import os
from pathlib import Path
import sqlite3
import time
from novashop_policy_component import NovaShopAdmissionJournal
from novashop_lab import collect, fresh_records

def qualify_component(root,preflight,candidate,renewal,ledger,receipt,canonical,owner,prometheus_port,*,effect_callbacks=None,temporal_port=None):
    if os.environ.get("GITHUB_ACTIONS")!="true" or os.environ.get("RUNNER_ENVIRONMENT")!="github-hosted":
        raise ValueError("isolated GitHub-hosted CI only")
    path=Path(root)/"novashop-policy-component.sqlite3"
    fd=os.open(path,os.O_CREAT|os.O_EXCL|os.O_WRONLY|os.O_NOFOLLOW,0o600)
    os.close(fd)
    rid=candidate["run_id"]; review_id=receipt["review_id"]
    def load(review_id_requested):
        if review_id_requested!=review_id: raise ValueError("foreign review")
        return {"preflight":preflight,"candidate":candidate,"renewal":renewal,
                "ledger":ledger.read_novashop_redis(review_id,canonical,rid),
                "review_completed_at":receipt["review_completed_at"]}
    def target():
        first=owner()
        db=collect("NOVASHOP_POSTGRES_DOWN",prometheus_port)
        redis=collect("NOVASHOP_REDIS_DOWN",prometheus_port)
        now=time.time()
        fresh_records(redis,clock=lambda:now)
        if (redis["value"]!=0 or db["value"]!=1 or db["triggered"] is not False
            or min(redis["oldest_sample_at"],db["oldest_sample_at"])<receipt["review_completed_at"]
            or not 0<=now-db["observed_at"]<=20 or not 0<=now-db["oldest_sample_at"]<=20
            or owner()!=first):
            raise ValueError("physical dependency boundary changed")
        return first
    def connect(): return sqlite3.connect(path)
    journal=NovaShopAdmissionJournal(connect,load,canonical,target,enabled=lambda:True)
    admission=journal.issue(review_id)
    first=journal.read(admission["admission_id"])
    if first["consumed_at"] is not None: raise ValueError("unexpected consumption")
    def consume_and_effect():
        consumed=journal.consume(admission["admission_id"],admission["admission_sha256"],rid)
        from novashop_owner_fence import read_effect_fence
        fence=read_effect_fence(admission["admission_id"],admission["admission_sha256"],
                                candidate,receipt,renewal,journal.read,target)
        effect=None
        if effect_callbacks is not None:
            from novashop_owner_effect import apply_owner_effect
            effect=apply_owner_effect(connect,admission,candidate,receipt,renewal,journal.read,target,*effect_callbacks)
        return {"consumed":consumed,"fence":fence,"effect":effect}
    temporal=None
    if temporal_port is not None:
        from novashop_temporal_campaign import execute_temporal
        temporal=execute_temporal(temporal_port,rid,admission,consume_and_effect)
        outcome=temporal["result"]
    else:
        outcome=consume_and_effect()
    consumed=outcome["consumed"]; fence=outcome["fence"]; effect=outcome["effect"]
    try: journal.consume(admission["admission_id"],admission["admission_sha256"],rid)
    except ValueError: pass
    else: raise ValueError("duplicate consumption accepted")
    final=journal.read(admission["admission_id"])
    if (final["record"]!=first["record"] or final["consumed_at"]!=consumed["consumed_at"]
        or consumed["execution_status"]!="NOT_EXECUTED"):
        raise ValueError("unverified component consumption")
    return {"classification":"NOVASHOP_LIVE_POLICY_COMPONENT_QUALIFICATION",
            "owner_effect":effect,"hosted_temporal_history":temporal,
            "owner_effect_fence":fence,
            "admission":admission,"readback":final,"qa_consumption":consumed,
            "duplicate_consumption_rejected":True,"native_policy_service_admission":False,
            "temporal_worker_executed":False,"production_authorized":False,"operational_decision":"DENY"}
