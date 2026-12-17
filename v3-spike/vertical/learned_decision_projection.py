"""Persist only verified historical Learn references considered by each model.
No raw prompt, excerpt, causal claim, observed Evidence, or action authority.
"""
import re
from enterprise_context import digest

VERDICTS = {'APPLICABLE_CHECK', 'NOT_APPLICABLE', 'UNCERTAIN'}
FIELDS = {'citation_id', 'reference_id', 'run_id', 'resource', 'sha256',
          'version', 'observed_evidence', 'model_reviews'}


def require(ok):
    if not ok:
        raise ValueError('unverified learned decision reference')


def validate_learned_projection(decision):
    # Old handoffs intentionally remain readable without inferred history.
    if 'learned_references' not in decision:
        return
    refs = decision['learned_references']
    require(type(refs) is list and len(refs) <= 6)
    seen = set()
    for ref in refs:
        require(type(ref) is dict and set(ref) == FIELDS)
        cid, ident, sha = (ref[k] for k in ('citation_id', 'reference_id', 'sha256'))
        require(all(isinstance(x, str) for x in (cid, ident, sha, ref['run_id'], ref['resource'])))
        require(re.fullmatch(r'LEARN-[a-f0-9]{64}', ident) and re.fullmatch(r'[a-f0-9]{64}', sha)
                and re.fullmatch(r'RUN-[A-F0-9]{16}', ref['run_id'])
                and ref['run_id'] not in decision['run_ids']
                and re.fullmatch(r'NODE-[A-Z0-9-]{1,120}', ref['resource'])
                and cid == 'REF-' + digest({'learned_case': ident, 'sha256': sha, 'resource': ref['resource']})
                and cid not in seen and ref['observed_evidence'] is False
                and type(ref['version']) is int and ref['version'] == 1)
        seen.add(cid)
        reviews = ref['model_reviews']
        require(type(reviews) is dict and bool(reviews) and set(reviews) <= {'ANALYST', 'CRITIC'})
        for role in ('ANALYST', 'CRITIC'):
            output = decision[role.lower()]
            applicable = output is not None and cid in output['reference_ids']
            if role in reviews:
                require(output is not None and output['candidate_id'] is not None
                        and reviews[role] in VERDICTS
                        and applicable == (reviews[role] == 'APPLICABLE_CHECK'))
            else:
                require(not applicable)


def project_learned_references(record, assessment, context, decision):
    require(digest(context) == record['context_sha256'] == assessment['context_sha256']
            and context['production_authorized'] is False)
    reviews = assessment['reference_reviews']
    require(type(reviews) is dict and set(reviews) <= {'ANALYST', 'CRITIC'})
    learned = {}
    for role in ('ANALYST', 'CRITIC'):
        output = decision[role.lower()]
        if output is None:
            require(role not in reviews)
            continue
        verdicts = reviews[role]
        require(type(verdicts) is dict)
        if output['candidate_id'] is None:
            require(not verdicts and not output['reference_ids'])
            continue
        candidates = [c for c in context['candidates'] if c['candidate_id'] == output['candidate_id']]
        require(len(candidates) == 1)
        raw = candidates[0]['reference_context']
        refs = {r['citation_id']: r for r in raw}
        require(len(refs) == len(raw) and set(verdicts) == set(refs)
                and all(v in VERDICTS for v in verdicts.values())
                and set(output['reference_ids']) == {k for k, v in verdicts.items() if v == 'APPLICABLE_CHECK'})
        for cid, ref in refs.items():
            if not ref['reference_id'].startswith('LEARN-'):
                continue
            item = {k: ref[k] for k in FIELDS - {'model_reviews'}}
            if cid not in learned:
                learned[cid] = {**item, 'model_reviews': {}}
            require({k: learned[cid][k] for k in item} == item)
            learned[cid]['model_reviews'][role] = verdicts[cid]
    result = [learned[k] for k in sorted(learned)]
    validate_learned_projection({**decision, 'learned_references': result})
    return result


def verify_capacity_handoff(receipt, handoff, learned_context):
    """Match the single-candidate Capacity retrieval to the persisted advisory."""
    record, decision = receipt['record'], handoff['decision']
    require(digest(record) == receipt['receipt_sha256'] == decision['receipt_sha256']
            and digest(decision) == handoff['decision_sha256'])
    require(all(record[k] == decision[k] for k in ('review_id', 'state', 'context_sha256', 'run_ids'))
            and decision['context_sha256'] == learned_context['context_sha256'])
    require(record['production_authorized'] is decision['production_authorized'] is False
            and decision['action_authorized'] is False
            and decision['operational_decision'] == record['operational_decision'] == 'DENY')
    validate_learned_projection(decision)
    refs = learned_context['references']
    by_id = {r['citation_id']: r for r in refs}
    require(len(by_id) == len(refs))
    current = set(decision['run_ids'])
    observed = decision['observed_evidence']
    require(all(e['run_id'] in current for e in observed)
            and not set(by_id).intersection(e['evidence_id'] for e in observed))
    roles = learned_context['model_reviews']
    require(set(roles) <= {'ANALYST', 'CRITIC'})
    selected = set()
    for role in ('ANALYST', 'CRITIC'):
        output = decision[role.lower()]
        if output is not None and output['candidate_id'] is not None:
            require(role in roles and set(roles[role]) == set(by_id))
            selected.add(role)
        else:
            require(not roles.get(role))
    for ref in refs:
        require(ref['observed_evidence'] is False and ref['run_id'] not in current
                and type(ref['version']) is int and ref['version'] == 1)
    expected = []
    if selected:
        for cid, ref in sorted(by_id.items()):
            item = {k: ref[k] for k in FIELDS - {'model_reviews'}}
            item['model_reviews'] = {role: roles[role][cid] for role in selected}
            expected.append(item)
    require(decision.get('learned_references', []) == expected)


def verify_capacity_memory(case, ref, family, record):
    """Check durable Learn again after inference, before passing the review to Policy."""
    from datetime import datetime
    require(case['case_id'] == ref['reference_id'] and digest(case) == ref['sha256'])
    require(case['incident_type'] == family and case['scope'] == ref['resource']
            and case['source_run_id'] == ref['run_id'])
    prior = {case[k] for k in ('source_run_id', 'refresh_run_id', 'comparison_run_id')}
    require(len(prior) == 3 and not prior.intersection(record['run_ids']))
    learned = datetime.fromisoformat(case['learned_at'])
    reviewed = datetime.fromisoformat(record['recorded_at'])
    require(learned.utcoffset() is not None and reviewed.utcoffset() is not None and learned < reviewed)
    require(case['outcome'] == 'RECOVERED' and case['root_cause'] == 'UNKNOWN'
            and case['operational_decision'] == 'DENY'
            and all(case[k] is False for k in ('production_authorized', 'action_authorized',
                                               'observed_evidence', 'causality_established')))


def capacity_reuse_receipt(receipt, handoff, context, family, memory):
    """Report each persisted vote without turning advisory agreement into admission."""
    verify_capacity_handoff(receipt, handoff, context)
    decision = handoff['decision']
    refs = decision.get('learned_references', [])
    require(len(refs) == len(context['references']) == 1)
    ref = refs[0]
    verify_capacity_memory(memory, ref, family, receipt['record'])
    votes = ref['model_reviews']
    require(set(votes) == {'ANALYST', 'CRITIC'})
    if votes['ANALYST'] != votes['CRITIC']:
        assessment = 'DISAGREEMENT'
    elif votes['ANALYST'] == 'APPLICABLE_CHECK':
        assessment = 'CHECK_ONLY'
    else:
        assessment = 'NO_REUSE'
    return dict(review_id=decision['review_id'], decision_sha256=handoff['decision_sha256'],
                source_run_id=memory['source_run_id'], case_sha256=ref['sha256'],
                assessment=assessment, model_reviews=dict(votes), action_authorized=False,
                production_authorized=False, operational_decision='DENY')
