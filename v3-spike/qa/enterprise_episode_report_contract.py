"""Offline shape gate for planned Enterprise LAB campaign reports.

This does not authenticate receipts, run a campaign, or qualify a package.
Call after upstream receipt authentication and before restart/browser readback.
"""
from unittest import TestCase, main
from enterprise_two_episode_contract import HISTORICAL, select_cases, pick_readbacks
from enterprise_receipt_links import validate_links


def require(ok, message):
    if not ok:
        raise ValueError(message)


def _validate_shape(report, profile, source_sha, *, legacy_archive=False):
    plan = select_cases(profile, HISTORICAL)
    require(report['source_sha'] == source_sha, 'source mismatch')
    if legacy_archive:
        require(profile == 'historical-six' and 'campaign_profile' not in report,
                'historical archive boundary')
    else:
        require(report.get('campaign_profile') == profile, 'profile mismatch')
    require(report['production_authorized'] is False and report['l4_ready'] is False,
            'LAB boundary mismatch')
    require(report['result'] == 'PASS_SOURCE_ENTERPRISE_PROXY_WORKER_COMPARISON',
            'incomplete report')
    cases = report['cases']
    require(isinstance(cases, list) and len(cases) == len(plan), 'episode inventory')
    rows, runs, evidence = [], set(), set()
    for case in cases:
        comparison = case['comparison']
        measured = case['verify']['record']['verification']['component_verdict']
        require(case['result'] == 'PASS' and measured == case['expected'] == comparison['component_verdict'],
                'measured verdict mismatch')
        rows.append(((case['incident_type'], measured), case['run_id']))
        for rid in (case['run_id'], comparison['comparison_run_id']):
            require(isinstance(rid, str) and bool(rid.strip()) and rid not in runs, 'run identity')
            runs.add(rid)
        for field, count in (('original_evidence', 4), ('comparison_evidence', 3)):
            entries = comparison[field]
            require(isinstance(entries, list) and len(entries) == count, 'evidence inventory')
            for entry in entries:
                eid = entry['evidence_id']
                require(isinstance(eid, str) and bool(eid.strip()) and eid not in evidence, 'evidence identity')
                evidence.add(eid)
        calls = case['review']['assessment']['invocations']
        require(len(calls) == 2 and all(c['status'] == 'VALIDATED' for c in calls)
                and [c['model'] for c in calls] == ['qwen2.5:0.5b-instruct', 'qwen2.5:7b-instruct'],
                'model inventory')
        require(bool(case['action']) and bool(case['temporal_history']), 'missing action/history')
        expected_learn = 'REFERENCES_ONLY' if measured == 'RECOVERED' else 'NO_LOCAL_REFERENCE'
        require(case['learn']['state'] == expected_learn, 'Learn boundary mismatch')
    ordered = pick_readbacks(plan, rows)
    require(tuple(rows) == ordered, 'execution order mismatch')
    n = len(plan)
    positives = sum(verdict == 'RECOVERED' for _, verdict in plan)
    counts = dict(completed=n, runs=len(runs), evidence=len(evidence),
                  recovered=positives, not_recovered=n-positives,
                  worker_receipts=n, temporal_histories=n, validated_model_calls=2*n,
                  historical_target_teardown_cases=n, learn_reference_count=positives,
                  learn_negative_reference_count=n-positives)
    require(report['owner_free_readback_qualified'] is True, 'owner-free readback missing')
    require(all(type(report[k]) is int and report[k] == v for k, v in counts.items()), 'summary mismatch')
    return counts


def validate_report(report, profile, source_sha):
    """New reports must explicitly declare their executed profile; no legacy fallback."""
    counts = _validate_shape(report, profile, source_sha)
    for case in report['cases']:
        validate_links(case)
    return counts


def validate_historical_archive(report, source_sha):
    """Read-only check of original unprofiled six-case report, never a new campaign."""
    counts = _validate_shape(report, 'historical-six', source_sha, legacy_archive=True)
    for case in report['cases']:
        validate_links(case)
    return counts


class ReportContractTests(TestCase):
    def fixture(self, profile='unified-two'):
        cases = []
        plan = select_cases(profile, HISTORICAL)
        for i, (kind, verdict) in enumerate(plan):
            cases.append(dict(incident_type=kind, expected=verdict, result='PASS', run_id=f'r{i}',
                comparison=dict(comparison_run_id=f'c{i}', component_verdict=verdict,
                    original_evidence=[dict(evidence_id=f'e{i}-{j}') for j in range(4)],
                    comparison_evidence=[dict(evidence_id=f'e{i}-{j}') for j in range(4, 7)]),
                verify=dict(record=dict(verification=dict(component_verdict=verdict))),
                review=dict(assessment=dict(invocations=[dict(status='VALIDATED', model=m) for m in
                    ('qwen2.5:0.5b-instruct', 'qwen2.5:7b-instruct')])),
                action={'fixture': True}, temporal_history={'fixture': True},
                learn=dict(state='REFERENCES_ONLY' if verdict == 'RECOVERED' else 'NO_LOCAL_REFERENCE')))
        n = len(cases)
        return dict(source_sha='a'*40, campaign_profile=profile, production_authorized=False, l4_ready=False,
            result='PASS_SOURCE_ENTERPRISE_PROXY_WORKER_COMPARISON', cases=cases, completed=n, runs=2*n,
            evidence=7*n, recovered=n//2, not_recovered=n//2, worker_receipts=n, temporal_histories=n,
            validated_model_calls=2*n, historical_target_teardown_cases=n, learn_reference_count=n//2,
            learn_negative_reference_count=n//2, owner_free_readback_qualified=True)

    def test_both_profiles(self):
        for profile, n in [('unified-two', 2), ('historical-six', 6)]:
            with self.subTest(profile=profile):
                self.assertEqual(_validate_shape(self.fixture(profile), profile, 'a'*40)['runs'], 2*n)

    def test_mutations(self):
        mutations = [
            lambda r: r.update(source_sha='b'*40),
            lambda r: r.update(campaign_profile='historical-six'),
            lambda r: r.update(production_authorized=True),
            lambda r: r.update(l4_ready=True),
            lambda r: r['cases'].append(r['cases'][0]),
            lambda r: r['cases'].reverse(),
            lambda r: r['cases'][1]['comparison'].update(comparison_run_id='r0'),
            lambda r: r['cases'][1]['comparison']['original_evidence'][0].update(evidence_id='e0-0'),
            lambda r: r['cases'][1]['verify']['record']['verification'].update(component_verdict='RECOVERED'),
            lambda r: r['cases'][1]['review']['assessment']['invocations'][0].update(status='UNKNOWN'),
            lambda r: r['cases'][1]['learn'].update(state='REFERENCES_ONLY'),
            lambda r: r['cases'][0].update(temporal_history={}),
            lambda r: r.update(validated_model_calls=12),
            lambda r: r.update(owner_free_readback_qualified=False),
        ]
        for i, mutate in enumerate(mutations):
            with self.subTest(mutation=i):
                report = self.fixture()
                mutate(report)
                with self.assertRaises(ValueError):
                    _validate_shape(report, 'unified-two', 'a'*40)


if __name__ == '__main__':
    main()
