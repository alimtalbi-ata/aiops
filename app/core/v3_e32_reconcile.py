"""Pure E32 lifecycle planning after the independent owner readback.

No route, credentials, I/O or database mutation. This function is not an
authorization boundary: its inputs must be fetched by a trusted server-side
coordinator, not supplied by an HTTP client. Historical ZIPs cannot be used
as authority. The caller must commit with an atomic version check and
server-owned receipt persistence before exposing a terminal Core state.
"""
import hashlib
import json
import re
from shared.domain import transition

SOURCE_KIND="E32_CACHE_RECIPE_RECEIPTS_JOINED_ONLY"
OWNER_KIND="E32_OWNER_SQLITE_REOPEN_READ_ONLY"
CANONICAL_KIND="E32_CACHE_ORIGINAL_SIGNALS_READBACK_ONLY"
RESOURCE="NODE-CI-ENT-CACHE-PAY"

def require(ok, message):
    if not ok:
        raise ValueError(message)

def matches(value,pattern):
    return type(value) is str and re.fullmatch(pattern,value) is not None

def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()

def plan(run, joined, canonical, owner):
    """Plan a terminal DEMO transition, never perform it or grant action rights.

    CREATED remains mandatory throughout the guarded Worker execution. Only
    after a complete, independently re-opened outcome may Core reconcile.
    """
    require(all(type(x) is dict for x in (run,joined,canonical,owner)), "invalid reconciliation input")
    require(run.get("mode")=="DEMO" and run.get("scenario_id")=="CI-INGEST"
            and run.get("status")=="CREATED" and type(run.get("version")) is int
            and 1<=run["version"]<2**31-3, "not a fresh canonical DEMO reconciliation")
    require(matches(run.get("run_id"),r"RUN-[A-F0-9]{16}")
            and matches(run.get("incident_id"),r"INC-CI-INGEST-[a-f0-9]{32}"), "invalid run identity")
    require(joined.get("classification")==SOURCE_KIND and canonical.get("classification")==CANONICAL_KIND
            and owner.get("classification")==OWNER_KIND, "independent durable outcome required")
    require(all(x.get("production_authorized") is False and x.get("learn_eligible") is False
                and x.get("signed_installation_qualified") is False for x in (joined,canonical,owner))
            and joined.get("canonical_evidence_qualified") is False
            and canonical.get("operational_decision")=="DENY"
            and canonical.get("post_action_evidence_created") is False, "foreign scope")
    for k in ("run_id","incident_id"):
        require(run[k]==joined.get(k)==canonical.get(k)==owner.get(k), "foreign run or incident")
    for k,pattern in (("source_sha",r"[a-f0-9]{40}"),("review_id",r"PAI-[a-f0-9]{32}"),
                      ("target_id",r"[a-f0-9]{32}"),("action_sha256",r"[a-f0-9]{64}"),
                      ("verify_record_sha256",r"[a-f0-9]{64}")):
        require(matches(joined.get(k),pattern) and joined[k]==canonical.get(k)==owner.get(k), "receipt identity mismatch: "+k)
    require(matches(joined.get("admission_id"),r"LAB-[a-f0-9]{32}")
            and joined["admission_id"]==owner.get("admission_id"),"foreign admission")
    for k in ("plan_sha256","policy_readback_sha256","temporal_history_sha256"):
        require(matches(joined.get(k),r"[a-f0-9]{64}"),"invalid receipt hash: "+k)
    require(joined["plan_sha256"]==canonical.get("plan_sha256")
            and joined.get("resource")==canonical.get("resource")==RESOURCE
            and canonical.get("incident_type")=="CACHE_CONNECTION_FAILURE", "foreign resource or plan")
    bound=digest(joined)
    require(bound==canonical.get("joined_receipt_sha256")==owner.get("joined_receipt_sha256"),"joined receipt mismatch")
    refs=canonical.get("original_signals")
    require(type(refs) is dict and set(refs)=={"O001","O002","O003"}, "original signals missing")
    for v in refs.values():
        require(type(v) is dict and set(v)=={"evidence_id","payload_hash"}
                and matches(v["evidence_id"],r"EVD-[A-F0-9]{16}")
                and matches(v["payload_hash"],r"[a-f0-9]{64}"),"invalid evidence")
    require(len({v["evidence_id"] for v in refs.values()})==3,"duplicate evidence")
    require(all(type(owner.get(k)) is int and owner[k]==0 for k in ("new_probes","new_inferences","new_actions"))
            and owner.get("policy_store_reopened") is False
            and owner.get("service_restart_qualified") is False, "unexpected owner readback")
    probes=joined.get("probe_successes")
    require(type(probes) is dict and set(probes)=={"baseline","incident","after"}
            and all(type(n) is int for n in probes.values()) and probes==owner.get("probe_successes"), "measurement mismatch")
    verdict=joined.get("component_verdict")
    require(verdict==canonical.get("component_verdict")==owner.get("component_verdict")
            and verdict in ("RECOVERED","NOT_RECOVERED"),"unverified outcome")
    require(probes["baseline"]==5 and probes["incident"]==0 and 0<=probes["after"]<=5
            and (probes["after"]==5)==(verdict=="RECOVERED"),"inconsistent physical outcome")
    target="RESOLVED" if verdict=="RECOVERED" else "BLOCKED"
    transition("CREATED","RUNNING")
    transition("RUNNING",target)
    return {"classification":"E32_CORE_RECONCILIATION_PLAN_ONLY",
            "run_id":run["run_id"],"incident_id":run["incident_id"],"expected_version":run["version"],
            "receipt_binding_sha256":bound,"verify_record_sha256":joined["verify_record_sha256"],
            "original_evidence_ids":sorted(v["evidence_id"] for v in refs.values()),
            "component_verdict":verdict,"transitions":["RUNNING",target],
            "idempotency_key":"E32-RECONCILE-"+run["run_id"]+"-"+bound,
            "requires_server_owned_persistence":True,"requires_atomic_version_check":True,
            "core_write_performed":False,"production_authorized":False,"action_authorized":False,
            "learn_eligible":False}
