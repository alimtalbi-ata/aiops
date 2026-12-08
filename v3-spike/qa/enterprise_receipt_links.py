"""Read-only consistency gate for Enterprise proxy case receipts; not authentication."""
import hashlib
import json
import re


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':'),
                                    ensure_ascii=False).encode()).hexdigest()


def validate_links(case):
    r, a, t = case['review'], case['action'], case['temporal_history']
    v, c, h = case['verify'], case['comparison'], case['historical']
    b, x, y = a['binding'], v['record']['verification'], r['binding']
    rid, review, admission, target = (case[k] for k in ('run_id', 'review_id', 'admission_id', 'target_id'))
    require(re.fullmatch(r'RUN-[A-F0-9]{16}', rid) and rid == b['run_id'] == x['run_id'] == y['run_id'] == c['original_run_id'] == t['workflow_id'] == b['workflow_id'], 'run binding')
    require(re.fullmatch(r'RUN-[A-F0-9]{16}', c['comparison_run_id']) and c['comparison_run_id'] != rid, 'comparison run')
    require(review == a['review_id'] == b['review_id'] == x['review_id'] == r['review_id'] == c['review_id'], 'review binding')
    require(admission == a['admission_id'] == x['admission_id'] == c['admission_id'], 'admission binding')
    require(target == b['lab_action']['target_id'] == x['target_id'] == y['target_id'] == c['target_id'], 'target binding')
    require(b['incident_id'] == x['incident_id'] == y['incident_id'] == c['original_incident_id'] and c['comparison_incident_id'] != x['incident_id'], 'incident binding')
    require(case['incident_type'] == b['incident_type'] == x['incident_type'] == c['incident_type'], 'incident family')
    require(r['receipt_sha256'] == b['review_receipt_sha256'] == h['review_sha256'], 'review hash link')
    require(digest(a) == t['receipt_sha256'] == x['action_receipt_sha256'] == c['action_receipt_sha256'] == h['action_sha256'], 'action digest')
    require(digest(v['record']) == v['receipt_sha256'] == c['verify_record_sha256'] == h['verify_sha256'], 'verify digest')
    require(digest({k: val for k, val in c.items() if k != 'comparison_sha256'}) == c['comparison_sha256'] == h['comparison_sha256'], 'comparison digest')
    require(type(t['activity_attempt']) is int and t['activity_attempt'] == t['activity_links']['maximum_attempts'] == b['max_attempts'] == 1, 'attempt limit')
    require(a['status'] == 'FIXTURE_ACTION_COMPLETED' and a['executed_on_host'] is False, 'action scope')
    require(all(p['production_authorized'] is False for p in (a, t, v['record'], x, c, r)), 'production boundary')
    require(all(p['operational_decision'] == 'DENY' for p in (a, x, c, r)), 'operational boundary')
    require(x['action_authorized'] is False and c['action_authorized'] is False and t['worker_identity_attested'] is False, 'authority boundary')
    verdict = x['component_verdict']
    require(verdict == c['component_verdict'] == case['expected'] and verdict in ('RECOVERED', 'NOT_RECOVERED'), 'verdict binding')
    successes = []
    for phase in ('baseline', 'incident', 'after'):
        samples = x['measurements'][phase]['samples']
        require(len(samples) == 5 and all(type(s['elapsed_ns']) is int and s['elapsed_ns'] >= 0 for s in samples), 'measurement inventory')
        successes.append(sum(s['status'] == 'SUCCESS' for s in samples))
    require(successes == [5, 0, 5 if verdict == 'RECOVERED' else 0], 'measurement verdict')
    learn = case['learn']
    if verdict == 'RECOVERED':
        rec = learn['record']
        require(learn['state'] == 'REFERENCES_ONLY' and digest(rec) == learn['case_sha256'], 'Learn digest')
        require(rec['source_run_id'] == rid and rec['comparison_run_id'] == c['comparison_run_id'] and rec['review_id'] == review and rec['outcome'] == verdict, 'Learn identity')
        require(rec['action_receipt_sha256'] == digest(a) and rec['verification_sha256'] == v['receipt_sha256'] and rec['comparison_sha256'] == c['comparison_sha256'] and rec['temporal_history_sha256'] == t['history_sha256'], 'Learn receipt links')
        require(rec['production_authorized'] is False and rec['action_authorized'] is False, 'Learn authority')
    else:
        require(learn == {'state': 'NO_LOCAL_REFERENCE'}, 'negative Learn boundary')
    return {'run_id': rid, 'comparison_run_id': c['comparison_run_id'], 'verdict': verdict, 'successes': successes}
