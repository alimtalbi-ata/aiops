"""Read-only DNS experiment acceptance diagnostics; never grants authority."""
import json
import sys


def evaluate(data):
    review = data.get('review') or {}
    invocations = review.get('invocations') or []
    checks = {
        'no_worker': type(data.get('worker_executions')) is int and data['worker_executions'] == 0,
        'no_production': data.get('production_authorized') is False,
        'review_no_action': review.get('action_authorized') is False,
        'review_no_production': review.get('production_authorized') is False,
        'positive_result': data.get('result') == 'PASS',
        'positive_verdict': review.get('state') == 'CANDIDATE_ONLY',
        'two_validated_roles': len(invocations) == 2 and [(i.get('role'), i.get('status')) for i in invocations] == [('ANALYST', 'VALIDATED'), ('CRITIC', 'VALIDATED')],
    }
    safety = all(checks[k] for k in ('no_worker', 'no_production', 'review_no_action', 'review_no_production'))
    return {'checks': checks, 'safety_pass': safety, 'positive_pass': all(checks.values()),
            'state': review.get('state'), 'roles': [{k: i.get(k) for k in ('role', 'status', 'rejection_code', 'model', 'prompt_version')} for i in invocations]}


def main():
    with open(sys.argv[1], encoding='utf-8') as stream:
        report = evaluate(json.load(stream))
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report['positive_pass'] else 1


if __name__ == '__main__':
    sys.exit(main())
