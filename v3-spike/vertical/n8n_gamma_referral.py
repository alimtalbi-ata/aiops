"""Read-only operator projection for a completed synthetic n8n referral.

No inference, no new Policy evaluation, no approval, no action and no tenant ACL.
"""
import re
from ai_invocation_ledger import InvocationLedger
from hitl_demo import DurableApprovalGate
from n8n_measured_handoff import read_admission
from lab_enterprise_component_proxies import digest,count,require

def project(clock,port,token,rid):
    snap=InvocationLedger.n8n_review_snapshot(clock,rid)
    referral=DurableApprovalGate(clock).read_n8n_referral(rid)
    review=snap["review"];record=referral["record"]
    admission=read_admission(port,token,rid)
    require(digest(admission)==review["core_admission_sha256"]
            and admission["incident_id"]==snap["incident_id"]
            and record["review_record_sha256"]==snap["record_sha256"],"foreign dossier")
    o=review["observation"]["observation"];bundle=review["review_bundle"];v=bundle["review"]
    calls=[]
    for call in v["invocations"]:
        role=call["role"];answer=v[role.lower()]
        calls.append({k:call[k] for k in ("role","model","prompt_version","status","latency_ms","total_tokens","retry_count","provider_identity_attested")}
                     | {"verdict":answer["verdict"] if answer is not None else None})
    require(read_admission(port,token,rid)==admission and InvocationLedger.n8n_review_snapshot(clock,rid)==snap
            and DurableApprovalGate(clock).read_n8n_referral(rid)==referral,"dossier changed")
    return {"classification":"V3_GAMMA_N8N_REFERRAL_READ_ONLY",
            "run_id":rid,"incident_id":snap["incident_id"],"family":review["family"],"core_status":admission["core_status"],
            "measurement_classification":o["measurement_classification"],
            "related_synthetic_cmdb_root":o["resource"],
            "probes":[{"phase":phase,"successes":count(probe),"total":len(probe["samples"]),"observed_at":probe["observed_at"]}
                      for phase,probe in (("baseline",o["baseline"]),("incident",o["incident"]),("fresh_at_review",bundle["fresh_probe"]))],
            "invocations":calls,"review_state":v["state"],"root_cause":"UNKNOWN",
            "local_observation_aliases":v["observation_aliases"],"persisted_evidence_count":0,
            "policy_state":record["policy"]["response"]["state"],"policy_decision":record["policy"]["response"]["decision"],
            "referral_state":record["referral_state"],"reason_code":record["reason_code"],"recorded_at":record["recorded_at"],
            "review_record_sha256":snap["record_sha256"],"referral_sha256":referral["referral_sha256"],
            "historical_only":True,"live_freshness_attested":False,"hitl_approval_verified":False,
            "action_authorized":False,"execution_submitted":False,"production_authorized":False,"operational_decision":"DENY"}

def dispatch(handler):
    if not handler.path.startswith("/api/v1/n8n-referral"):
        return False
    import json
    host="127.0.0.1:%d"%handler.server.server_port
    if (handler.headers.get("Host")!=host or handler.headers.get("Origin","http://"+host)!="http://"+host
        or handler.headers.get("Content-Length","0")!="0" or handler.headers.get("Transfer-Encoding") is not None):
        handler.reply(403,b'{"policy":"DENY","production_authorized":false}')
        return True
    match=re.fullmatch(r"/api/v1/n8n-referral\?run_id=(RUN-[A-F0-9]{16})",handler.path)
    if not match:
        handler.reply(400,b'{"error":"INVALID_RUN","policy":"DENY","production_authorized":false}')
        return True
    try:
        if handler.server.enterprise_clock is None:raise ValueError("private journal required")
        port,token,_=handler.server.core_config
        handler.reply(200,json.dumps(project(handler.server.enterprise_clock,port,token,match[1])).encode())
    except Exception:
        handler.reply(503,b'{"error":"N8N_REFERRAL_UNVERIFIED","policy":"DENY","production_authorized":false}')
    return True
