"""Private Policy preflight for three fixed disposable proxy families.

An observation review is not an admission. No public route, arbitrary action
or target selection. Require independently committed publication and the same
live owner. Historical readback alone cannot pass.
"""
from copy import deepcopy
import time
from ai_invocation_ledger import InvocationLedger
from enterprise_proxy_preaction import EnterprisePreactionOwner
from enterprise_proxy_guarded_publication import GuardedEnterpriseProxyPublisher
from enterprise_proxy_archive import ROOTS
from lab_enterprise_component_proxies import digest,require,count
from policy.lab_autonomy import matches

PROFILE="ENTERPRISE_DISPOSABLE_PROXY_LAB_V1"
SCOPES={
    "NETWORK_PACKET_LOSS":("RESTORE_LAB_UDP_ECHO_PROXY",ROOTS["NETWORK_PACKET_LOSS"]),
    "VCENTER_API_DOWN":("RESTORE_LAB_HTTP_MANAGEMENT_PROXY",ROOTS["VCENTER_API_DOWN"]),
    "NAS_PROTOCOL_UNAVAILABLE":("RESTORE_LAB_FILE_READ_PROXY",ROOTS["NAS_PROTOCOL_UNAVAILABLE"]),
}

def prepare(ledger,owner,receipt,review_id,run_id,read_context,*,publication_guard,enabled=False):
    """Private prerequisite only; no journal write or action capability."""
    require(enabled is True and type(ledger) is InvocationLedger
            and type(owner) is EnterprisePreactionOwner
            and type(publication_guard) is GuardedEnterpriseProxyPublisher
            and callable(read_context),"deployment opt-in and guard required")
    require(matches(review_id,r"EPAI-[a-f0-9]{32}") and matches(run_id,r"RUN-[A-F0-9]{16}"),"invalid review scope")
    receipt=deepcopy(receipt)
    owner.read_for_review(receipt)
    record=InvocationLedger.enterprise_preaction_snapshot(ledger.clock,read_context,run_id,review_id)
    b=record["binding"];a=record["assessment"];o=receipt["observation"]
    action,resource=SCOPES[o["incident_type"]]
    require(record["receipt_persisted"] is True and record["historical_only"] is True
            and record["inference_performed"] is False
            and record["live_freshness_attested"] is False and record["action_authorized"] is False
            and record["production_authorized"] is False and record["operational_decision"]=="DENY"
            and b["run_id"]==run_id and b["state"]==a["state"]=="OBSERVATION_SUPPORTED"
            and b["review_sha256"]==a["review_sha256"]
            and b["observation_sha256"]==a["observation_sha256"]==receipt["observation_sha256"]
            and b["target_id"]==a["target_id"]==o["target_id"]
            and b["owner_id"]==a["owner_id"]==o["owner_id"]
            and a["incident_type"]==o["incident_type"] and a["resource"]==o["resource"]==resource,
            "unbound or unsupported advisory")
    aliases=["O001","O002","O003"]
    calls=a["invocations"]
    require(len(calls)==2 and [c["role"] for c in calls]==["ANALYST","CRITIC"]
            and all(c["status"]=="VALIDATED" and c["prompt_version"]=="E33_V2"
                    and c["request_count"]==1 and c["retry_count"]==0 for c in calls)
            and calls[0]["model"]!=calls[1]["model"]
            and a["analyst"]=={"candidate_id":"C001","observation_aliases":aliases,"verdict":"SELECT_CANDIDATE"}
            and a["critic"]=={"candidate_id":"C001","observation_aliases":aliases,"verdict":"AGREE_CANDIDATE"},
            "two validated agreeing models required")
    require(publication_guard.verify_committed(record,read_context)=={
        "state":"COMMITTED","run_id":run_id,"receipt_sha256":digest(b)},"guard receipt required")
    core,_=read_context(run_id)
    run=core["run"]
    require(core["production_authorized"] is False and run["run_id"]==run_id
            and run["incident_id"]==b["incident_id"] and run["mode"]=="DEMO"
            and run.get("scenario_id")=="CI-INGEST" and run.get("status")=="CREATED",
            "Core run not eligible")
    live=owner.read_for_review(receipt)
    require(live["target_id"]==o["target_id"] and live["owner_id"]==o["owner_id"]
            and live["incident_type"]==o["incident_type"]
            and live["observation_sha256"]==receipt["observation_sha256"],"live target changed")
    count(live["fresh_probe"],"UNAVAILABLE")
    deadline=owner.admission_deadline(receipt)
    require(time.monotonic_ns()<deadline,"expired preflight")
    return {"classification":"ENTERPRISE_PROXY_PRIVATE_ADMISSION_INPUT_ONLY","profile":PROFILE,
            "review_id":review_id,"run_id":run_id,"incident_id":b["incident_id"],
            "target_id":o["target_id"],"owner_id":o["owner_id"],"incident_type":o["incident_type"],
            "lab_action":{"action":action,"resource":resource,"target_id":o["target_id"]},
            "binding_sha256":b["binding_sha256"],"receipt_sha256":record["receipt_sha256"],
            "observation_sha256":receipt["observation_sha256"],"deadline_monotonic_ns":deadline,
            "max_attempts":0,"action_authorized":False,"production_authorized":False,"operational_decision":"DENY"}


def prepare_n8n(ledger,owner,receipt,run_id,core_port,token,evidence_port,*,publication_guard,enabled=False):
    """Private read-only n8n preflight; never issue or consume an admission."""
    from n8n_guarded_evidence import N8nEvidenceReadback
    # Reopen the existing authority and witness in the calling thread.
    # No new stores, publication or authorization are created here.
    if type(publication_guard) is N8nEvidenceReadback:
        require(enabled is True and publication_guard.evidence_port == evidence_port,
                "private Evidence configuration mismatch")
        with publication_guard.open() as local_guard:
            return prepare_n8n(ledger,owner,receipt,run_id,core_port,token,evidence_port,
                               publication_guard=local_guard,enabled=enabled)
    from n8n_measured_handoff import read_admission
    from enterprise_proxy_preaction_binding import validate
    require(enabled is True and type(ledger) is InvocationLedger
            and type(owner) is EnterprisePreactionOwner
            and type(publication_guard) is GuardedEnterpriseProxyPublisher
            and core_port!=evidence_port,"private deployment scope required")
    admission=read_admission(core_port,token,run_id)
    receipt=deepcopy(receipt)
    owner.read_for_review(receipt)
    snap=InvocationLedger.n8n_review_snapshot(ledger.clock,run_id)
    joined=InvocationLedger.n8n_evidence_snapshot(
        ledger.clock,run_id,publication_guard,core_port,token,evidence_port)
    review=snap["review"]
    binding=joined["record"]["binding"]
    o,_,a=validate(receipt,review["review_bundle"])
    require(review["observation"]==receipt and review["state"]==a["state"]=="OBSERVATION_SUPPORTED"
            and review["core_admission_sha256"]==digest(admission)
            and admission["incident_id"]==snap["incident_id"]==binding["incident_id"]
            and binding["run_id"]==run_id and binding["family"]==admission["family"]==o["incident_type"]
            and binding["target_id"]==o["target_id"]
            and binding["observation_sha256"]==receipt["observation_sha256"]
            and binding["persisted_evidence_count"]==4
            and binding["action_authorized"] is False
            and joined["record"]["review_record_sha256"]==snap["record_sha256"],
            "unsupported or foreign n8n review")
    calls=a["invocations"]
    aliases=["O001","O002","O003"]
    require(len(calls)==2 and [c["role"] for c in calls]==["ANALYST","CRITIC"]
            and all(c["status"]=="VALIDATED" and c["prompt_version"]=="E33_V2"
                    and c["request_count"]==1 and c["retry_count"]==0 for c in calls)
            and calls[0]["model"]!=calls[1]["model"]
            and a["analyst"]=={"candidate_id":"C001","observation_aliases":aliases,"verdict":"SELECT_CANDIDATE"}
            and a["critic"]=={"candidate_id":"C001","observation_aliases":aliases,"verdict":"AGREE_CANDIDATE"},
            "two validated agreeing models required")
    action,resource=SCOPES[o["incident_type"]]
    require(o["resource"]==resource,"foreign resource")
    live=owner.read_for_review(receipt)
    require(live["target_id"]==o["target_id"] and live["owner_id"]==o["owner_id"]
            and live["observation_sha256"]==receipt["observation_sha256"]
            and live["incident_type"]==o["incident_type"],"live scope changed")
    count(live["fresh_probe"],"UNAVAILABLE")
    require(read_admission(core_port,token,run_id)==admission,"canonical Run changed")
    deadline=owner.admission_deadline(receipt)
    require(time.monotonic_ns()<deadline,"expired preflight")
    return {"classification":"N8N_ENTERPRISE_PROXY_PRIVATE_PREFLIGHT_ONLY",
            "profile":PROFILE,"run_id":run_id,"incident_id":admission["incident_id"],
            "target_id":o["target_id"],"owner_id":o["owner_id"],"incident_type":o["incident_type"],
            "lab_action":{"action":action,"resource":resource,"target_id":o["target_id"]},
            "review_record_sha256":snap["record_sha256"],"evidence_record_sha256":joined["record_sha256"],
            "binding_sha256":binding["binding_sha256"],"observation_sha256":receipt["observation_sha256"],
            "deadline_monotonic_ns":deadline,"max_attempts":0,"action_authorized":False,
            "production_authorized":False,"operational_decision":"DENY"}
