"""Offline LAB validation only; caller must independently verify canonical Evidence."""
from incident_adapter_contract import validate_observation, ContractError
from sre_vmware_crosswalk import crosswalk

def validate_lab(raw, *, tenant_id, asset_id, run_id, now, expected_incident):
    crosswalk(expected_incident)
    if tenant_id != "synthetic-demo":
        raise ContractError("unsupported LAB tenant")
    observation = validate_observation(raw, tenant_id=tenant_id,
        asset_id=asset_id, run_id=run_id, now=now)
    if observation.incident_type != expected_incident:
        raise ContractError("incident mismatch")
    return observation


def bind_context(raw, load_context, *, tenant_id, asset_id, run_id, now, expected_incident):
    """Trusted reader supplied by caller; no collector authentication claim."""
    from evidence_retrieval import retrieve
    observation = validate_lab(raw, tenant_id=tenant_id, asset_id=asset_id,
        run_id=run_id, now=now, expected_incident=expected_incident)
    core, context = load_context(run_id)
    if (context.get("root") != asset_id or context.get("run_id") != run_id
            or core["run"]["incident_id"] != observation.incident_id):
        raise ContractError("canonical context mismatch")
    result = retrieve(core, context, topic="evidence", limit=20)
    expected = {e.ref_id: e.sha256 for e in observation.evidence}
    actual = {e["evidence_id"]: e["payload_hash"] for e in result["matches"]}
    if result["truncated"] or expected != actual:
        raise ContractError("canonical Evidence mismatch")
    from evidence_retrieval import index_references
    rows = context.get("verified_signals")
    if index_references(rows) != index_references(context["evidence"]):
        raise ContractError("verified signal references mismatch")
    stamps = {e.ref_id: e.observed_at for e in observation.evidence}
    for row in rows:
        scope = row["signal"]["enterprise"]
        if scope.get("asset_id") != asset_id or scope.get("occurred_at") != stamps[row["evidence_id"]]:
            raise ContractError("verified signal scope or timestamp mismatch")
    return observation


def bind_lab_services(raw, *, core_port, token, twin_port, evidence_port,
                      asset_id, run_id, now, expected_incident):
    """Read-only loopback LAB integration; no tenant ACL or collector attestation."""
    from lab_context import dynamic_context
    def load_context(requested_run):
        return dynamic_context(core_port, token, requested_run, twin_port,
                               evidence_port, asset_id, include_signals=True)
    return bind_context(raw, load_context, tenant_id="synthetic-demo",
                        asset_id=asset_id, run_id=run_id, now=now,
                        expected_incident=expected_incident)


def validate_modeled_signal(signal, expected_incident):
    """Validate modeled data only; never promote it to measured Evidence."""
    from enterprise_datacenter_scenarios import validate_metadata
    mapping = crosswalk(expected_incident)
    try:
        scope = signal["enterprise"]
        meta = scope["scenario"]
        if (signal["tenant"] != "synthetic-demo" or signal["synthetic"] is not True
                or meta["scenario_id"] != expected_incident
                or meta["metric"] != mapping["signal"]):
            raise ContractError("modeled incident mismatch")
        validate_metadata(meta, signal["kind"], scope)
    except (KeyError, TypeError, ValueError) as exc:
        raise ContractError("unsupported or inconsistent modeled signal") from exc
    return {"classification": "MODEL_GENERATED", "measurement_performed": False,
            "action_authorized": False, "production_authorized": False,
            "operational_decision": "DENY"}


def validate_normalized_modeled_signal(signal, expected_incident):
    """For server-read normalized signals only; not a measured incident validator."""
    from enterprise_datacenter_scenarios import SOURCE
    try:
        kind, source = signal["source"].split(":", 1)
        if (source != SOURCE or kind not in ("metric", "log", "event")
                or signal["resource"] != signal["enterprise"]["asset_id"]
                or "observation" in signal):
            raise ContractError("invalid modeled signal source or scope")
        return validate_modeled_signal({
            "kind": kind, "tenant": signal["tenant"], "synthetic": True,
            "enterprise": signal["enterprise"]}, expected_incident)
    except (KeyError, TypeError, ValueError, AttributeError) as exc:
        raise ContractError("invalid normalized modeled signal") from exc


def bind_modeled_context(raw, load_context, *, tenant_id, asset_id, run_id, now, expected_incident):
    """Separate modeled-only path; no measured RCA or operational handoff."""
    core, context = load_context(run_id)
    observation = bind_context(raw, lambda _: (core, context),
        tenant_id=tenant_id, asset_id=asset_id, run_id=run_id,
        now=now, expected_incident=expected_incident)
    for row in context["verified_signals"]:
        validate_normalized_modeled_signal(row["signal"], expected_incident)
    return {"classification": "MODEL_GENERATED", "measurement_performed": False,
            "observation_sha256": observation.observation_sha256,
            "incident_type": observation.incident_type,
            "action_authorized": False, "production_authorized": False,
            "operational_decision": "DENY"}


def review_modeled_context(raw, load_context, *, tenant_id, asset_id, run_id, now, expected_incident):
    """Offline deterministic review, not independent LLM or measured RCA."""
    from analyst_critic import analyze, critique
    core, context = load_context(run_id)
    modeled = bind_modeled_context(raw, lambda _: (core, context),
        tenant_id=tenant_id, asset_id=asset_id, run_id=run_id,
        now=now, expected_incident=expected_incident)
    analysis = analyze(context)
    review = critique(analysis, context)
    return {**modeled, "analyst": analysis, "critic": review,
            "independent_review_performed": False, "causality_established": False,
            "state": "UNKNOWN", "resolution_candidate": None, "worker_submission": None}
