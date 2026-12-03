"""Offline audit of the E32 Worker archive; never attests live authority."""
import argparse
import copy
import hashlib
import json
from datetime import datetime
from pathlib import Path
import zipfile

STATUS = ('SUCCESS', 'UNAVAILABLE', 'INVALID_RESPONSE')
PHASES = ('workflow_execution_started', 'activity_task_scheduled',
          'activity_task_started', 'activity_task_completed', 'workflow_execution_completed')


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':'),
                                     allow_nan=False).encode()).hexdigest()


def samples(probe):
    rows = probe['samples']
    require(len(rows) == 5 and all(type(x['elapsed_ns']) is int and
            0 < x['elapsed_ns'] <= 60_000_000_000 for x in rows), 'invalid samples')
    require(probe['successes'] == sum(x['status'] == 'SUCCESS' for x in rows)
            and probe['failures'] == 5 - probe['successes'], 'sample counts')
    return [[STATUS.index(x['status']), x['elapsed_ns']] for x in rows]


def audit_case(case, restart):
    proof = case['historical_proof']
    action = proof['action_receipt']
    binding = action['binding']
    comp = case['comparison']
    record = case['verification']['record']
    v = record['verification']
    vh = digest(record)
    ah = digest(action)
    rid = comp['original_run_id']
    cid = comp['comparison_run_id']
    require(rid != cid and digest(proof) == case['historical_proof_sha256'], 'proof identity')
    require(ah == case['action_sha256'] == v['action_receipt_sha256'] == comp['action_receipt_sha256']
            and vh == case['verification']['record_sha256'] == comp['verify_record_sha256'], 'receipt binding')
    require(rid == v['run_id'] == binding['run_id'] == binding['workflow_id']
            and v['target_id'] == case['target_id'] == binding['lab_action']['target_id']
            and v['incident_id'] == binding['incident_id']
            and v['admission_id'] == action['admission_id'] == case['admission_id']
            and v['observation_sha256'] == binding['observation_sha256'], 'action scope')
    delta = (datetime.fromisoformat(record['recorded_at']) - datetime.fromisoformat(action['completed_at'])).total_seconds()
    require(0 <= delta <= 60, 'historical UTC interval')
    expected = {
        'binding': {'h': vh, 'p': 'binding', 'a': v['admission_id'], 'r': rid, 't': v['target_id']},
        'receipt': {'h': vh, 'p': 'receipt', 'a': ah, 'o': v['observation_sha256']},
        'after': {'h': vh, 'p': 'after', 's': samples(v['measurements']['after'])}}
    require(samples(v['measurements']['baseline']) and samples(v['measurements']['incident']), 'preaction samples')
    snaps = {s['phase']: s for s in proof['snapshots']}
    require(len(proof['snapshots']) == 2 and set(snaps) == {'original', 'comparison'}, 'snapshot inventory')
    refs = {}
    for phase, run_id in [('original', rid), ('comparison', cid)]:
        snap = snaps[phase]
        require(snap['run']['run_id'] == run_id and len(snap['evidence']) == 3, 'run scope')
        refs[phase] = []
        for row in snap['evidence']:
            p = row['payload']
            require(digest(p) == row['payload_hash'] and p['run_id'] == run_id
                    and p['incident_id'] == snap['run']['incident_id']
                    and p['resource'] == binding['lab_action']['resource'], 'evidence scope')
            refs[phase].append({k: row[k] for k in ('evidence_id', 'payload_hash')})
        require(sorted(refs[phase], key=lambda x: x['evidence_id']) == comp[phase + '_evidence'], 'evidence refs')
    require(len({x['evidence_id'] for group in refs.values() for x in group}) == 6, 'duplicate evidence')
    require(snaps['original']['run']['incident_id'] == v['incident_id']
            and snaps['comparison']['run']['incident_id'] != v['incident_id'], 'incident scope')
    actual = {}
    for row in snaps['comparison']['evidence']:
        sig = row['payload']['signal']
        msg = json.loads(sig['enterprise']['message'])
        phase = msg['p']
        require(phase not in actual and sig['source'] == 'event:lab-dependency-verify'
                and sig['event_id'] == f'depverify-{vh[:32]}-{phase}', 'comparison provenance')
        actual[phase] = msg
    require(actual == expected, 'comparison payload mismatch')
    t = case['temporal_history']
    e = t['event_ids']
    require(set(e) == set(PHASES) and all(type(x) is int for x in e.values())
            and [e[k] for k in PHASES] == sorted(set(e.values()))
            and e[PHASES[0]] == 1 and e[PHASES[-1]] == t['history_event_count'], 'history ordering')
    require(t['workflow_id'] == rid and t['receipt_sha256'] == ah and t['activity_attempt'] == 1
            and t['activity_links'] == {'activity_type': 'v3_dependency_autonomous_restore',
            'workflow_type': 'DependencyAutonomousRecoveryWorkflow', 'maximum_attempts': 1,
            'scheduled_event_id': e[PHASES[1]], 'completed_scheduled_event_id': e[PHASES[1]],
            'completed_started_event_id': e[PHASES[2]]}, 'history links')
    require(sum(x == {k: t[k] for k in ('workflow_id','history_event_count','history_sha256','receipt_sha256')}
                for x in restart['histories']) == 1, 'restart history link')
    require(all(x[k] is False for x in (v, comp) for k in
                ('worker_action_verified','causality_established','learn_eligible','production_authorized','action_authorized'))
            and comp['live_freshness_attested'] is False, 'authority escalation')
    return delta


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', type=Path)
    parser.add_argument('--sha256', required=True)
    parser.add_argument('--source-sha', required=True)
    args = parser.parse_args()
    require(hashlib.sha256(args.archive.read_bytes()).hexdigest() == args.sha256, 'archive digest')
    with zipfile.ZipFile(args.archive) as z:
        require(z.testzip() is None, 'archive CRC')
        report = json.loads(z.read('e32-worker-report.json'))
        restart = json.loads(z.read('e32-restart-readback.json'))
    require(report['source_sha'] == restart['source_sha'] == args.source_sha, 'source SHA')
    require(len(report['cases']) == 4 and len(restart['histories']) == 4, 'campaign inventory')
    gaps = [audit_case(c, restart) for c in report['cases']]
    rejected = 0
    for case in report['cases']:
        for mutation in ('foreign_target', 'history_order', 'history_link', 'receipt_hash', 'live_authority', 'sample_payload'):
            c = copy.deepcopy(case)
            if mutation == 'foreign_target': c['target_id'] = 'foreign'
            elif mutation == 'history_order': c['temporal_history']['event_ids'][PHASES[2]] = 1
            elif mutation == 'history_link': c['temporal_history']['activity_links']['completed_started_event_id'] = 1
            elif mutation == 'receipt_hash': c['comparison']['action_receipt_sha256'] = '0' * 64
            elif mutation == 'live_authority': c['comparison']['live_freshness_attested'] = True
            else:
                snap = next(s for s in c['historical_proof']['snapshots'] if s['phase'] == 'comparison')
                row = next(r for r in snap['evidence'] if r['payload']['signal']['event_id'].endswith('-after'))
                ent = row['payload']['signal']['enterprise']
                msg = json.loads(ent['message']); msg['s'][0][1] += 1
                ent['message'] = json.dumps(msg, sort_keys=True, separators=(',', ':'))
                row['payload_hash'] = digest(row['payload'])
                next(r for r in c['comparison']['comparison_evidence'] if r['evidence_id'] == row['evidence_id'])['payload_hash'] = row['payload_hash']
                c['historical_proof_sha256'] = digest(c['historical_proof'])
            try: audit_case(c, restart)
            except ValueError: rejected += 1
            else: raise ValueError('mutation accepted: ' + mutation)
    print(json.dumps({'classification': 'HISTORICAL_LINK_AUDIT_ONLY', 'source_sha': args.source_sha,
          'cases': len(gaps), 'comparison_events': len(gaps) * 3, 'rejected_mutations': rejected,
          'max_recording_delay_utc_s': max(gaps), 'live_freshness_attested': False,
          'worker_identity_attested': False, 'causality_established': False,
          'learn_eligible': False, 'production_authorized': False}, sort_keys=True))


if __name__ == '__main__':
    main()
