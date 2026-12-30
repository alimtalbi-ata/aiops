"""E23 synthetic invocation ledger in dedicated EnterpriseClock SQLite.
Only server-owned review results; no arbitrary caller receipts or public API.
Completed review persistence, not durable in-flight execution or provider attestation.
"""
from contextlib import closing
from datetime import datetime,timezone
import json
import math
import sqlite3
import re
import uuid
from enterprise_clock import EnterpriseClock
from enterprise_context import digest
from historical_analyst_critic import assess
from dual_model_advisory import review,MODELED_PROMPT_VERSION
from learned_decision_projection import project_learned_references,validate_learned_projection, validate_sre_projection, project_sre_references

MAX_RECORDS=10000
FIELDS={"role","model","prompt_version","request_bytes","request_count","retry_count","cost","ttft_ms",
        "provider_identity_attested","usage_source","prompt_tokens","completion_tokens","total_tokens","latency_ms","status"}
REJECTIONS={"TRANSPORT_OR_ENVELOPE_INVALID","SCHEMA_FIELDS_INVALID","CANDIDATE_OR_CITATION_TYPE_INVALID",
            "CITATION_SET_MISMATCH","ANALYST_VERDICT_INVALID","CRITIC_SELECTION_OR_VERDICT_INVALID","ABSTAIN_WITH_SELECTION"}
TOKENS=("prompt_tokens","completion_tokens","total_tokens")
def validate_receipt(r):
    if not isinstance(r,dict) or not FIELDS<=set(r) or set(r)-FIELDS-{"rejection_code"}:
        raise ValueError("invalid receipt fields")
    if (r["role"] not in ("ANALYST","CRITIC") or r["status"] not in ("VALIDATED","REJECTED","UNAVAILABLE_OR_INVALID")
        or not isinstance(r["model"],str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:/-]{0,127}",r["model"])
        or not isinstance(r["prompt_version"],str) or not re.fullmatch(r"E[0-9]+_V[0-9]+",r["prompt_version"])
        or type(r["request_bytes"]) is not int or not 1<=r["request_bytes"]<=65536
        or type(r["request_count"]) is not int or r["request_count"] not in (1,2)
        or type(r["retry_count"]) is not int or r["retry_count"]!=r["request_count"]-1
        or (r["retry_count"] and r["prompt_version"]!="E33_V4")
        or r["cost"] is not None or r["ttft_ms"] is not None or r["provider_identity_attested"] is not False
        or type(r["latency_ms"]) not in (int,float) or not math.isfinite(r["latency_ms"]) or not 0<=r["latency_ms"]<=86400000
        or ("rejection_code" in r and (r["rejection_code"] not in REJECTIONS or r["status"]=="VALIDATED"))):
        raise ValueError("invalid receipt semantics")
    if r["usage_source"]=="provider_reported":
        if not all(type(r[k]) is int and 0<=r[k]<=10**9 for k in TOKENS) or r["total_tokens"]!=r["prompt_tokens"]+r["completion_tokens"]:
            raise ValueError("invalid provider usage")
    elif r["usage_source"]!="unavailable" or any(r[k] is not None for k in TOKENS):
        raise ValueError("unavailable usage must remain null")
    return dict(r)

def validate_rag_receipt(r):
    if not isinstance(r,dict) or "dgx_attempt" not in r:
        return validate_receipt(r)
    from dgx_fallback_router import lab_pair
    PROMPT_VERSION="E25_V5"  # Persisted routing contract
    a,c=lab_pair()
    final=dict(r)
    primary=final.pop("dgx_attempt")
    def check(item,model):
        if (not isinstance(item,dict) or item.get("model")!=model or item.get("role")!=final.get("role")
                or item.get("prompt_version")!=PROMPT_VERSION):
            raise ValueError("unbound routing receipt")
        if "reason" not in item:
            validate_receipt(item)
            return
        if (set(item)!=FIELDS|{"reason"} or item["reason"]!="CALLER_DEADLINE_OR_BUSY"
                or item["status"]!="UNAVAILABLE_OR_INVALID" or item["usage_source"]!="unavailable"
                or item["provider_identity_attested"] is not False or type(item["retry_count"]) is not int
                or item["retry_count"]!=0 or any(item[k] is not None for k in
                (*TOKENS,"request_count","request_bytes","latency_ms","cost","ttft_ms"))):
            raise ValueError("invalid deadline receipt")
    # Preserve historical 0.5B Analyst receipts and allow the exact new
    # shared Qwen 3.5 9B model for either role. Receipts never attest endpoint identity.
    allowed = {(a if final.get("role")=="ANALYST" else c)["model"],
               lab_pair("qwen35-9b-shared")[0]["model"]}
    if final.get("model") not in allowed:
        raise ValueError("unbound routing receipt")
    check(final,final["model"])
    if primary is not None:
        check(primary,DGX_MODEL)
        if primary["status"]!="UNAVAILABLE_OR_INVALID":
            raise ValueError("fallback after a verdict")
    return r

def validate_record(r):
    if not isinstance(r,dict) or set(r)-{"evidence_provenance"}!={"classification","review_id","recorded_at","run_ids","correlation_sha256","context_sha256","state","invocations","production_authorized","operational_decision"}:
        raise ValueError("invalid record")
    if (r["classification"]!="SYNTHETIC_AI_INVOCATION_LEDGER_E23" or r["production_authorized"] is not False or r["operational_decision"]!="DENY"
        or not re.fullmatch(r"AI-[a-f0-9]{32}",r["review_id"]) or r["state"] not in ("UNKNOWN","DISPUTED","CANDIDATE_ONLY")
        or not all(isinstance(r[k],str) and re.fullmatch("[a-f0-9]{64}",r[k]) for k in ("correlation_sha256","context_sha256"))
        or not isinstance(r["run_ids"],list) or not 2<=len(r["run_ids"])<=5
        or any(not isinstance(x,str) or not re.fullmatch(r"RUN-[A-F0-9]{16}",x) for x in r["run_ids"])
        or sorted(set(r["run_ids"]))!=r["run_ids"] or not isinstance(r["invocations"],list) or len(r["invocations"])>2):
        raise ValueError("invalid record binding")
    # E23 archives carry no assertion about missing scenario receipts.
    if "evidence_provenance" in r:
        pin = r["evidence_provenance"]
        if (type(pin) is not dict or set(pin) != {"version", "owner_runs", "observed_sha256"}
                or type(pin["version"]) is not int or pin["version"] != 1
                or type(pin["owner_runs"]) is not list
                or pin["owner_runs"] != [run for run in r["run_ids"] if run in pin["owner_runs"]]
                or not isinstance(pin["observed_sha256"], str)
                or not re.fullmatch("[a-f0-9]{64}", pin["observed_sha256"])):
            raise ValueError("invalid evidence provenance")
    if datetime.fromisoformat(r["recorded_at"]).utcoffset()!=timezone.utc.utcoffset(None):raise ValueError("invalid recorded time")
    calls=[validate_rag_receipt(x) for x in r["invocations"]]
    if [x["role"] for x in calls] not in ([],["ANALYST"],["ANALYST","CRITIC"]):raise ValueError("invalid role sequence")
    if len(calls)==2 and calls[0]["status"]!="VALIDATED":raise ValueError("critic after rejected analyst")
    # When both roles used local routing, a single runtime profile must explain
    # their receipts. A successful primary DGX call needs no local-model match.
    fallbacks = [x for x in calls if "dgx_attempt" in x]
    if len(fallbacks)==2:
        from dgx_fallback_router import lab_pair
        shared_model = lab_pair("qwen35-9b-shared")[0]["model"]
        if sum(x["model"]==shared_model for x in fallbacks)==1:
            raise ValueError("mixed fallback routing profiles")
    if r["state"]!="UNKNOWN" and (len(calls)!=2 or any(x["status"]!="VALIDATED" for x in calls)):
        raise ValueError("invalid final state")
    return r

def decision_projection(record, assessment, hypotheses):
    """Bounded server-owned diagnostic handoff; never an action or authorization."""
    validate_record(record)
    if (assessment.get("classification") not in ("SYNTHETIC_DUAL_MODEL_ADVISORY_E20","SYNTHETIC_RAG_ADVISORY_E24")
            or assessment.get("state")!=record["state"] or assessment.get("context_sha256")!=record["context_sha256"]
            or assessment.get("invocations")!=record["invocations"] or assessment.get("production_authorized") is not False
            or assessment.get("operational_decision")!="DENY" or assessment.get("root_cause")!="UNKNOWN"
            or assessment.get("confidence") is not None or assessment.get("causality_established") is not False):
        raise ValueError("unbound advisory decision")
    result={"classification":"SYNTHETIC_AI_DECISION_HANDOFF","review_id":record["review_id"],
            "receipt_sha256":digest(record),"run_ids":record["run_ids"],"context_sha256":record["context_sha256"],
            "state":record["state"],"analyst":None,"critic":None,"observed_evidence":[],
            "action_authorized":False,"production_authorized":False,"operational_decision":"DENY"}
    if hypotheses is None:
        raise ValueError("missing writer hypotheses")
    _project_roles(record, assessment, result, hypotheses)
    return result


def _project_roles(record, assessment, result, hypotheses):
    refs={}
    for role in ("analyst","critic"):
        output=assessment.get(role)
        if output is None:continue
        if not isinstance(output,dict) or set(output) not in ({"candidate_id","evidence_ids","verdict"},{"candidate_id","evidence_ids","reference_ids","verdict"}):
            raise ValueError("invalid advisory output")
        calls=[c for c in record["invocations"] if c["role"]==role.upper()]
        if len(calls)!=1 or calls[0]["status"]!="VALIDATED":raise ValueError("unvalidated advisory output")
        cid,ids,verdict=output["candidate_id"],output["evidence_ids"],output["verdict"]
        rag=output.get("reference_ids",[])
        if (type(ids) is not list or type(rag) is not list or len(ids)>500 or len(rag)>500
                or any(not isinstance(x,str) or not 1<=len(x)<=256 for x in ids+rag)
                or len(set(ids))!=len(ids) or len(set(rag))!=len(rag)
                or any(not re.fullmatch(r"REF-[a-f0-9]{64}",x) for x in rag)):
            raise ValueError("invalid citation lists")
        if verdict=="ABSTAIN":
            if cid is not None or ids or rag:raise ValueError("invalid abstention")
        else:
            allowed=("SELECT_CANDIDATE",) if role=="analyst" else ("AGREE_CANDIDATE","CHALLENGE_CANDIDATE")
            if verdict not in allowed or not isinstance(cid, str) or not cid:
                raise ValueError("unbound candidate")
            if role=="critic" and (result["analyst"] is None or cid!=result["analyst"]["candidate_id"]):raise ValueError("critic candidate mismatch")
            if hypotheses is None:
                observed = assessment["observed_evidence"]
            else:
                h=[h for h in hypotheses if h["hypothesis_id"]==cid]
                if len(h)!=1:raise ValueError("unbound candidate")
                observed=h[0]["dependent_evidence"]+h[0]["dependency_evidence"]
            if sorted(ids)!=sorted(x["evidence_id"] for x in observed):raise ValueError("unbound evidence")
            for x in observed:
                item={k:x[k] for k in ("evidence_id","payload_hash","run_id","incident_id")}
                if item["run_id"] not in record["run_ids"] or not re.fullmatch(r"[a-f0-9]{64}",item["payload_hash"]):
                    raise ValueError("foreign evidence")
                if item["evidence_id"] in refs and refs[item["evidence_id"]]!=item:raise ValueError("conflicting evidence")
                refs[item["evidence_id"]]=item
        result[role]={"candidate_id":cid,"verdict":verdict,"evidence_ids":sorted(ids),"reference_ids":sorted(rag)}
    if record["state"]=="CANDIDATE_ONLY" and (result["analyst"] is None or result["critic"] is None or result["analyst"]["verdict"]!="SELECT_CANDIDATE" or result["critic"]["verdict"]!="AGREE_CANDIDATE"):
        raise ValueError("inconsistent candidate decision")
    result["observed_evidence"]=sorted(refs.values(),key=lambda x:(x["run_id"],x["evidence_id"]))


def _scenario_evidence(db, run_ids):
    owners, expected = {}, []
    wanted = set(run_ids)
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='scenarios'").fetchone():
        return owners, expected
    for tick, raw, batch_hash, receipt, step, step_hash, publication in db.execute(
            "SELECT s.tick,s.batches,s.batch_hash,s.receipt,j.step,j.step_hash,j.receipt "
            "FROM scenarios s LEFT JOIN journal j ON j.tick=s.tick WHERE s.receipt IS NOT NULL"):
        if EnterpriseClock.decode((tick, step, step_hash, publication))["publication"] is None:
            raise ValueError("scenario requires committed tick")
        incidents = EnterpriseClock.decode_scenario_capture(tick, (raw, batch_hash, receipt))["incidents"]
        batches = json.loads(raw)
        for incident, batch in zip(incidents, batches, strict=True):
            run = incident["run_id"]
            if run not in wanted:
                continue
            resource = incident["resource"]
            if run in owners or not batch or any(signal["resource"] != resource for signal in batch):
                raise ValueError("ambiguous SRE run owner")
            owners[run] = resource
            if not incident["evidence"]:
                raise ValueError("missing scenario evidence")
            for evidence in incident["evidence"]:
                expected.append(dict(run_id=run, incident_id=incident["incident_id"],
                                     evidence_id=evidence["evidence_id"],
                                     payload_hash=evidence["payload_hash"]))
    return owners, expected


def validate_stored_advisory(db, record, decision):
    """Replay writer invariants against the persisted evidence, without inference."""
    try:
        observed = decision.get("observed_evidence", [])
        if type(observed) is not list:
            raise ValueError("invalid observed evidence")
        # No hypothesis reconstruction or causal claim on read. Both role outputs
        # must account for the exact same stored evidence and candidate.
        projected = {"analyst": None, "critic": None}
        _project_roles(record, decision, projected, None)
        # Temporal ordering can dispute even an AGREE, but neither a missing
        # model nor an abstention can produce a disputed candidate.
        if record["state"] == "DISPUTED" and any(
                not projected[role] or projected[role]["verdict"] == "ABSTAIN"
                for role in ("analyst", "critic")):
            raise ValueError("incomplete disputed decision")
        if projected["observed_evidence"] != observed:
            raise ValueError("unbound stored evidence")
        validate_learned_projection(decision)
        validate_sre_projection(decision)
        refs = decision.get("sre_references", [])
        # Derive identifiable citations from the ledger's Runs, never from
        # the potentially truncated projection. Generic RAG IDs stay opaque.
        uncovered = {cid for role in ("analyst", "critic") if projected[role]
                     for cid in projected[role]["reference_ids"]}
        uncovered.difference_update(ref["citation_id"] for ref in refs)
        if uncovered:
            from sre_skill_candidate import SCOPES, candidate
            for resource in SCOPES:
                skill = candidate(resource)
                for run in record["run_ids"]:
                    cid = "REF-" + digest(dict(run_id=run, reference_id=skill["id"],
                                               sha256=skill["sha256"]))
                    if cid in uncovered:
                        raise ValueError("missing cited SRE projection")
        if refs and len({item["run_id"] for item in observed}) < 2:
            raise ValueError("missing candidate run")
        owners, expected = _scenario_evidence(db, record["run_ids"])
        pin = record.get("evidence_provenance")
        if pin is not None and (not set(pin["owner_runs"]).issubset(owners)
                                or digest(observed) != pin["observed_sha256"]):
            raise ValueError("missing scenario owner or altered evidence")
        # Analyst abstention stops before Critic and cites no evidence, even
        # when both Runs have verified scenario owners. Require the persisted
        # empty projection and owner checks above before accepting that state.
        analyst = projected["analyst"]
        if (pin is not None and record["state"] == "UNKNOWN"
                and analyst is not None and analyst["verdict"] == "ABSTAIN"
                and projected["critic"] is None and len(record["invocations"]) == 1
                and not observed and not refs and not decision.get("learned_references")):
            return

        # Both model lists can agree on the same incomplete or relabelled set.
        # Verify scenario-owned Runs even without SRE citations.
        # Preserve historical Runs without a scenario receipt.
        scoped = observed if refs else [
            item for item in observed if item["run_id"] in owners
        ]
        if sorted(expected, key=lambda e: (e["run_id"], e["evidence_id"])) != scoped:
            raise ValueError("scenario evidence mismatch")
        if any(owners.get(ref["run_id"]) != ref["resource"] for ref in refs):
            raise ValueError("unbound SRE run owner")
    except (TypeError, KeyError, AttributeError, sqlite3.OperationalError) as exc:
        raise ValueError("invalid stored advisory") from exc


def validate_modeled_record(record,projection):
    """Separate namespace from persisted Run/Evidence decisions; never a Policy handoff."""
    from enterprise_observation_correlation import modeled_review_context
    if not isinstance(record,dict) or set(record) not in ({"classification","review_id","recorded_at","provider_pair_sha256","assessment"},
                                     {"classification","review_id","recorded_at","provider_pair_sha256","assessment","prompt_version"}):
        raise ValueError("invalid modeled receipt")
    if (record["classification"]!="SYNTHETIC_MODELED_AI_LEDGER"
            or not re.fullmatch(r"MAI-[a-f0-9]{32}",record["review_id"])
            or not re.fullmatch(r"[a-f0-9]{64}",record["provider_pair_sha256"])
            or datetime.fromisoformat(record["recorded_at"]).utcoffset()!=timezone.utc.utcoffset(None)):
        raise ValueError("invalid modeled receipt binding")
    prompt=record.get("prompt_version","E30_V1")
    if prompt not in ("E30_V1","E30_V2"):raise ValueError("invalid modeled prompt version")
    context,candidates,aliases=modeled_review_context(projection)
    out=record["assessment"]
    if not isinstance(out,dict) or set(out)!={"classification","state","reason","projection_sha256","context_sha256",
        "through_tick","analyst","critic","invocations","root_cause","confidence","observed_evidence",
        "causality_established","action_authorized","production_authorized","operational_decision",
        "receipt_persisted","tenant_acl_qualified","model_independence_attested"}:
        raise ValueError("invalid modeled assessment")
    if (out["classification"]!="SYNTHETIC_MODELED_AI_ADVISORY" or out["projection_sha256"]!=projection["projection_sha256"]
            or out["context_sha256"]!=digest(context) or out["through_tick"]!=projection["through_tick"]
            or out["root_cause"]!="UNKNOWN" or out["confidence"] is not None or out["observed_evidence"]!=[]
            or out["operational_decision"]!="DENY" or out["receipt_persisted"] is not True
            or any(out[k] is not False for k in ("causality_established","action_authorized","production_authorized","tenant_acl_qualified","model_independence_attested"))):
        raise ValueError("unbound modeled assessment")
    if not isinstance(out["invocations"],list) or len(out["invocations"])>2:raise ValueError("invalid modeled invocations")
    calls=[validate_rag_receipt(r) for r in out["invocations"]]
    if [r["role"] for r in calls] not in ([],["ANALYST"],["ANALYST","CRITIC"]) or any(r["prompt_version"]!=prompt for r in calls):
        raise ValueError("invalid modeled role sequence")
    if len(calls)==2 and (calls[0]["status"]!="VALIDATED" or calls[0]["model"]==calls[1]["model"]):
        raise ValueError("invalid modeled critic invocation")
    if not candidates or len(candidates)>24 or len(aliases)>64:
        if calls:raise ValueError("unexpected modeled invocation")
    elif not calls:raise ValueError("missing modeled invocation")
    selected=None
    for i,role in enumerate(("analyst","critic")):
        v=out[role]
        valid=i<len(calls) and calls[i]["status"]=="VALIDATED"
        if not valid:
            if v is not None:raise ValueError("unvalidated modeled output")
            continue
        if not isinstance(v,dict) or set(v)!={"verdict","candidate_id","resource","metric","observation_refs"}:
            raise ValueError("invalid modeled output")
        if v["verdict"]=="ABSTAIN":
            if v!={"verdict":"ABSTAIN","candidate_id":None,"resource":None,"metric":None,"observation_refs":[]} or len(calls)!=i+1:
                raise ValueError("invalid modeled abstention")
            continue
        cid=v["candidate_id"]
        chosen=candidates.get(cid)
        if (chosen is None or v["resource"]!=chosen["resource"] or v["metric"]!=chosen["metric"]
                or v["observation_refs"]!=[aliases[x] for x in chosen["evidence_ids"]]
                or (role=="analyst" and v["verdict"]!="SELECT_CANDIDATE")
                or (role=="critic" and (cid!=selected or v["verdict"] not in ("AGREE_CANDIDATE","CHALLENGE_CANDIDATE")))):
            raise ValueError("unbound modeled output")
        if role=="analyst":selected=cid
    if len(calls)==2 and selected is None:raise ValueError("critic without selected candidate")
    if not candidates:state,reason="UNKNOWN","NO_CURRENT_ALERT"
    elif len(candidates)>24 or len(aliases)>64:state,reason="UNKNOWN","CONTEXT_LIMIT"
    elif any(out[r] is not None and out[r]["verdict"]=="ABSTAIN" for r in ("analyst","critic")):
        state,reason="UNKNOWN","MODEL_ABSTAINED"
    elif out["critic"] is None:state,reason="UNKNOWN","MODEL_REVIEW_INCOMPLETE"
    elif out["critic"]["verdict"]=="CHALLENGE_CANDIDATE":state,reason="DISPUTED","MODEL_CHALLENGE"
    else:state,reason="MODELED_ALERT_REVIEWED","THRESHOLD_COMPATIBILITY_ONLY"
    if (out["state"],out["reason"])!=(state,reason):raise ValueError("invalid modeled state")
    return record

class InvocationLedger:
    def __init__(self,root):
        self.clock=EnterpriseClock(root)
        with closing(self.clock.connect()) as db,db:
            db.execute("CREATE TABLE IF NOT EXISTS ai_invocation_reviews(review_id TEXT PRIMARY KEY,payload TEXT NOT NULL,payload_hash TEXT NOT NULL)")
            db.execute("CREATE TABLE IF NOT EXISTS ai_decision_handoffs(review_id TEXT PRIMARY KEY,payload TEXT NOT NULL,payload_hash TEXT NOT NULL)")
            db.execute("CREATE TABLE IF NOT EXISTS ai_modeled_reviews(review_id TEXT PRIMARY KEY,review_key TEXT UNIQUE NOT NULL,through_tick INTEGER NOT NULL,lookback_ticks INTEGER NOT NULL,payload TEXT NOT NULL,payload_hash TEXT NOT NULL)")
            db.execute("CREATE TABLE IF NOT EXISTS ai_dependency_reviews(review_id TEXT PRIMARY KEY,review_key TEXT UNIQUE NOT NULL,run_id TEXT NOT NULL,payload TEXT NOT NULL,payload_hash TEXT NOT NULL)")
            db.execute("CREATE TABLE IF NOT EXISTS ai_preaction_reviews(review_id TEXT PRIMARY KEY, run_id TEXT UNIQUE NOT NULL, target_id TEXT UNIQUE NOT NULL, payload TEXT NOT NULL, payload_hash TEXT NOT NULL)")
            db.execute("CREATE TABLE IF NOT EXISTS ai_enterprise_proxy_reviews(review_id TEXT PRIMARY KEY,review_key TEXT UNIQUE NOT NULL,run_id TEXT UNIQUE NOT NULL,payload TEXT NOT NULL,payload_hash TEXT NOT NULL)")
            db.execute("CREATE TABLE IF NOT EXISTS ai_enterprise_preaction_reviews(review_id TEXT PRIMARY KEY,run_id TEXT UNIQUE NOT NULL,target_id TEXT UNIQUE NOT NULL,payload TEXT NOT NULL,payload_hash TEXT NOT NULL)")
            db.execute("CREATE TABLE IF NOT EXISTS ai_enterprise_preaction_attempts(target_id TEXT PRIMARY KEY,observation_sha256 TEXT NOT NULL)")
            db.execute("CREATE TABLE IF NOT EXISTS ai_preaction_attempts(target_id TEXT PRIMARY KEY, observation_sha256 TEXT NOT NULL)")
            db.execute("CREATE TABLE IF NOT EXISTS ai_novashop_reviews(review_id TEXT PRIMARY KEY,run_id TEXT UNIQUE NOT NULL,payload TEXT NOT NULL,payload_hash TEXT NOT NULL)")
            db.execute("CREATE TABLE IF NOT EXISTS ai_novashop_attempts(run_id TEXT PRIMARY KEY,review_key TEXT NOT NULL)")
            db.execute("CREATE TABLE IF NOT EXISTS ai_novashop_redis_attempts(run_id TEXT PRIMARY KEY,target_key TEXT UNIQUE NOT NULL,candidate_sha256 TEXT NOT NULL)")
            db.execute("CREATE TABLE IF NOT EXISTS ai_novashop_redis_reviews(run_id TEXT PRIMARY KEY,review_id TEXT UNIQUE NOT NULL,payload TEXT NOT NULL,payload_hash TEXT NOT NULL)")
            db.execute("CREATE TABLE IF NOT EXISTS ai_n8n_review_attempts(run_id TEXT PRIMARY KEY, incident_id TEXT NOT NULL, admission_sha256 TEXT NOT NULL, state TEXT NOT NULL CHECK(state IN ('RESERVED','COMPLETED')), payload TEXT, payload_hash TEXT)")
            db.execute("CREATE TABLE IF NOT EXISTS ai_n8n_evidence_attempts(run_id TEXT PRIMARY KEY, state TEXT NOT NULL CHECK(state IN ('RESERVED','COMPLETED')), payload TEXT, payload_hash TEXT)")

    def _reserve_n8n_review(self,admission,*,publication=False):
        from lab_enterprise_component_proxies import digest as proxy_digest
        run_id=admission["run_id"];iid=admission["incident_id"];h=proxy_digest(admission)
        with closing(self.clock.connect()) as db,db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT COUNT(*) FROM ai_n8n_review_attempts").fetchone()[0]>=MAX_RECORDS:
                raise ValueError("n8n ledger full")
            if db.execute("SELECT 1 FROM ai_n8n_review_attempts WHERE run_id=?",(run_id,)).fetchone():
                raise ValueError("previous n8n review attempt requires readback or reconciliation")
            db.execute("INSERT INTO ai_n8n_review_attempts VALUES(?,?,?,'RESERVED',NULL,NULL)",(run_id,iid,h))
            if publication:
                db.execute("INSERT INTO ai_n8n_evidence_attempts VALUES(?,'RESERVED',NULL,NULL)",(run_id,))
        return iid,h

    def _complete_n8n_review(self,record,run_id,iid,h):
        from lab_enterprise_component_proxies import digest as proxy_digest
        self._validate_n8n_review(record,run_id,iid,h)
        raw=json.dumps(record,sort_keys=True,separators=(",",":"),allow_nan=False)
        with closing(self.clock.connect()) as db,db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("UPDATE ai_n8n_review_attempts SET state='COMPLETED',payload=?,payload_hash=? WHERE run_id=? AND incident_id=? AND admission_sha256=? AND state='RESERVED' AND payload IS NULL",
                          (raw,proxy_digest(record),run_id,iid,h)).rowcount!=1:
                raise ValueError("n8n reservation changed")

    def execute_n8n_review(self,port,token,run_id,analyst_provider,critic_provider,*,timeout_seconds=60):
        """Reserve a canonical Run before any inference. Incomplete attempts need reconciliation."""
        from n8n_measured_handoff import read_admission,review_only
        from ai_runtime import provider_pair
        a,c=provider_pair({"analyst":analyst_provider,"critic":critic_provider},(port,))
        if type(timeout_seconds) is not int or not 1<=timeout_seconds<=60:
            raise ValueError("invalid review timeout")
        iid,h=self._reserve_n8n_review(read_admission(port,token,run_id))
        record=review_only(port,token,run_id,a,c,timeout_seconds=timeout_seconds)
        self._complete_n8n_review(record,run_id,iid,h)
        return self.n8n_review_snapshot(self.clock,run_id)

    def execute_n8n_review_with_evidence(self,port,token,run_id,analyst_provider,critic_provider,
                                         *,guard,evidence_port,timeout_seconds=60,owned=None):
        """One private owned review/publication; durable diagnostic before any Evidence write.

        An optional trusted in-process owner remains under its outer controller.
        The persisted result is still historical only and never action authority.
        """
        from n8n_measured_handoff import read_admission,open_review_handoff
        from ai_runtime import provider_pair
        from n8n_guarded_evidence import publish_existing_run,verify_existing_run
        from enterprise_proxy_guarded_publication import GuardedEnterpriseProxyPublisher
        from enterprise_proxy_archive import ROOTS
        from lab_enterprise_component_proxies import digest as proxy_digest
        a,c=provider_pair({"analyst":analyst_provider,"critic":critic_provider},(port,evidence_port))
        if (type(timeout_seconds) is not int or not 1<=timeout_seconds<=60
            or type(guard) is not GuardedEnterpriseProxyPublisher or port==evidence_port
            or type(evidence_port) is not int or not 1024<=evidence_port<=65535 or evidence_port in (7770,7777,7790)):
            raise ValueError("invalid publication scope")
        admission=read_admission(port,token,run_id)
        if guard.scope[:2]!=("synthetic-demo",ROOTS[admission["family"]]):
            raise ValueError("foreign publication scope")
        iid,h=self._reserve_n8n_review(admission,publication=True)
        with open_review_handoff(port,token,run_id,a,c,timeout_seconds=timeout_seconds,owned=owned) as (owner,receipt,bundle,record):
            self._complete_n8n_review(record,run_id,iid,h)
            binding=publish_existing_run(guard,owner,receipt,bundle,port,token,evidence_port,run_id)
        if verify_existing_run(guard,receipt,bundle,port,token,evidence_port,run_id)!=binding:
            raise ValueError("publication readback changed")
        joined={"classification":"V3_N8N_DURABLE_EVIDENCE_JOURNAL_ONLY","run_id":run_id,"incident_id":iid,
                "review_record_sha256":proxy_digest(record),"binding":binding,"historical_only":True,
                "live_freshness_attested":False,"action_authorized":False,"production_authorized":False}
        with closing(self.clock.connect()) as db,db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("UPDATE ai_n8n_evidence_attempts SET state='COMPLETED',payload=?,payload_hash=? WHERE run_id=? AND state='RESERVED' AND payload IS NULL",
                          (json.dumps(joined,sort_keys=True,separators=(",",":"),allow_nan=False),proxy_digest(joined),run_id)).rowcount!=1:
                raise ValueError("publication reservation changed")
        return self.n8n_evidence_snapshot(self.clock,run_id,guard,port,token,evidence_port)

    @staticmethod
    def n8n_evidence_attempt_state(clock,run_id):
        """Legacy worlds without the new table have no integrated publication attempt."""
        if type(clock) is not EnterpriseClock or not isinstance(run_id,str) or not re.fullmatch(r"RUN-[A-F0-9]{16}",run_id):
            raise ValueError("invalid publication scope")
        with closing(clock.connect()) as db:
            db.execute("PRAGMA query_only=ON")
            if db.execute("SELECT 1 FROM sqlite_schema WHERE type='table' AND name='ai_n8n_evidence_attempts'").fetchone() is None:
                return None
            row=db.execute("SELECT state FROM ai_n8n_evidence_attempts WHERE run_id=?",(run_id,)).fetchone()
        return row[0] if row is not None else None

    @staticmethod
    def n8n_evidence_snapshot(clock,run_id,guard,port,token,evidence_port):
        """Require complete journal, guarded product readback, and unchanged original review."""
        from n8n_guarded_evidence import verify_existing_run
        from lab_enterprise_component_proxies import digest as proxy_digest
        snap=InvocationLedger.n8n_review_snapshot(clock,run_id)
        if InvocationLedger.n8n_evidence_attempt_state(clock,run_id)!="COMPLETED":
            raise ValueError("publication incomplete or absent; reconciliation required")
        with closing(clock.connect()) as db:
            db.execute("PRAGMA query_only=ON")
            row=db.execute("SELECT payload,payload_hash FROM ai_n8n_evidence_attempts WHERE run_id=? AND state='COMPLETED'",(run_id,)).fetchone()
        if row is None:raise ValueError("publication changed")
        record=json.loads(row[0]);review=snap["review"]
        binding=verify_existing_run(guard,review["observation"],review["review_bundle"],port,token,evidence_port,run_id)
        expected={"classification":"V3_N8N_DURABLE_EVIDENCE_JOURNAL_ONLY","run_id":run_id,"incident_id":snap["incident_id"],
                  "review_record_sha256":snap["record_sha256"],"binding":binding,"historical_only":True,
                  "live_freshness_attested":False,"action_authorized":False,"production_authorized":False}
        if record!=expected or proxy_digest(record)!=row[1] or InvocationLedger.n8n_review_snapshot(clock,run_id)!=snap:
            raise ValueError("publication journal mismatch")
        return {"record":record,"record_sha256":row[1]}

    @staticmethod
    def _validate_n8n_review(record,run_id,iid,admission_sha256):
        from enterprise_proxy_preaction_binding import validate
        from lab_enterprise_component_proxies import digest as proxy_digest
        if (type(record) is not dict or record.get("classification")!="V3_N8N_MEASURED_MODEL_REVIEW_ONLY"
                or record.get("run_id")!=run_id or record.get("incident_id")!=iid
                or record.get("core_admission_sha256")!=admission_sha256
                or record.get("receipt_sha256")!=proxy_digest({k:v for k,v in record.items() if k!="receipt_sha256"})
                or record.get("root_cause")!="UNKNOWN" or record.get("operational_decision")!="DENY"
                or any(record.get(k) is not False for k in ("persisted_evidence","durable_review_persisted","live_freshness_attested",
                    "action_authorized","execution_submitted","learn_eligible","production_authorized"))):
            raise ValueError("unverified n8n review")
        o,_,v=validate(record["observation"],record["review_bundle"])
        if (record.get("family")!=o["incident_type"] or not isinstance(iid,str)
                or not re.fullmatch(r"INC-N8N-LAB-"+o["incident_type"]+r"-[A-Z0-9]{1,32}",iid)
                or record.get("state")!=v["state"] or record.get("model_transport_invocations")!=len(v["invocations"])):
            raise ValueError("n8n review scope")
        return record

    @staticmethod
    def n8n_review_snapshot(clock,run_id):
        """Read completed journal only; never perform inference or claim live freshness."""
        from lab_enterprise_component_proxies import digest as proxy_digest
        if type(clock) is not EnterpriseClock or not isinstance(run_id,str) or not re.fullmatch(r"RUN-[A-F0-9]{16}",run_id):
            raise ValueError("invalid n8n journal scope")
        with closing(clock.connect()) as db:
            db.execute("PRAGMA query_only=ON")
            row=db.execute("SELECT incident_id,admission_sha256,state,payload,payload_hash FROM ai_n8n_review_attempts WHERE run_id=?",(run_id,)).fetchone()
        if row is None: raise KeyError("n8n review unavailable")
        iid,h,state,raw,sha=row
        if state!="COMPLETED" or raw is None: raise ValueError("incomplete n8n review; reconciliation required")
        record=json.loads(raw)
        if proxy_digest(record)!=sha: raise ValueError("corrupt n8n review")
        InvocationLedger._validate_n8n_review(record,run_id,iid,h)
        return {"classification":"V3_N8N_HISTORICAL_REVIEW_LEDGER_ONLY","run_id":run_id,"incident_id":iid,
                "review":record,"record_sha256":sha,"durable_review_persisted":True,
                "live_freshness_attested":False,"action_authorized":False,"production_authorized":False}

    @staticmethod
    def _preaction_row(row,read_context,run_id):
        from dependency_preaction_review_binding import bind_readback
        rid,stored_run,target,raw,sha=row
        record=json.loads(raw)
        if (type(record) is not dict or set(record)!={"classification","review_id","run_id","bundle","binding"}
                or record["classification"]!="SYNTHETIC_E32_PREACTION_LEDGER"
                or record["review_id"]!=rid or not re.fullmatch(r"PAI-[a-f0-9]{32}",rid)
                or stored_run!=run_id or record["run_id"]!=run_id
                or digest(record)!=sha):
            raise ValueError("invalid preaction ledger record")
        binding=bind_readback(read_context,run_id,record["bundle"])
        if (binding!=record["binding"] or binding["target_id"]!=target
                or rid!="PAI-"+digest([run_id,binding["review_sha256"]])[:32]):
            raise ValueError("preaction ledger binding mismatch")
        return {"review_id":rid,"receipt_sha256":sha,"assessment":record["bundle"]["review"],
                "binding":binding,"receipt_persisted":True,"live_freshness_attested":False,
                "action_authorized":False,"operational_decision":"DENY","production_authorized":False}

    def execute_preaction(self,owner,receipt,publish,read_context,analyst_provider,critic_provider,*,timeout_seconds=50,publication_guard=None):
        """Internal owner-driven orchestration; never accept an external review bundle.

        Publication can succeed before ledger commit. An incomplete episode is
        not an admission and is never automatically retried or marked complete.
        """
        from dependency_preaction import PreactionOwner
        from dependency_preaction_review import review_with_observations
        from dependency_preaction_review_binding import owner_review_rows,bind_readback
        from dependency_component_archive import require
        import fcntl,os,stat
        require(type(owner) is PreactionOwner and callable(publish) and callable(read_context),"invalid preaction boundary")
        if publication_guard is not None:
            from dependency_guarded_publication import GuardedReviewPublisher
            require(type(publication_guard) is GuardedReviewPublisher,"invalid publication guard")
        target=receipt["observation"]["target_id"]
        fd=os.open(self.clock.path.parent/"preaction-review.lock",os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW|os.O_NONBLOCK,0o600)
        try:
            info=os.fstat(fd)
            require(stat.S_ISREG(info.st_mode) and info.st_uid==os.getuid()
                    and not info.st_mode&0o077 and info.st_nlink==1,"unsafe preaction lock")
            fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
            with closing(self.clock.connect()) as db:
                row=db.execute("SELECT review_id,run_id,target_id,payload,payload_hash FROM ai_preaction_reviews WHERE target_id=?",(target,)).fetchone()
                if row is not None:
                    # Replay is explicit via read_preaction, never a new live review.
                    raise ValueError("target already reviewed; use historical readback")
                require(db.execute("SELECT COUNT(*) FROM ai_preaction_attempts").fetchone()[0]<MAX_RECORDS,"preaction attempt ledger full")
                require(db.execute("SELECT 1 FROM ai_preaction_attempts WHERE target_id=?",(target,)).fetchone() is None,
                        "previous attempt requires reconciliation; no automatic retry")
            owner.read_for_review(receipt)
            # Durable reservation before inference: crash/outage must not permit
            # an implicit second review of the same target.
            with closing(self.clock.connect()) as db,db:
                db.execute("BEGIN IMMEDIATE")
                db.execute("INSERT INTO ai_preaction_attempts VALUES(?,?)",(target,receipt["observation_sha256"]))
            bundle=review_with_observations(owner,receipt,analyst_provider,critic_provider,timeout_seconds=timeout_seconds)
            stamp=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            guarded_binding=None
            if publication_guard is None:
                rows=owner_review_rows(owner,receipt,bundle,stamp)
                run_id=publish(rows)
            else:
                run_id,guarded_binding=publication_guard.publish(
                    owner,receipt,bundle,stamp,publish,read_context)
            binding=bind_readback(read_context,run_id,bundle)
            if publication_guard is not None:
                require(binding==guarded_binding,"guarded readback changed before ledger commit")
            owner.read_for_review(receipt)
            rid="PAI-"+digest([run_id,binding["review_sha256"]])[:32]
            record={"classification":"SYNTHETIC_E32_PREACTION_LEDGER","review_id":rid,
                    "run_id":run_id,"bundle":bundle,"binding":binding}
            row=(rid,run_id,target,json.dumps(record,sort_keys=True,separators=(",",":"),allow_nan=False),digest(record))
            result=self._preaction_row(row,read_context,run_id)
            owner.read_for_review(receipt)
            with closing(self.clock.connect()) as db,db:
                db.execute("BEGIN IMMEDIATE")
                require(db.execute("SELECT COUNT(*) FROM ai_preaction_reviews").fetchone()[0]<MAX_RECORDS,"preaction ledger full")
                db.execute("INSERT INTO ai_preaction_reviews VALUES(?,?,?,?,?)",row)
            return result
        finally:os.close(fd)

    def read_preaction(self,review_id,read_context,run_id):
        """Read only; no models, target reconstruction, freshness or action."""
        if not isinstance(review_id,str) or not re.fullmatch(r"PAI-[a-f0-9]{32}",review_id):
            raise ValueError("invalid preaction review ID")
        with closing(self.clock.connect()) as db:
            row=db.execute("SELECT review_id,run_id,target_id,payload,payload_hash FROM ai_preaction_reviews WHERE review_id=?",(review_id,)).fetchone()
        if row is None:raise KeyError("preaction review unavailable")
        return self._preaction_row(row,read_context,run_id)

    @staticmethod
    def preaction_snapshot(clock,read_context,run_id,review_id=None):
        """Read an existing E32 review by exact Run, without configuring providers.

        Do not initialize a ledger, create missing tables, or infer again.
        Only a deployment-owned EnterpriseClock and context reader may be used.
        """
        if (type(clock) is not EnterpriseClock or not callable(read_context)
                or not isinstance(run_id,str) or not re.fullmatch(r"RUN-[A-F0-9]{16}",run_id)
                or (review_id is not None and (not isinstance(review_id,str)
                    or not re.fullmatch(r"PAI-[a-f0-9]{32}",review_id)))):
            raise ValueError("invalid preaction readback scope")
        with closing(clock.connect()) as db:
            db.execute("PRAGMA query_only=ON")
            if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='ai_preaction_reviews'").fetchone() is None:
                raise KeyError("preaction review unavailable")
            row=db.execute("SELECT review_id,run_id,target_id,payload,payload_hash FROM ai_preaction_reviews WHERE run_id=?",(run_id,)).fetchone()
        if row is None or (review_id is not None and row[0]!=review_id):
            raise KeyError("preaction review unavailable")
        result=InvocationLedger._preaction_row(row,read_context,run_id)
        return {"classification":"SYNTHETIC_GAMMA_E32_READBACK",
                "inference_performed":False,"historical_only":True,**result}

    def _dependency_row(self,row,read_context,run_id):
        from recovery_verify import verify_component_archive
        from evidence_retrieval import index_references
        from dependency_component_archive import ROOTS
        rid,key,stored_run,raw,sha=row
        record=json.loads(raw)
        out=record["assessment"]
        proof=verify_component_archive(read_context,run_id)
        if (set(record)!={"classification","review_id","provider_pair_sha256","prompt_version","assessment"}
                or record["classification"]!="SYNTHETIC_DEPENDENCY_AI_LEDGER" or record["review_id"]!=rid
                or stored_run!=run_id or digest(record)!=sha or record["prompt_version"]!="E31_V1"
                or not re.fullmatch(r"[a-f0-9]{64}",record["provider_pair_sha256"])
                or key!=digest([digest(proof),record["provider_pair_sha256"],"E31_V1"])
                or out["classification"]!="SYNTHETIC_DEPENDENCY_ARCHIVE_MODEL_REVIEW"
                or out["run_id"]!=run_id or out["incident_id"]!=proof["incident_id"]
                or out["incident_type"]!=proof["incident_type"] or out["incident_type"] not in ROOTS
                or out["receipt_sha256"]!=proof["receipt_sha256"] or out["archive_sha256"]!=digest(proof)
                or out["component_verdict"]!=proof["component_verdict"]
                or index_references(out["evidence"])!=index_references(proof["evidence"])
                or digest({k:v for k,v in out.items() if k!="review_sha256"})!=out["review_sha256"]
                or out["root_cause"]!="UNKNOWN" or out["confidence"] is not None
                or out["operational_decision"]!="DENY"
                or any(out[k] is not False for k in ("causality_established","model_independence_attested","worker_action_verified","learn_eligible","action_authorized","production_authorized"))):
            raise ValueError("unverified dependency review")
        calls=out["invocations"]
        if not isinstance(calls,list) or [c["role"] for c in calls] not in (["ANALYST"],["ANALYST","CRITIC"]):
            raise ValueError("invalid review sequence")
        expected=sorted(index_references(proof["evidence"]))
        for index,role in enumerate(("ANALYST","CRITIC")):
            answer=out[role.lower()]
            call=calls[index] if index<len(calls) else None
            if call is not None and (validate_receipt(call)!=call or call["prompt_version"]!="E31_V1"):
                raise ValueError("invalid dependency invocation")
            if call is None or call["status"]!="VALIDATED":
                if answer is not None:raise ValueError("unvalidated dependency answer")
            elif answer!={"candidate_id":None,"evidence_ids":[],"verdict":"ABSTAIN"}:
                if (not isinstance(answer,dict) or set(answer)!={"candidate_id","evidence_ids","verdict"}
                    or answer["candidate_id"]!="C001" or answer["evidence_ids"]!=expected
                    or answer["verdict"] not in (("SELECT_CANDIDATE",) if index==0 else ("AGREE_CANDIDATE","CHALLENGE_CANDIDATE"))):
                    raise ValueError("invalid dependency citations")
        analyst=out["analyst"];critic=out["critic"]
        if len(calls)==2 and (analyst is None or analyst["verdict"]!="SELECT_CANDIDATE"):
            raise ValueError("critic without selected candidate")
        state={"AGREE_CANDIDATE":"OBSERVATION_SUPPORTED","CHALLENGE_CANDIDATE":"DISPUTED"}.get(critic["verdict"] if critic else None,"UNKNOWN")
        if out["state"]!=state:raise ValueError("invalid dependency state")
        return {"review_id":rid,"receipt_sha256":sha,"assessment":out,"receipt_persisted":True,
                "operational_decision":"DENY","production_authorized":False}

    def execute_dependency(self,read_context,run_id,analyst_provider,critic_provider,*,timeout_seconds=120):
        from dependency_ai_review import review
        from recovery_verify import verify_component_archive
        from ai_runtime import provider_pair
        import fcntl,os,stat
        a,c=provider_pair({"analyst":analyst_provider,"critic":critic_provider})
        proof=verify_component_archive(read_context,run_id)
        pair=digest([a,c]);key=digest([digest(proof),pair,"E31_V1"])
        fd=os.open(self.clock.path.parent/"dependency-review.lock",os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW|os.O_NONBLOCK,0o600)
        try:
            info=os.fstat(fd)
            if not stat.S_ISREG(info.st_mode) or info.st_uid!=os.getuid() or info.st_mode&0o077 or info.st_nlink!=1:
                raise ValueError("unsafe dependency review lock")
            fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
            with closing(self.clock.connect()) as db:
                row=db.execute("SELECT review_id,review_key,run_id,payload,payload_hash FROM ai_dependency_reviews WHERE review_key=?",(key,)).fetchone()
                if row is not None:return self._dependency_row(row,read_context,run_id)
                if db.execute("SELECT COUNT(*) FROM ai_dependency_reviews").fetchone()[0]>=MAX_RECORDS:raise ValueError("dependency ledger capacity reached")
            out=review(read_context,run_id,a,c,timeout_seconds=timeout_seconds)
            if out["archive_sha256"]!=digest(proof):raise ValueError("dependency archive changed before inference")
            record={"classification":"SYNTHETIC_DEPENDENCY_AI_LEDGER","review_id":"DAI-"+uuid.uuid4().hex,
                    "provider_pair_sha256":pair,"prompt_version":"E31_V1","assessment":out}
            row=(record["review_id"],key,run_id,json.dumps(record,sort_keys=True,separators=(",",":"),allow_nan=False),digest(record))
            result=self._dependency_row(row,read_context,run_id)
            with closing(self.clock.connect()) as db,db:
                db.execute("BEGIN IMMEDIATE")
                if db.execute("SELECT COUNT(*) FROM ai_dependency_reviews").fetchone()[0]>=MAX_RECORDS:raise ValueError("dependency ledger capacity reached")
                db.execute("INSERT INTO ai_dependency_reviews VALUES(?,?,?,?,?)",row)
            return result
        finally:os.close(fd)

    def find_dependency(self,read_context,run_id,analyst_provider,critic_provider):
        """Read only the exact configured pair and verified archive, never infer."""
        from recovery_verify import verify_component_archive
        from ai_runtime import provider_pair
        a,c=provider_pair({"analyst":analyst_provider,"critic":critic_provider})
        proof=verify_component_archive(read_context,run_id)
        key=digest([digest(proof),digest([a,c]),"E31_V1"])
        with closing(self.clock.connect()) as db:
            row=db.execute("SELECT review_id,review_key,run_id,payload,payload_hash FROM ai_dependency_reviews WHERE review_key=? AND run_id=?",(key,run_id)).fetchone()
        if row is None:raise KeyError("dependency review unavailable")
        return self._dependency_row(row,read_context,run_id)

    def read_dependency(self,review_id,read_context,run_id):
        if not isinstance(review_id,str) or not re.fullmatch(r"DAI-[a-f0-9]{32}",review_id):
            raise ValueError("invalid dependency review id")
        with closing(self.clock.connect()) as db:
            row=db.execute("SELECT review_id,review_key,run_id,payload,payload_hash FROM ai_dependency_reviews WHERE review_id=?",(review_id,)).fetchone()
        if row is None:raise KeyError("dependency review unavailable")
        return self._dependency_row(row,read_context,run_id)

    @staticmethod
    def _enterprise_proxy_row(row,read_context,run_id):
        from enterprise_proxy_ai_review import proof
        from evidence_retrieval import index_references
        from lab_enterprise_component_proxies import digest as proxy_digest
        from dual_model_advisory import strict_json
        rid,key,stored_run,raw,sha=row
        record=strict_json(raw)
        out=record["assessment"]
        verified=proof(read_context,run_id)
        if (set(record)!={"classification","review_id","provider_pair_sha256","prompt_version","assessment"}
                or record["classification"]!="SYNTHETIC_ENTERPRISE_PROXY_AI_LEDGER"
                or record["review_id"]!=rid or not re.fullmatch(r"EAI-[a-f0-9]{32}",rid)
                or stored_run!=run_id or digest(record)!=sha or record["prompt_version"]!="E33_V1"
                or not re.fullmatch(r"[a-f0-9]{64}",record["provider_pair_sha256"])
                or key!=digest([proxy_digest(verified),record["provider_pair_sha256"],"E33_V1"])
                or out["classification"]!="SYNTHETIC_ENTERPRISE_PROXY_MODEL_REVIEW"
                or out["run_id"]!=run_id or out["incident_id"]!=verified["incident_id"]
                or out["incident_type"]!=verified["projection"]["kind"]
                or out["projection_sha256"]!=verified["projection_sha256"]
                or out["archive_sha256"]!=proxy_digest(verified)
                or out["component_verdict"]!=verified["component_verdict"]
                or index_references(out["evidence"])!=index_references(verified["evidence"])
                or proxy_digest({k:v for k,v in out.items() if k!="review_sha256"})!=out["review_sha256"]
                or out["root_cause"]!="UNKNOWN" or out["confidence"] is not None
                or out["operational_decision"]!="DENY"
                or any(out[k] is not False for k in ("causality_established","model_independence_attested",
                    "worker_action_verified","fresh_post_action_observation","learn_eligible","action_authorized","production_authorized"))):
            raise ValueError("unverified enterprise proxy review")
        expected_fields={"classification","run_id","incident_id","incident_type","archive_sha256",
            "projection_sha256","component_verdict","evidence","state","analyst","critic","invocations",
            "root_cause","confidence","causality_established","model_independence_attested",
            "worker_action_verified","fresh_post_action_observation","learn_eligible","action_authorized",
            "production_authorized","operational_decision","review_sha256"}
        if set(out)!=expected_fields:raise ValueError("unexpected review fields")
        calls=out["invocations"]
        if type(calls) is not list or [c["role"] for c in calls] not in (["ANALYST"],["ANALYST","CRITIC"]):
            raise ValueError("invalid review sequence")
        expected=sorted(index_references(verified["evidence"]))
        for index,role in enumerate(("ANALYST","CRITIC")):
            answer=out[role.lower()]
            call=calls[index] if index<len(calls) else None
            if call is not None and (validate_receipt(call)!=call or call["prompt_version"]!="E33_V1"):
                raise ValueError("invalid proxy invocation")
            if call is None or call["status"]!="VALIDATED":
                if answer is not None:raise ValueError("unvalidated proxy answer")
            elif answer!={"candidate_id":None,"evidence_ids":[],"verdict":"ABSTAIN"}:
                if (type(answer) is not dict or set(answer)!={"candidate_id","evidence_ids","verdict"}
                    or answer["candidate_id"]!="C001" or answer["evidence_ids"]!=expected
                    or answer["verdict"] not in (("SELECT_CANDIDATE",) if index==0 else ("AGREE_CANDIDATE","CHALLENGE_CANDIDATE"))):
                    raise ValueError("invalid proxy citations")
        analyst,critic=out["analyst"],out["critic"]
        if len(calls)==2 and (analyst is None or analyst["verdict"]!="SELECT_CANDIDATE" or calls[0]["model"]==calls[1]["model"]):
            raise ValueError("invalid critic sequence")
        if len(calls)==1 and analyst is not None and analyst["verdict"]=="SELECT_CANDIDATE":
            raise ValueError("missing critic invocation")
        state={"AGREE_CANDIDATE":"OBSERVATION_SUPPORTED","CHALLENGE_CANDIDATE":"DISPUTED"}.get(critic["verdict"] if critic else None,"UNKNOWN")
        if out["state"]!=state:raise ValueError("invalid proxy state")
        return {"review_id":rid,"receipt_sha256":sha,"assessment":out,"receipt_persisted":True,
                "operational_decision":"DENY","production_authorized":False}

    def execute_enterprise_proxy(self,read_context,run_id,analyst_provider,critic_provider,*,timeout_seconds=120):
        from enterprise_proxy_ai_review import proof,review
        from lab_enterprise_component_proxies import digest as proxy_digest
        from ai_runtime import provider_pair
        import fcntl,os,stat
        a,c=provider_pair({"analyst":analyst_provider,"critic":critic_provider})
        if type(timeout_seconds) is not int or not 1<=timeout_seconds<=120:raise ValueError("invalid timeout")
        verified=proof(read_context,run_id)
        pair=digest([a,c]);key=digest([proxy_digest(verified),pair,"E33_V1"])
        fd=os.open(self.clock.path.parent/"enterprise-proxy-review.lock",os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW|os.O_NONBLOCK,0o600)
        try:
            info=os.fstat(fd)
            if not stat.S_ISREG(info.st_mode) or info.st_uid!=os.getuid() or info.st_mode&0o077 or info.st_nlink!=1:
                raise ValueError("unsafe proxy review lock")
            fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
            with closing(self.clock.connect()) as db:
                row=db.execute("SELECT review_id,review_key,run_id,payload,payload_hash FROM ai_enterprise_proxy_reviews WHERE run_id=?",(run_id,)).fetchone()
                if row is not None:
                    if row[1]!=key:raise ValueError("proxy review identity changed")
                    return self._enterprise_proxy_row(row,read_context,run_id)
                if db.execute("SELECT COUNT(*) FROM ai_enterprise_proxy_reviews").fetchone()[0]>=MAX_RECORDS:raise ValueError("proxy ledger capacity reached")
            out=review(read_context,run_id,a,c,timeout_seconds=timeout_seconds)
            if out["archive_sha256"]!=proxy_digest(verified):raise ValueError("proxy archive changed")
            record={"classification":"SYNTHETIC_ENTERPRISE_PROXY_AI_LEDGER","review_id":"EAI-"+uuid.uuid4().hex,
                    "provider_pair_sha256":pair,"prompt_version":"E33_V1","assessment":out}
            row=(record["review_id"],key,run_id,json.dumps(record,sort_keys=True,separators=(",",":"),allow_nan=False),digest(record))
            result=self._enterprise_proxy_row(row,read_context,run_id)
            with closing(self.clock.connect()) as db,db:
                db.execute("BEGIN IMMEDIATE")
                if db.execute("SELECT COUNT(*) FROM ai_enterprise_proxy_reviews").fetchone()[0]>=MAX_RECORDS:raise ValueError("proxy ledger capacity reached")
                db.execute("INSERT INTO ai_enterprise_proxy_reviews VALUES(?,?,?,?,?)",row)
            return result
        finally:os.close(fd)

    def read_enterprise_proxy(self,review_id,read_context,run_id):
        """Read only; no provider configuration, inference or action."""
        if not isinstance(review_id,str) or not re.fullmatch(r"EAI-[a-f0-9]{32}",review_id):
            raise ValueError("invalid proxy review id")
        with closing(self.clock.connect()) as db:
            db.execute("PRAGMA query_only=ON")
            row=db.execute("SELECT review_id,review_key,run_id,payload,payload_hash FROM ai_enterprise_proxy_reviews WHERE review_id=? AND run_id=?",(review_id,run_id)).fetchone()
        if row is None:raise KeyError("proxy review unavailable")
        return self._enterprise_proxy_row(row,read_context,run_id)

    @staticmethod
    def enterprise_proxy_snapshot(clock,read_context,run_id,review_id=None):
        """Read an existing review without initializing a ledger or configuring AI."""
        if (type(clock) is not EnterpriseClock or not callable(read_context)
                or not isinstance(run_id,str) or not re.fullmatch(r"RUN-[A-F0-9]{16}",run_id)
                or (review_id is not None and (not isinstance(review_id,str)
                    or not re.fullmatch(r"EAI-[a-f0-9]{32}",review_id)))):
            raise ValueError("invalid proxy readback scope")
        with closing(clock.connect()) as db:
            db.execute("PRAGMA query_only=ON")
            if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='ai_enterprise_proxy_reviews'").fetchone() is None:
                raise KeyError("proxy review unavailable")
            row=db.execute("SELECT review_id,review_key,run_id,payload,payload_hash FROM ai_enterprise_proxy_reviews WHERE run_id=?",(run_id,)).fetchone()
        if row is None or (review_id is not None and row[0]!=review_id):
            raise KeyError("proxy review unavailable")
        result=InvocationLedger._enterprise_proxy_row(row,read_context,run_id)
        return {"classification":"SYNTHETIC_GAMMA_ENTERPRISE_PROXY_READBACK",
                "inference_performed":False,"historical_only":True,**result}

    @staticmethod
    def _enterprise_preaction_row(row,read_context,run_id):
        from enterprise_proxy_preaction_binding import bind_readback
        from dual_model_advisory import strict_json
        rid,stored_run,target,raw,sha=row
        record=strict_json(raw)
        if (type(record) is not dict or set(record)!={"classification","review_id","run_id","observation","bundle","binding"}
                or record["classification"]!="SYNTHETIC_ENTERPRISE_PROXY_PREACTION_LEDGER"
                or record["review_id"]!=rid or not re.fullmatch(r"EPAI-[a-f0-9]{32}",rid)
                or stored_run!=run_id or record["run_id"]!=run_id or digest(record)!=sha):
            raise ValueError("invalid enterprise preaction record")
        binding=bind_readback(read_context,run_id,record["observation"],record["bundle"])
        if (binding!=record["binding"] or binding["target_id"]!=target
                or rid!="EPAI-"+digest([run_id,binding["review_sha256"]])[:32]):
            raise ValueError("enterprise preaction binding mismatch")
        return {"review_id":rid,"receipt_sha256":sha,"assessment":record["bundle"]["review"],
                "binding":binding,"receipt_persisted":True,"historical_only":True,
                "live_freshness_attested":False,"action_authorized":False,
                "operational_decision":"DENY","production_authorized":False}

    def execute_enterprise_preaction(self,owner,receipt,core_port,token,evidence_port,read_context,
                                     analyst_provider,critic_provider,*,timeout_seconds=60,publication_guard=None):
        """Reserve target durably before inference. No retry or grant on partial failure."""
        from enterprise_proxy_preaction import EnterprisePreactionOwner
        from enterprise_proxy_preaction_review import review
        from enterprise_proxy_preaction_binding import publish,require
        from enterprise_proxy_guarded_publication import GuardedEnterpriseProxyPublisher
        from ai_runtime import provider_pair
        from copy import deepcopy
        require(type(owner) is EnterprisePreactionOwner and callable(read_context),"deployment owner required")
        require(publication_guard is None or type(publication_guard) is GuardedEnterpriseProxyPublisher,"invalid publication guard")
        require(type(timeout_seconds) is int and 1<=timeout_seconds<=60,"invalid timeout")
        a,c=provider_pair({"analyst":analyst_provider,"critic":critic_provider},(core_port,evidence_port))
        receipt=deepcopy(receipt)
        owner.read_for_review(receipt)
        target=receipt["observation"]["target_id"]
        with closing(self.clock.connect()) as db,db:
            db.execute("BEGIN IMMEDIATE")
            require(db.execute("SELECT COUNT(*) FROM ai_enterprise_preaction_attempts").fetchone()[0]<MAX_RECORDS,
                    "enterprise preaction attempt ledger full")
            require(db.execute("SELECT 1 FROM ai_enterprise_preaction_attempts WHERE target_id=?",(target,)).fetchone() is None,
                    "previous attempt requires reconciliation")
            db.execute("INSERT INTO ai_enterprise_preaction_attempts VALUES(?,?)",(target,receipt["observation_sha256"]))
        bundle=review(owner,receipt,a,c,timeout_seconds=timeout_seconds)
        if publication_guard is None:
            binding=publish(owner,receipt,bundle,core_port,token,evidence_port,read_context)
        else:
            binding=publication_guard.publish(owner,receipt,bundle,core_port,token,evidence_port,read_context)
        run_id=binding["run_id"]
        rid="EPAI-"+digest([run_id,binding["review_sha256"]])[:32]
        record={"classification":"SYNTHETIC_ENTERPRISE_PROXY_PREACTION_LEDGER","review_id":rid,
                "run_id":run_id,"observation":receipt,"bundle":bundle,"binding":binding}
        row=(rid,run_id,target,json.dumps(record,sort_keys=True,separators=(",",":"),allow_nan=False),digest(record))
        # Historical persistence may complete after the lease. It never renews it.
        result=self._enterprise_preaction_row(row,read_context,run_id)
        if publication_guard is not None:
            publication_guard.verify_committed(result,read_context)
        with closing(self.clock.connect()) as db,db:
            db.execute("BEGIN IMMEDIATE")
            require(db.execute("SELECT COUNT(*) FROM ai_enterprise_preaction_reviews").fetchone()[0]<MAX_RECORDS,
                    "enterprise preaction review ledger full")
            db.execute("INSERT INTO ai_enterprise_preaction_reviews VALUES(?,?,?,?,?)",row)
        return result

    @staticmethod
    def enterprise_preaction_snapshot(clock,read_context,run_id,review_id=None):
        """Existing historical record only; no provider, owner, or database writes."""
        if (type(clock) is not EnterpriseClock or not callable(read_context)
                or not isinstance(run_id,str) or not re.fullmatch(r"RUN-[A-F0-9]{16}",run_id)
                or (review_id is not None and (not isinstance(review_id,str)
                    or not re.fullmatch(r"EPAI-[a-f0-9]{32}",review_id)))):
            raise ValueError("invalid enterprise preaction scope")
        with closing(clock.connect()) as db:
            db.execute("PRAGMA query_only=ON")
            if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='ai_enterprise_preaction_reviews'").fetchone() is None:
                raise KeyError("enterprise preaction unavailable")
            row=db.execute("SELECT review_id,run_id,target_id,payload,payload_hash FROM ai_enterprise_preaction_reviews WHERE run_id=?",(run_id,)).fetchone()
            if row is None or (review_id is not None and row[0]!=review_id):
                raise KeyError("enterprise preaction unavailable")
            attempt=db.execute("SELECT observation_sha256 FROM ai_enterprise_preaction_attempts WHERE target_id=?",(row[2],)).fetchone()
        result=InvocationLedger._enterprise_preaction_row(row,read_context,run_id)
        if attempt is None or attempt[0]!=result["binding"]["observation_sha256"]:
            raise ValueError("missing durable preaction attempt")
        return {"classification":"SYNTHETIC_GAMMA_ENTERPRISE_PREACTION_READBACK",
                "inference_performed":False,**result}

    @staticmethod
    def _redis_review_row(row,read_context,run_id):
        from novashop_redis_review import validate_redis_review
        stored_run,rid,raw,sha=row
        record=json.loads(raw)
        if (stored_run!=run_id or set(record)!={"classification","review_id","run_id","preflight","candidate","assessment","review_completed_at"}
            or record["classification"]!="NOVASHOP_E34_RETAINED_ADVISORY_LEDGER"
            or record["run_id"]!=run_id or record["review_id"]!=rid
            or rid!="NRI-"+digest([run_id,record["candidate"]["candidate_sha256"]])[:32] or digest(record)!=sha):
            raise ValueError("invalid Redis ledger identity")
        p,c=record["preflight"],record["candidate"]
        context=read_context(run_id)
        if c["run_id"]!=run_id or digest(context)!=c["context_sha256"] or context["evidence"]!=c["evidence"]:
            raise ValueError("canonical Redis context changed")
        out=validate_redis_review(p,c,record["assessment"])
        completed=record["review_completed_at"]
        if type(completed) not in (int,float) or not math.isfinite(completed) or not 0<=completed-p["freshness_checked_at"]<=120:
            raise ValueError("invalid retained model completion time")
        return {"review_id":rid,"receipt_sha256":sha,"assessment":out,"review_completed_at":completed,"receipt_persisted":True,
                "live_freshness_attested":False,"action_authorized":False,"production_authorized":False,
                "operational_decision":"DENY"}

    def execute_novashop_redis(self,preflight,candidate,read_context,ports,model_manifests):
        """Trusted LAB owner only. Reserve once before inference; no automatic retry."""
        from copy import deepcopy
        from novashop_admission_contract import prepare_candidate
        from novashop_redis_review import review_redis
        p,c=deepcopy(preflight),deepcopy(candidate)
        rid=c["run_id"]
        if not callable(read_context) or not re.fullmatch(r"RUN-[A-F0-9]{16}",rid):
            raise ValueError("invalid Redis review owner")
        # A completed receipt may be reread even after its original window expired.
        with closing(self.clock.connect()) as db,db:
            db.execute("BEGIN IMMEDIATE")
            row=db.execute("SELECT run_id,review_id,payload,payload_hash FROM ai_novashop_redis_reviews WHERE run_id=?",(rid,)).fetchone()
            if row is not None:
                saved=json.loads(row[2])
                if saved["preflight"]!=p or saved["candidate"]!=c: raise ValueError("foreign Redis replay")
                return self._redis_review_row(row,read_context,rid)
            if prepare_candidate(p,c["target"])!=c or digest(read_context(rid))!=c["context_sha256"]:
                raise ValueError("unverified fresh Redis candidate")
            if db.execute("SELECT COUNT(*) FROM ai_novashop_redis_attempts").fetchone()[0]>=MAX_RECORDS:
                raise ValueError("Redis ledger capacity reached")
            target_key=digest([c["target"]["service_id"],c["target"]["service_version"]])
            if db.execute("SELECT 1 FROM ai_novashop_redis_attempts WHERE run_id=? OR target_key=?",(rid,target_key)).fetchone():
                raise ValueError("previous Redis attempt requires reconciliation")
            db.execute("INSERT INTO ai_novashop_redis_attempts VALUES(?,?,?)",(rid,target_key,c["candidate_sha256"]))
        import time
        out=review_redis(p,c,ports,model_manifests)
        completed=time.time()
        record={"classification":"NOVASHOP_E34_RETAINED_ADVISORY_LEDGER","review_id":"NRI-"+digest([rid,c["candidate_sha256"]])[:32],
                "run_id":rid,"preflight":p,"candidate":c,"assessment":out,"review_completed_at":completed}
        row=(rid,record["review_id"],json.dumps(record,sort_keys=True,separators=(",",":"),allow_nan=False),digest(record))
        result=self._redis_review_row(row,read_context,rid)
        with closing(self.clock.connect()) as db,db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("INSERT INTO ai_novashop_redis_reviews VALUES(?,?,?,?)",row)
        return result

    def read_novashop_redis(self,review_id,read_context,run_id):
        if not re.fullmatch(r"NRI-[a-f0-9]{32}",review_id):
            raise ValueError("invalid Redis review ID")
        with closing(self.clock.connect()) as db:
            row=db.execute("SELECT run_id,review_id,payload,payload_hash FROM ai_novashop_redis_reviews WHERE review_id=?",(review_id,)).fetchone()
        if row is None: raise KeyError("Redis advisory unavailable")
        return self._redis_review_row(row,read_context,run_id)

    @staticmethod
    def _novashop_row(row,read_case,run_id,providers):
        from novashop_ai_review import validate_assessment
        rid,stored_run,raw,sha=row
        record=json.loads(raw)
        case=read_case(run_id)
        if (type(record) is not dict or set(record)!={"classification","review_id","run_id","review_key","assessment"}
            or record["classification"]!="SYNTHETIC_NOVASHOP_ARCHIVE_LEDGER"
            or record["review_id"]!=rid or not re.fullmatch(r"NAI-[a-f0-9]{32}",rid)
            or stored_run!=run_id or record["run_id"]!=run_id or case["run"]["run_id"]!=run_id
            or digest(record)!=sha):
            raise ValueError("invalid NovaShop ledger binding")
        out=validate_assessment(case,record["assessment"],providers)
        version=out["invocations"][0]["prompt_version"]
        if record["review_key"]!=digest([digest(case),digest(providers),version]):
            raise ValueError("invalid NovaShop ledger prompt binding")
        return {"review_id":rid,"receipt_sha256":sha,"assessment":out,"receipt_persisted":True,
                "live_freshness_attested":False,"action_authorized":False,
                "operational_decision":"DENY","production_authorized":False}

    def execute_novashop(self,read_case,run_id,analyst_provider,critic_provider,*,timeout_seconds=120):
        """Internal readback owner only. Reserve once; replay never invokes models."""
        from novashop_ai_review import candidate,review,PROMPT_VERSION
        from ai_runtime import provider_pair
        import fcntl,os,stat
        providers=list(provider_pair({"analyst":analyst_provider,"critic":critic_provider}))
        if not isinstance(run_id,str) or not re.fullmatch(r"RUN-[A-F0-9]{16}",run_id) or not callable(read_case):
            raise ValueError("invalid NovaShop run owner")
        case=read_case(run_id)
        if case["run"]["run_id"]!=run_id: raise ValueError("foreign NovaShop run")
        candidate(case)
        key=digest([digest(case),digest(providers),PROMPT_VERSION])
        fd=os.open(self.clock.path.parent/"novashop-review.lock",os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW|os.O_NONBLOCK,0o600)
        try:
            info=os.fstat(fd)
            if not stat.S_ISREG(info.st_mode) or info.st_uid!=os.getuid() or info.st_mode&0o077 or info.st_nlink!=1:
                raise ValueError("unsafe NovaShop review lock")
            fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
            with closing(self.clock.connect()) as db,db:
                row=db.execute("SELECT review_id,run_id,payload,payload_hash FROM ai_novashop_reviews WHERE run_id=?",(run_id,)).fetchone()
                if row is not None: return self._novashop_row(row,read_case,run_id,providers)
                db.execute("BEGIN IMMEDIATE")
                if db.execute("SELECT COUNT(*) FROM ai_novashop_attempts").fetchone()[0]>=MAX_RECORDS:
                    raise ValueError("NovaShop ledger capacity reached")
                if db.execute("SELECT 1 FROM ai_novashop_attempts WHERE run_id=?",(run_id,)).fetchone() is not None:
                    raise ValueError("previous NovaShop attempt requires reconciliation")
                db.execute("INSERT INTO ai_novashop_attempts VALUES(?,?)",(run_id,key))
            if read_case(run_id)!=case: raise ValueError("NovaShop readback changed before inference")
            out=review(case,*providers,timeout=timeout_seconds)
            record={"classification":"SYNTHETIC_NOVASHOP_ARCHIVE_LEDGER","review_id":"NAI-"+uuid.uuid4().hex,
                    "run_id":run_id,"review_key":key,"assessment":out}
            row=(record["review_id"],run_id,json.dumps(record,sort_keys=True,separators=(",",":"),allow_nan=False),digest(record))
            result=self._novashop_row(row,read_case,run_id,providers)
            with closing(self.clock.connect()) as db,db:
                db.execute("BEGIN IMMEDIATE")
                db.execute("INSERT INTO ai_novashop_reviews VALUES(?,?,?,?)",row)
            return result
        finally: os.close(fd)

    def read_novashop(self,review_id,read_case,run_id,analyst_provider,critic_provider):
        from ai_runtime import provider_pair
        providers=list(provider_pair({"analyst":analyst_provider,"critic":critic_provider}))
        if not isinstance(review_id,str) or not re.fullmatch(r"NAI-[a-f0-9]{32}",review_id):
            raise ValueError("invalid NovaShop review id")
        with closing(self.clock.connect()) as db:
            row=db.execute("SELECT review_id,run_id,payload,payload_hash FROM ai_novashop_reviews WHERE review_id=?",(review_id,)).fetchone()
        if row is None: raise KeyError("NovaShop review unavailable")
        return self._novashop_row(row,read_case,run_id,providers)

    def _store(self,record,decision=None,*,bind_evidence=False):
        validate_record(record)
        with closing(self.clock.connect()) as db,db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT COUNT(*) FROM ai_invocation_reviews").fetchone()[0]>=MAX_RECORDS:
                raise ValueError("ledger capacity reached")
            if bind_evidence:
                # The invocation receipt is the trust boundary, not a signature
                # against replacement of the entire SQLite database.
                owners, _ = _scenario_evidence(db, record["run_ids"])
                record["evidence_provenance"] = dict(
                    version=1, owner_runs=sorted(owners),
                    observed_sha256=digest(decision["observed_evidence"]))
                validate_record(record)
                decision["receipt_sha256"] = digest(record)
            raw=json.dumps(record,sort_keys=True,separators=(",",":"),allow_nan=False)
            db.execute("INSERT INTO ai_invocation_reviews(review_id,payload,payload_hash) VALUES(?,?,?)",
                       (record["review_id"],raw,digest(record)))
            if decision is not None:
                db.execute("INSERT INTO ai_decision_handoffs VALUES(?,?,?)",(record["review_id"],json.dumps(decision,sort_keys=True,separators=(",",":"),allow_nan=False),digest(decision)))
    def execute(self,history,analyst_provider,critic_provider,*,timeout_seconds=10):
        return self._execute(history,lambda:review(history,analyst_provider,critic_provider,timeout_seconds=timeout_seconds))
    def execute_rag(self,history,analyst_provider,critic_provider,*,timeout_seconds=10,include_sre=False,router=None):
        from rag_model_advisory import review_with_rag
        if type(include_sre) is not bool:raise ValueError("invalid SRE mode")
        captured=[]
        options={"include_sre":True} if include_sre else {}
        if router is not None:options["router"]=router
        return self._execute(history,lambda:review_with_rag(history,self.clock,analyst_provider,critic_provider,timeout_seconds=timeout_seconds,context_sink=captured.append,**options),rag_context=captured)
    def _execute(self,history,perform,*,rag_context=None):
        baseline=assess(history)
        # No model call if the ledger is already full. Concurrent saturation
        # can still cause a post-call persistence failure: return no success.
        with closing(self.clock.connect()) as db:
            if db.execute("SELECT COUNT(*) FROM ai_invocation_reviews").fetchone()[0]>=MAX_RECORDS:
                raise ValueError("ledger capacity reached")
        out=perform()
        if out["production_authorized"] is not False or out["operational_decision"]!="DENY":raise ValueError("unsafe review")
        record={"classification":"SYNTHETIC_AI_INVOCATION_LEDGER_E23","review_id":"AI-"+uuid.uuid4().hex,
                "recorded_at":datetime.now(timezone.utc).isoformat(),"run_ids":sorted(baseline["analyst"]["run_ids"]),
                "correlation_sha256":baseline["analyst"]["correlation_sha256"],"context_sha256":out["context_sha256"],
                "state":out["state"],"invocations":out["invocations"],"production_authorized":False,"operational_decision":"DENY"}
        decision=decision_projection(record,out,baseline["analyst"]["hypotheses"])
        if rag_context is not None:
            if len(rag_context)!=1:raise ValueError("missing exact RAG context")
            decision['learned_references']=project_learned_references(record,out,rag_context[0],decision)
            sre=project_sre_references(record,out,rag_context[0],decision)
            if sre:decision['sre_references']=sre
        self._store(record,decision,bind_evidence=True)
        return {"review_id":record["review_id"],"receipt_sha256":digest(record),"assessment":out}
    def read(self,review_id):
        with closing(self.clock.connect()) as db:
            return self._read_receipt(db, review_id)

    @staticmethod
    def _read_receipt(db, review_id):
        if not isinstance(review_id,str) or not re.fullmatch(r"AI-[a-f0-9]{32}",review_id):raise ValueError("invalid review id")
        row=db.execute("SELECT payload,payload_hash FROM ai_invocation_reviews WHERE review_id=?",(review_id,)).fetchone()
        if row is None:raise KeyError("review unavailable")
        record=json.loads(row[0])
        if record["review_id"]!=review_id or digest(record)!=row[1]:raise ValueError("corrupt invocation receipt")
        validate_record(record)
        return {"record":record,"receipt_sha256":row[1]}
    def read_decision(self,review_id):
        """Read only; older reviews without a handoff fail closed. No inferred approval."""
        with closing(self.clock.connect()) as db:
            db.execute("BEGIN")
            receipt=self._read_receipt(db, review_id)
            row=db.execute("SELECT payload,payload_hash FROM ai_decision_handoffs WHERE review_id=?",(review_id,)).fetchone()
            if row is None:raise KeyError("decision handoff unavailable")
            decision=json.loads(row[0])
            record=receipt["record"]
            if (digest(decision)!=row[1] or decision.get("classification")!="SYNTHETIC_AI_DECISION_HANDOFF"
                    or decision.get("review_id")!=review_id or decision.get("receipt_sha256")!=receipt["receipt_sha256"]
                    or decision.get("run_ids")!=record["run_ids"] or decision.get("context_sha256")!=record["context_sha256"]
                    or decision.get("state")!=record["state"] or decision.get("action_authorized") is not False
                    or decision.get("production_authorized") is not False or decision.get("operational_decision")!="DENY"):
                raise ValueError("corrupt decision handoff")
            validate_stored_advisory(db, record, decision)
        return {"decision":decision,"decision_sha256":row[1]}


    def _modeled_row(self,row,projection):
        review_id,key,tick,lookback,raw,sha=row
        record=json.loads(raw)
        if (digest(record)!=sha or record["review_id"]!=review_id
                or key!=digest([projection["projection_sha256"],record["provider_pair_sha256"],record.get("prompt_version","E30_V1")])
                or (tick,lookback)!=(projection["through_tick"],projection["lookback_ticks"])):
            raise ValueError("corrupt modeled receipt")
        validate_modeled_record(record,projection)
        return {**record["assessment"],"review_id":review_id,"receipt_sha256":sha}

    def execute_modeled(self,projection,analyst_provider,critic_provider,*,timeout_seconds=10):
        from enterprise_observation_correlation import review_modeled_projection,modeled_review_context
        from ai_runtime import provider_pair
        a,c=provider_pair({"analyst":analyst_provider,"critic":critic_provider})
        modeled_review_context(projection)
        pair_hash=digest([a,c])
        key=digest([projection["projection_sha256"],pair_hash,MODELED_PROMPT_VERSION])
        # Dedicated nonblocking process lock, not a long SQLite transaction.
        # A process crash before receipt commit may repeat inference on explicit retry.
        import fcntl,os,stat
        fd=os.open(self.clock.path.parent/"modeled-review.lock",os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW|os.O_NONBLOCK,0o600)
        try:
            info=os.fstat(fd)
            if not stat.S_ISREG(info.st_mode) or info.st_uid!=os.getuid() or info.st_mode&0o077 or info.st_nlink!=1:
                raise ValueError("unsafe modeled review lock")
            fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
            with closing(self.clock.connect()) as db:
                row=db.execute("SELECT review_id,review_key,through_tick,lookback_ticks,payload,payload_hash FROM ai_modeled_reviews WHERE review_key=?",(key,)).fetchone()
                if row is not None:return self._modeled_row(row,projection)
                if db.execute("SELECT COUNT(*) FROM ai_modeled_reviews").fetchone()[0]>=MAX_RECORDS:
                    raise ValueError("modeled ledger capacity reached")
            out=review_modeled_projection(projection,a,c,timeout_seconds=timeout_seconds)
            out["receipt_persisted"]=True
            record={"classification":"SYNTHETIC_MODELED_AI_LEDGER","review_id":"MAI-"+uuid.uuid4().hex,
                "recorded_at":datetime.now(timezone.utc).isoformat(),"provider_pair_sha256":pair_hash,"prompt_version":MODELED_PROMPT_VERSION,"assessment":out}
            validate_modeled_record(record,projection)
            raw=json.dumps(record,sort_keys=True,separators=(",",":"),allow_nan=False)
            sha=digest(record)
            with closing(self.clock.connect()) as db,db:
                db.execute("BEGIN IMMEDIATE")
                if db.execute("SELECT COUNT(*) FROM ai_modeled_reviews").fetchone()[0]>=MAX_RECORDS:
                    raise ValueError("modeled ledger capacity reached")
                db.execute("INSERT INTO ai_modeled_reviews VALUES(?,?,?,?,?,?)",(record["review_id"],key,projection["through_tick"],projection["lookback_ticks"],raw,sha))
                row=db.execute("SELECT review_id,review_key,through_tick,lookback_ticks,payload,payload_hash FROM ai_modeled_reviews WHERE review_id=?",(record["review_id"],)).fetchone()
                return self._modeled_row(row,projection)
        finally:os.close(fd)

    def read_modeled(self,review_id,projection_loader):
        if not isinstance(review_id,str) or not re.fullmatch(r"MAI-[a-f0-9]{32}",review_id):
            raise ValueError("invalid modeled review id")
        with closing(self.clock.connect()) as db:
            row=db.execute("SELECT review_id,review_key,through_tick,lookback_ticks,payload,payload_hash FROM ai_modeled_reviews WHERE review_id=?",(review_id,)).fetchone()
        if row is None:raise KeyError("modeled review unavailable")
        return self._modeled_row(row,projection_loader(through_tick=row[2],lookback_ticks=row[3]))

    def summary(self,review_ids):
        if not isinstance(review_ids,list) or not 1<=len(review_ids)<=100 or len(set(review_ids))!=len(review_ids):
            raise ValueError("bounded distinct review IDs required")
        records=[self.read(i)["record"] for i in review_ids]
        calls=[x for r in records for c in r["invocations"] for x in (c.get("dgx_attempt"),c) if x is not None]
        groups=[]
        for role,model,prompt in sorted({(x["role"],x["model"],x["prompt_version"]) for x in calls}):
            subset=[x for x in calls if (x["role"],x["model"],x["prompt_version"])==(role,model,prompt)]
            reported=[x for x in subset if x["usage_source"]=="provider_reported"]
            latencies=sorted(x["latency_ms"] for x in subset if x["latency_ms"] is not None)
            groups.append({"role":role,"model":model,"prompt_version":prompt,"invocations":len(subset),
                "validated":sum(x["status"]=="VALIDATED" for x in subset),"usage_reported_count":len(reported),
                "latency_p50_ms":latencies[math.ceil(.5*len(latencies))-1] if latencies else None,
                "latency_p95_ms":latencies[math.ceil(.95*len(latencies))-1] if latencies else None,
                "reported_partial_total_tokens":sum(x["total_tokens"] for x in reported) if reported else None,
                **{k:sum(x[k] for x in reported) if len(reported)==len(subset) else None for k in TOKENS},
                "cost":None,"ttft_ms":None})
        return {"classification":"SYNTHETIC_AI_INVOCATION_AGGREGATE_E23","reviews":len(records),
                "invocations":len(calls),"groups":groups,"production_authorized":False,"operational_decision":"DENY"}

from dual_model_advisory import DGX_MODEL
