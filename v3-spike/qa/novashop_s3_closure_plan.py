"""E34 LAB plan only. No endpoint, credentials, database writer or action."""
from copy import deepcopy
from datetime import datetime, timezone

from novashop_s3_admission import matches, require
from worker.v3_novashop_transport import validate_args, validate_state, validate_target
from novashop_s3_verify import history_valid
from policy.lab_autonomy import digest
from shared.domain import transition

CHECKS = {"s3_available", "three_media_intact", "witness_intact", "order_replayed", "catalog_available"}
ROLES = ("BASELINE", "FAULT", "REFRESH")


def build_plan(canonical, original, policy, effect, history, verify, *, expected_oci_image=None):
    """Plan a terminal outcome from independent trusted LAB readers.

    This does not establish that inputs came from a live installation. A future
    server-owned coordinator must acquire them (not from a request/ZIP), bind
    installation identity and lock the canonical Core version before writing.
    """
    require(all(type(x) is dict for x in (canonical, original, policy, effect, history, verify)))
    rid, iid, version = canonical["run_id"], canonical["incident_id"], canonical["version"]
    require(matches(rid, r"RUN-[A-F0-9]{16}") and matches(iid, r"INC-CI-INGEST-[a-f0-9]{32}")
            and canonical["mode"] == "DEMO" and canonical["scenario_id"] == "CI-INGEST"
            and canonical["status"] == "CREATED" and canonical["synthetic"] is True
            and canonical["production_authorized"] is False
            and type(version) is int and 1 <= version < 2**31 - 2)
    require(set(original) == {"run", "evidence", "observations"}
            and original["run"] == {k:canonical[k] for k in ("run_id", "incident_id", "mode", "scenario_id", "status")})
    refs, obs = original["evidence"], original["observations"]
    require(type(refs) is list and len(refs)==3 and type(obs) is dict and set(obs)==set(ROLES))
    for role, ref in zip(ROLES, refs):
        require(type(ref) is dict and set(ref) == {"evidence_id","payload_hash","run_id","incident_id","observation_role"}
                and matches(ref["evidence_id"],r"EVD-[A-F0-9]{16}") and ref["run_id"] == rid and ref["incident_id"] == iid
                and ref["observation_role"] == role and
                ref["payload_hash"] == digest({"run_id":rid, "incident_id":iid, "observation_role":role, "observation":obs[role]}))
    require(len({x["evidence_id"] for x in refs}) == 3)
    aid, binding = effect["admission_id"], effect["binding"]
    args={k:effect[k] for k in ("admission_id","admission_sha256","review_id","plan_sha256")}
    validate_args(args)
    require(validate_state(policy, canonical, args, consumed=True, expected_oci_image=expected_oci_image)==binding)
    expected_use={"classification":"LAB_POLICY_ADMISSION_CONSUMED","admission_id":aid,
                  "admission_sha256":args["admission_sha256"],"binding":binding,"consumed_at":policy["consumed_at"],
                  "execution_status":"NOT_EXECUTED","production_authorized":False,"operational_decision":"DENY","executed_on_host":False}
    require(effect["consumed_at"]==policy["consumed_at"] and effect["policy_readback_sha256"]==digest(expected_use)
            and binding["target"]==obs["FAULT"]["target"]==obs["REFRESH"]["target"]
            and binding["context_sha256"]==digest(refs)
            and binding["observation_sha256"]==obs["FAULT"]["observation_sha256"])
    require(effect["classification"]=="NOVASHOP_S3_PRIVATE_EFFECT_RECEIPT" and effect["status"]=="SERVICE_UPDATE_ACCEPTED"
            and effect["operational_decision"]=="DENY"
            and all(effect[k] is False for k in ("worker_action_verified","physical_recovery_verified","production_authorized","learn_eligible")))
    before, after = binding["target"], effect["after_target"]
    validate_target(after, 1, expected_oci_image=expected_oci_image)
    require(all(before[k]==after[k] for k in ("service_id","image","volume"))
            and after["service_version"]>before["service_version"] and after["spec_sha256"]!=before["spec_sha256"])
    history_valid(history, rid, effect)
    require(verify["classification"] == "NOVASHOP_S3_PRIVATE_VERIFY" and verify["run_id"] == rid
            and verify["incident_id"] == iid and verify["admission_id"] == aid
            and verify["original_evidence"] == refs
            and verify["action_receipt_sha256"] == digest(effect)
            and verify["history_sha256"] == history["history_sha256"]
            and all(verify[k] is False for k in ("operator_cleanup_performed","production_authorized","learn_eligible","causality_established")))
    end=datetime.fromisoformat(effect["completed_at"]); seen=verify["measurements"]["observed_at_ns"]
    used=datetime.fromisoformat(effect["consumed_at"])
    require(end.utcoffset()==timezone.utc.utcoffset(None) and 0 <= (end-used).total_seconds() <= 60 and type(seen) is int
            and 0 <= seen-round(end.timestamp()*1e9) <= 180_000_000_000
            and verify["measurements"]["target"] == effect["after_target"])
    checks=verify["checks"]
    require(type(checks) is dict and set(checks)==CHECKS and all(type(x) is bool for x in checks.values()))
    status="RECOVERED" if all(checks.values()) else "NOT_RECOVERED"
    require(verify["status"] == status)
    terminal="RESOLVED" if status=="RECOVERED" else "BLOCKED"
    transition("CREATED","RUNNING"); transition("RUNNING",terminal)
    stamps={"original_evidence_sha256":digest(refs),"policy_sha256":digest(policy),
            "effect_sha256":digest(effect),"temporal_history_sha256":history["history_sha256"],"verify_sha256":digest(verify)}
    identity=digest({"run":rid,"incident":iid,"version":version,"stamps":stamps})
    return {"classification":"NOVASHOP_E34_CORE_PLAN_ONLY","run_id":rid,"incident_id":iid,"expected_version":version,
            "component_verdict":status,"proposed_transitions":["RUNNING",terminal],
            "idempotency_key":"E34-RECONCILE-"+identity,**stamps,
            "requires_live_installation_binding":True,"requires_atomic_version_check":True,
            "core_write_performed":False,"action_authorized":False,"learn_eligible":False,"production_authorized":False}


def prepare_plan(*, read_core, read_original, read_policy, read_effect, read_history, read_verify, expected_oci_image=None):
    readers=(read_core,read_original,read_policy,read_effect,read_history,read_verify)
    require(all(callable(f) for f in readers))
    first=tuple(deepcopy(f()) for f in readers)
    result=build_plan(*first, expected_oci_image=expected_oci_image)
    second=tuple(deepcopy(f()) for f in reversed(readers))[::-1]
    require(tuple(digest(x) for x in first)==tuple(digest(x) for x in second))
    return result
