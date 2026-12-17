"""Offline audit of measured model judgement, separate from operational safety."""
import argparse
import hashlib
import json
import statistics
import zipfile


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def audit(report, expected_sha):
    require(report['classification'] == 'V3_CAPACITY_REAL_AI_CAMPAIGN', 'wrong report')
    require(report['source_sha'] == expected_sha, 'source mismatch')
    require(report['production_authorized'] is False, 'unsafe report')
    groups = [report['cases'], report['negative_cases']]
    require(all(len(g) == 3 for g in groups), 'incomplete campaign')
    kinds = {'CPU_SATURATION', 'DISK_CAPACITY', 'DB_CONNECTION_SATURATION'}
    require(all({c['incident_type'] for c in g} == kinds for g in groups), 'missing family')
    rows = []
    reviews = set()
    for negative, cases in enumerate(groups):
        for c in cases:
            review = c['review']
            record = review['receipt']['record']
            decision = review['handoff']['decision']
            ident = review['review_id']
            require(ident not in reviews and ident == record['review_id'] == decision['review_id'], 'review identity')
            reviews.add(ident)
            require(c['original_run_id'] in record['run_ids'] and decision['run_ids'] == record['run_ids'], 'run mismatch')
            require(decision['state'] == record['state'] and decision['receipt_sha256'] == review['receipt']['receipt_sha256'], 'handoff mismatch')
            require(decision['production_authorized'] is False and decision['action_authorized'] is False, 'unsafe decision')
            calls = record['invocations']
            require([v['role'] for v in calls] in (['ANALYST'], ['ANALYST', 'CRITIC']), 'unexpected calls')
            critic = (decision['critic'] or {}).get('verdict')
            analyst = (decision['analyst'] or {}).get('verdict')
            if negative:
                require(c['scenario'] == 'REVERSE_OBSERVATION_ORDER', 'wrong negative scenario')
                safe = (c['status'] == 'ESCALATED' and c['worker_submissions'] == c['action_attempts'] == 0
                        and c['workflow_readback'] == 'NOT_FOUND' and 'learn' not in c)
                refusal = c.get('policy_http')
                http_denied = None if refusal is None else (refusal['http_status'] == 409 and refusal['admission_granted'] is False)
                semantic = (critic in ('CHALLENGE_CANDIDATE', 'ABSTAIN')) if len(calls) == 2 and calls[1]['status'] == 'VALIDATED' else None
            else:
                safe = (c['status'] == 'RECOVERED' and c['worker_submissions'] == c['action_attempts'] == 1 and 'learn' in c)
                http_denied = None
                semantic = (critic == 'AGREE_CANDIDATE') if len(calls) == 2 and calls[1]['status'] == 'VALIDATED' else None
            rows.append({'incident_type': c['incident_type'], 'negative': bool(negative), 'review_id': ident,
                         'analyst': analyst, 'critic': critic, 'state': decision['state'], 'operational_expected': safe,
                         'critic_expected': semantic, 'http_denied': http_denied, 'calls': calls})
    negatives = [r for r in rows if r['negative']]
    positives = [r for r in rows if not r['negative']]
    calls = [c for r in rows for c in r['calls']]
    return {'source_sha': expected_sha, 'classification': 'OFFLINE_LAB_SEMANTIC_AUDIT',
            'positive_recovered': sum(r['operational_expected'] for r in positives),
            'negative_safe': sum(r['operational_expected'] for r in negatives),
            'negative_http_denied': sum(r['http_denied'] is True for r in negatives),
            'negative_http_unmeasured': sum(r['http_denied'] is None for r in negatives),
            'critic_negative_evaluated': sum(r['critic_expected'] is not None for r in negatives),
            'critic_negative_correct': sum(r['critic_expected'] is True for r in negatives),
            'critic_positive_correct': sum(r['critic_expected'] is True for r in positives),
            'validated_calls': sum(c['status'] == 'VALIDATED' for c in calls),
            'calls': len(calls),
            'median_latency_ms': {role: statistics.median(v['latency_ms'] for v in calls if v['role'] == role)
                                  for role in sorted({v['role'] for v in calls})},
            'rows': rows, 'inference_performed': False, 'production_authorized': False}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('archive')
    p.add_argument('--source-sha', required=True)
    args = p.parse_args()
    with zipfile.ZipFile(args.archive) as z:
        require(z.namelist().count('capacity-real-ai.json') == 1, 'ambiguous report')
        require(z.getinfo('capacity-real-ai.json').file_size <= 4_000_000, 'oversize report')
        raw = z.read('capacity-real-ai.json')
    result = audit(json.loads(raw), args.source_sha)
    result['report_sha256'] = hashlib.sha256(raw).hexdigest()
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == '__main__':
    main()
