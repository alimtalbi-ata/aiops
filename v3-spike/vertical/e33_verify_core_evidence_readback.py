"""Join read-only Core/Evidence state to a checked private E33 fixture effect.

Run before any Core stage transition: the admission reader intentionally accepts
only the original CREATED/v1 Run. No post-action Evidence publication, Verify
verdict, Core transition, mutation authority or Learn is performed here.
"""
from copy import deepcopy

from e33_verify_measurement import is_hex
from evidence_retrieval import index_references
from lab_enterprise_component_proxies import digest, require

_PHASES = ("O001", "O002", "O003")


def check_context(action, proof, *, read_core, read_review, read_evidence):
    """Readers are private and independent; never trust request-provided records."""
    action, proof = deepcopy(action), deepcopy(proof)
    run_id, incident_id, target_id = (proof[k] for k in ("run_id", "incident_id", "target_id"))
    binding = action["binding"]
    require(proof.get("classification") == "V3_E33_DISPOSABLE_VERIFY_INPUT_ONLY"
            and all(proof.get(k) is False for k in ("canonical_verify", "core_written", "production_authorized"))
            and proof.get("effect_invoked_at") == action.get("effect_invoked_at")
            and digest(action) == proof.get("action_sha256")
            and is_hex(proof.get("policy_consumption_sha256"), 64)
            and proof["policy_consumption_sha256"] == action.get("policy_readback_sha256")
            and action["args"]["admission_id"] == proof["admission_id"]
            and binding["run_id"] == binding["workflow_id"] == run_id
            and binding["incident_id"] == incident_id and binding["lab_action"]["target_id"] == target_id,
            "foreign E33 effect or unqualified measurement")

    core = deepcopy(read_core(run_id))
    core_sha = digest(core)
    require(core.get("classification") == "V3_N8N_CANONICAL_MEASURED_HANDOFF_ONLY"
            and core.get("run_id") == run_id and core.get("incident_id") == incident_id
            and core.get("family") == binding["incident_type"] and core.get("mode") == "DEMO"
            and core.get("core_status") == "CREATED" and type(core.get("version")) is int and core["version"] == 1
            and core.get("synthetic") is True and core.get("production_authorized") is False
            and core.get("action_authorized") is False and core.get("execution_submitted") is False
            and core.get("operational_decision") == "DENY", "foreign or advanced Core admission")

    snap = deepcopy(read_review(run_id))
    review = snap["review"]
    require(snap.get("classification") == "V3_N8N_HISTORICAL_REVIEW_LEDGER_ONLY"
            and snap.get("run_id") == run_id and snap.get("incident_id") == incident_id
            and snap.get("record_sha256") == binding["review_receipt_sha256"] == digest(review)
            and review.get("run_id") == run_id and review.get("incident_id") == incident_id
            and review.get("family") == core["family"] and review.get("state") == "OBSERVATION_SUPPORTED"
            and review.get("core_admission_sha256") == core_sha
            and review["observation"]["observation_sha256"] == binding["observation_sha256"],
            "foreign durable review")

    joined = deepcopy(read_evidence(run_id))
    record = joined["record"]
    corpus = record["binding"]
    require(record.get("classification") == "V3_N8N_DURABLE_EVIDENCE_JOURNAL_ONLY"
            and joined.get("record_sha256") == binding["evidence_record_sha256"] == digest(record)
            and record.get("run_id") == corpus.get("run_id") == run_id
            and record.get("incident_id") == corpus.get("incident_id") == incident_id
            and record.get("review_record_sha256") == snap["record_sha256"]
            and corpus.get("classification") == "V3_N8N_GUARDED_EVIDENCE_BINDING_ONLY"
            and corpus.get("core_admission_sha256") == core_sha and corpus.get("family") == core["family"]
            and corpus.get("review_state") == "OBSERVATION_SUPPORTED"
            and corpus.get("target_id") == target_id and corpus.get("observation_sha256") == binding["observation_sha256"]
            and corpus.get("binding_sha256") == binding["context_sha256"]
            and digest({k:v for k,v in corpus.items() if k != "binding_sha256"}) == binding["context_sha256"]
            and corpus.get("persisted_evidence_count") == 4 and type(corpus.get("bindings")) is dict
            and set(corpus["bindings"]) == set(_PHASES), "foreign or incomplete guarded Evidence")
    refs = index_references([corpus["metadata"], *(corpus["bindings"][k] for k in _PHASES)]).values()
    require(read_core(run_id) == core and read_review(run_id) == snap,
            "Core or review changed during evidence readback")
    return {**proof,"core_admission_sha256":core_sha,"review_record_sha256":snap["record_sha256"],
            "evidence_record_sha256":joined["record_sha256"],"original_evidence":list(refs),
            "core_status":"CREATED","core_version":1,"post_action_evidence_published":False}


async def read_verify_context(client, *, namespace, run_id, target_id, temporal_run_id, args,
                              journal, policy_journal, clock, guard, core_port, token, evidence_port):
    """Use the original authenticated LAB readers. No exposed endpoint."""
    from ai_invocation_ledger import InvocationLedger
    from n8n_measured_handoff import read_admission
    from e33_verify_policy_readback import bind_from_journals
    from e33_verify_temporal_history import read_exact_history

    result = await read_exact_history(client, namespace=namespace, run_id=run_id,
                                      temporal_run_id=temporal_run_id, args=args)
    proof = bind_from_journals(result, journal=journal, policy_journal=policy_journal,
                               run_id=run_id, target_id=target_id, admission_id=args["admission_id"],
                               temporal_run_id=temporal_run_id)
    from n8n_guarded_evidence import N8nEvidenceReadback

    def checked(local_guard):
        return check_context(result["effect"], proof,
                             read_core=lambda rid: read_admission(core_port, token, rid),
                             read_review=lambda rid: InvocationLedger.n8n_review_snapshot(clock, rid),
                             read_evidence=lambda rid: InvocationLedger.n8n_evidence_snapshot(
                                 clock, rid, local_guard, core_port, token, evidence_port))

    if type(guard) is N8nEvidenceReadback:
        if guard.evidence_port != evidence_port:
            raise ValueError("private Evidence configuration mismatch")
        with guard.open() as local_guard:
            return checked(local_guard)
    return checked(guard)


async def persist_verified_context(client, *, connect_core, **scope):
    """Private composition: obtain checked context before opening a Core writer.

    The caller owns the trusted Temporal client, journal paths and Core
    connection factory. Never register this function as an HTTP endpoint.
    """
    from core.v3_e33_verify_receipt import persist_lab_verify_receipt
    proof = await read_verify_context(client, **scope)
    from core.main import record_e33_lab_measurement_event_on_connection
    with connect_core() as conn:
        with conn.transaction():
            receipt = persist_lab_verify_receipt(conn, proof)
            event = record_e33_lab_measurement_event_on_connection(conn, proof["run_id"])
            if event["receipt_sha256"] != receipt["receipt_sha256"]:
                raise ValueError("measurement timeline receipt mismatch")
    # Publish only after the receipt and timeline transaction has committed.
    # An ambiguous publication must never trigger another physical action.
    from e33_post_action_evidence import publish_measurement
    with connect_core() as conn:
        post_action = publish_measurement(conn, proof["run_id"],
                                         evidence_port=scope["evidence_port"], enabled=True)
    return {"receipt": receipt, "event": event, "post_action_evidence": post_action,
            "canonical_verify": False, "learn_authorized": False,
            "production_authorized": False}
