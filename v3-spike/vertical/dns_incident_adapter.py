"""Read-only DNS LAB adapter from canonical Core/Evidence to incident-adapter/v1.

The caller provides a trusted Core/context reader and trusted tenant identity.
A model may propose an identifier, never execution, Policy or HITL authority.
This code must not be used as evidence of actual runtime remediation.
"""
from dns_diagnostic import diagnose
from dns_measurement import ROOT
from enterprise_context import digest
from evidence_retrieval import index_references
from incident_adapter_contract import (
    ADVICE_CLASSIFICATION, LAB_CLASSIFICATION, SCHEMA,
    candidate_for_policy, validate_advice, validate_observation,
)


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def _reference_rows(context, diagnostic, run_id, tenant_id):
    """Use canonical independently read signal timestamps, never LLM timestamps."""
    require(tenant_id == 'synthetic-demo', 'unsupported LAB tenant')
    references = index_references(diagnostic['evidence'])
    rows = context['verified_signals']
    require(isinstance(rows, list) and 1 <= len(rows) <= 2,
            'invalid DNS evidence window')
    require(index_references(rows) == references, 'DNS evidence changed')
    evidence = []
    seen_phases = set()
    for row in rows:
        scope = row['signal']['enterprise']
        measurement = scope['dns_measurement']
        phase = measurement['phase']
        require(phase in ('baseline', 'incident') and phase not in seen_phases,
                'invalid DNS evidence phase')
        seen_phases.add(phase)
        signal = row['signal']
        require(scope['asset_id'] == ROOT and signal['source'] == 'metric:lab-dns-probe',
                'foreign DNS evidence')
        if 'tenant' in signal:
            # Existing explicit-tenant trusted reader shape; never override it.
            require(signal['tenant'] == tenant_id, 'foreign DNS tenant')
        else:
            # Actual Core ingestion stores the normalized signal without tenant
            # or severity. Reproduce its digest using the existing canonical
            # reconstruction, which only admits synthetic-demo. No ACL claim.
            from enterprise_historical_correlation import reconstruct
            original = reconstruct(signal, ROOT)
            require(original['tenant'] == tenant_id and original['synthetic'] is True,
                    'foreign canonical DNS evidence')
        evidence.append({
            'ref_id': row['evidence_id'], 'sha256': row['payload_hash'],
            'observed_at': scope['occurred_at'],
        })
    return sorted(evidence, key=lambda e: (e['observed_at'], e['ref_id']))


def observe(load_context, graph, *, run_id, tenant_id, now, max_age_seconds=300):
    """Re-read and validate canonical LAB context, then emit a bounded envelope.

    The Core/context reader is the trust anchor. Merely providing a digest
    does not authenticate a collector or a tenant.
    """
    core, context = load_context(run_id)
    diagnostic = diagnose(core, context, graph)
    require(diagnostic['run_id'] == run_id and diagnostic['asset_id'] == ROOT,
            'DNS identity mismatch')
    require(core['run']['run_id'] == run_id and
            core['run']['incident_id'] == diagnostic['incident_id'] and
            context['run_id'] == run_id and context['root'] == ROOT,
            'DNS context mismatch')
    evidence = _reference_rows(context, diagnostic, run_id, tenant_id)
    stamps = sorted(e['observed_at'] for e in evidence)
    observation = {
        'schema': SCHEMA, 'classification': LAB_CLASSIFICATION,
        'tenant_id': tenant_id, 'asset_id': ROOT, 'run_id': run_id,
        'incident_id': diagnostic['incident_id'], 'incident_type': 'DNS_SERVFAIL',
        'mode': 'DEMO', 'window_start': stamps[0], 'window_end': stamps[-1],
        'evidence': [{**e, 'tenant_id': tenant_id, 'asset_id': ROOT,
                      'run_id': run_id} for e in evidence],
        'production_authorized': False, 'action_authorized': False,
        'operational_decision': 'DENY',
    }
    observation['observation_sha256'] = digest(observation)
    validated = validate_observation(
        observation, tenant_id=tenant_id, asset_id=ROOT, run_id=run_id,
        now=now, max_age_seconds=max_age_seconds,
    )
    return validated, diagnostic, observation


def advise(observation, diagnostic, review):
    """Translate separately persisted model review, never trust its action flags.

    A positive proposal demands two distinct validated model invocations with
    exact Evidence refs. Abstention, missing model, or dissent cannot propose
    an action. This adapter does not validate provider identity attestation.
    """
    require(isinstance(review, dict) and review.get('classification') ==
            'SYNTHETIC_DNS_DUAL_MODEL_REVIEW', 'invalid DNS review')
    require(review.get('review_sha256') == digest({
        k: v for k, v in review.items() if k != 'review_sha256'
    }), 'tampered DNS review')
    require(diagnostic.get('diagnostic_sha256') == digest({
        k: v for k, v in diagnostic.items() if k != 'diagnostic_sha256'
    }), 'tampered DNS diagnostic')
    require(review.get('diagnostic_sha256') == diagnostic['diagnostic_sha256']
            and review.get('run_id') == observation.run_id
            and review.get('incident_id') == observation.incident_id,
            'stale DNS review')
    require(review.get('action_authorized') is False
            and review.get('production_authorized') is False
            and review.get('operational_decision') == 'DENY'
            and review.get('causality_established') is False,
            'DNS review claims authority')
    require(diagnostic.get('run_id') == observation.run_id
            and diagnostic.get('incident_id') == observation.incident_id
            and diagnostic.get('asset_id') == observation.asset_id,
            'DNS observation/diagnostic identity mismatch')
    refs = index_references(diagnostic['evidence'])
    require(index_references(review.get('observed_evidence')) == refs
            and {e.ref_id: e.sha256 for e in observation.evidence} ==
            {key: value['payload_hash'] for key, value in refs.items()},
            'DNS Evidence does not match canonical read')
    status = review.get('state')
    require(status in ('UNKNOWN', 'DISPUTED', 'CANDIDATE_ONLY'),
            'unknown DNS review state')
    positive = status == 'CANDIDATE_ONLY'
    if positive:
        require(diagnostic['state'] == 'CANDIDATE_ONLY'
                and diagnostic['candidate']['resolution_candidate'] ==
                'RESET_LAB_DNS_FIXTURE', 'unknown DNS candidate')
        invocations = review.get('invocations')
        require(isinstance(invocations, list) and len(invocations) == 2,
                'missing dual-model proof')
        require([i.get('role') for i in invocations] == ['ANALYST', 'CRITIC']
                and all(i.get('status') == 'VALIDATED' and
                        type(i.get('request_count')) is int and i['request_count'] == 1 and
                        type(i.get('retry_count')) is int and i['retry_count'] == 0
                        for i in invocations)
                and all(type(i.get('model')) is str and i['model'] for i in invocations)
                and invocations[0]['model'] != invocations[1]['model'],
                'unverified dual-model review')
        for field, verdict in (('analyst', 'SELECT_CANDIDATE'),
                               ('critic', 'AGREE_CANDIDATE')):
            item = review.get(field)
            require(isinstance(item, dict) and item.get('candidate_id') == 'C001'
                    and item.get('verdict') == verdict
                    and item.get('evidence_ids') == sorted(refs),
                    'model selection lacks canonical Evidence')
    advice = {
        'schema': SCHEMA, 'classification': ADVICE_CLASSIFICATION,
        'observation_sha256': observation.observation_sha256,
        'state': status,
        'hypothesis': diagnostic['candidate']['hypothesis'] if positive else None,
        'resolution_candidate': 'RESET_LAB_DNS_FIXTURE' if positive else None,
        'evidence_refs': sorted(refs),
        'production_authorized': False, 'action_authorized': False,
        'operational_decision': 'DENY',
    }
    advice['advice_sha256'] = digest(advice)
    checked = validate_advice(advice, observation)
    return checked, candidate_for_policy(observation, checked)

def bind_live_review(first, first_diag, review, load_context, graph, *,
                     run_id, tenant_id, now, max_age_seconds=300):
    """Bind the completed advisory review to a fresh canonical read.

    This is an in-process readback of live Core/Evidence, not a persisted
    model-review ledger or an admission grant.
    """
    second, second_diag, wire = observe(
        load_context, graph, run_id=run_id, tenant_id=tenant_id,
        now=now, max_age_seconds=max_age_seconds,
    )
    require(first == second and first_diag == second_diag,
            'DNS observation or diagnostic changed during model review')
    advice, handoff = advise(second, second_diag, review)
    require(handoff['action_authorized'] is False
            and handoff['production_authorized'] is False
            and handoff['operational_decision'] == 'DENY'
            and handoff['worker_submission'] is None,
            'unexpected DNS authority')
    return {'observation': wire, 'handoff': handoff,
            'advice_sha256': advice.advice_sha256,
            'review_persistence_attested': False}


def readback_policy_candidate(load_context, load_review, graph, *,
                              run_id, tenant_id, now, max_age_seconds=300):
    """Double readback before an unprivileged Policy candidate handoff.

    Both sources MUST be trusted persistently-scoped readers supplied by C.
    A matching digest is not provenance or an atomic transaction. This helper
    has no Worker access; C must recheck inside its own atomic admission.
    """
    from copy import deepcopy
    first, first_diag, _ = observe(
        load_context, graph, run_id=run_id, tenant_id=tenant_id,
        now=now, max_age_seconds=max_age_seconds,
    )
    review_first = deepcopy(load_review(run_id))
    second, second_diag, _ = observe(
        load_context, graph, run_id=run_id, tenant_id=tenant_id,
        now=now, max_age_seconds=max_age_seconds,
    )
    review_second = deepcopy(load_review(run_id))
    require(
        first.observation_sha256 == second.observation_sha256
        and first_diag['diagnostic_sha256'] == second_diag['diagnostic_sha256']
        and review_first == review_second,
        'DNS evidence or model review changed during readback',
    )
    advice, candidate = advise(second, second_diag, review_second)
    require(candidate['action_authorized'] is False
            and candidate['production_authorized'] is False
            and candidate['operational_decision'] == 'DENY'
            and candidate['worker_submission'] is None,
            'unexpected Policy handoff authority')
    return advice, candidate
