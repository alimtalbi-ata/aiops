"""Read the independent E33 consumption record, never issue/consume a grant."""
from pathlib import Path
import re

from e33_verify_journal_readback import bind_from_journal, open_private_journal
from e33_verify_measurement import digest, timestamp
from lab_enterprise_component_proxies import require
from n8n_e33_temporal import validate_args
from policy.lab_admission_journal import N8nEnterpriseAdmissionJournal, TTL_SECONDS


def read_consumption(journal, *, action, run_id, target_id):
    """Reuse the Policy journal's own validation on an existing read-only DB."""
    args = action["args"]
    validate_args(args)
    admission_id = args["admission_id"]
    with open_private_journal(journal) as db:
        state = N8nEnterpriseAdmissionJournal._read(db, admission_id)
    record = state["record"]
    binding = record["binding"]
    require(state["consumed_at"] is not None, "Policy admission not consumed")
    issued = timestamp(record["issued_at"])
    consumed = timestamp(state["consumed_at"])
    invoked = timestamp(action.get("effect_invoked_at"))
    completed = timestamp(action["completed_at"])
    require(0 <= (consumed - issued).total_seconds() <= TTL_SECONDS and consumed < invoked <= completed,
            "Policy consumption timestamp mismatch")
    profile = N8nEnterpriseAdmissionJournal.PROFILE
    family = binding.get("incident_type")
    scopes = N8nEnterpriseAdmissionJournal.SCOPES
    require(type(family) is str and family in scopes and type(binding.get("incident_id")) is str
            and re.fullmatch(r"INC-N8N-LAB-" + family + r"-[A-Z0-9]{1,32}", binding["incident_id"])
            and binding["lab_action"] == dict(zip(("action", "resource", "target_id"), (*scopes[family], target_id))),
            "foreign incident or disposable target scope")
    require(state["admission_sha256"] == args["admission_sha256"]
            and binding == action["binding"] and binding["run_id"] == binding["workflow_id"] == run_id
            and binding["review_id"] == args["review_id"] and binding["plan_sha256"] == args["plan_sha256"]
            and binding["profile"] == binding["rule"] == profile,
            "foreign Policy grant, plan, Run or target")
    # Match the existing consume() wire contract without ever calling consume().
    witness = {"classification":"LAB_POLICY_ADMISSION_CONSUMED","admission_id":admission_id,
               "admission_sha256":state["admission_sha256"],"binding":binding,
               "consumed_at":state["consumed_at"],"execution_status":"NOT_EXECUTED",
               "production_authorized":False,"operational_decision":"DENY","executed_on_host":False}
    sha = digest(witness)
    require(action.get("policy_readback_sha256") == sha, "action and durable Policy consumption differ")
    return sha


def bind_from_journals(result, *, journal, policy_journal, run_id, target_id, admission_id, temporal_run_id):
    require(Path(journal) != Path(policy_journal), "independent journal paths required")
    proof = bind_from_journal(result, journal=journal, run_id=run_id, target_id=target_id,
                              admission_id=admission_id, temporal_run_id=temporal_run_id)
    sha = read_consumption(policy_journal, action=result["effect"], run_id=run_id, target_id=target_id)
    return {**proof,"policy_consumption_sha256":sha,
            "incident_id":result["effect"]["binding"]["incident_id"],
            "effect_invoked_at":result["effect"]["effect_invoked_at"]}


async def read_verify_input(client, *, namespace, run_id, target_id, temporal_run_id, args,
                            journal, policy_journal):
    from e33_verify_temporal_history import read_exact_history
    result = await read_exact_history(client, namespace=namespace, run_id=run_id,
                                      temporal_run_id=temporal_run_id, args=args)
    return bind_from_journals(result, journal=journal, policy_journal=policy_journal,
                              run_id=run_id, target_id=target_id, admission_id=args["admission_id"],
                              temporal_run_id=temporal_run_id)
