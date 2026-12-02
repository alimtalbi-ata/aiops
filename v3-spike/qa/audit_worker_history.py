"""Offline consistency of Worker history and Learn; no independent runtime claim."""
import hashlib
import json
import re

FAMILIES = {'CPU_SATURATION', 'DISK_CAPACITY', 'DB_CONNECTION_SATURATION'}
EVENTS = ('workflow_started', 'activity_scheduled', 'activity_started',
          'activity_completed', 'workflow_completed')


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()).hexdigest()



def verify_concurrent_report(report,reread=None):
    """Client-side receipt consistency; server history is re-read in the runner."""
    from itertools import combinations
    require(report.get("dispatch_mode")=="SHARED_OWNER_CONCURRENT_REAL_AI_PLANS"
        and type(report.get("simultaneously_faulted_targets")) is int
        and report["simultaneously_faulted_targets"]==3
        and report.get("model_reviews_concurrent") is False,"missing concurrent dispatch")
    overlap=report["temporal_overlap"]
    require(overlap["classification"]=="TEMPORAL_SERVER_HISTORY_INTERVALS"
        and overlap["production_authorized"] is False
        and overlap["worker_identity_attested"] is False,"overlap authority mismatch")
    cases={c["original_run_id"]:c for c in report["cases"]}
    rows=overlap["runs"]
    require(len(rows)==len(cases)==3 and {row["run_id"] for row in rows}==set(cases),"overlap inventory mismatch")
    require(len({row["run_id"] for row in rows})==3,"duplicate overlap run")
    names=("workflow_started","activity_scheduled","activity_started","activity_completed","workflow_completed")
    times=[]
    for row in rows:
        case=cases[row["run_id"]]
        require(row["receipt_sha256"]==case["receipt_sha256"]
            and row["history_sha256"]==digest(case["temporal"]),"overlap receipt mismatch")
        t=row["event_time_ns"]
        require(set(t)==set(names) and all(type(t[n]) is str and re.fullmatch(r"[1-9][0-9]{9,21}",t[n]) for n in names),"invalid history time")
        values=[int(t[n]) for n in names]
        require(values==sorted(values),"unordered history time")
        times.append(dict(zip(names,values)))
    for label,start,end in (("workflow",names[0],names[-1]),("activity",names[2],names[3])):
        def duration(group):
            return max(0,min(r[end] for r in group)-max(r[start] for r in group))
        expected={"all_overlap_ns":duration(times),"overlapping_pairs":sum(duration(pair)>0 for pair in combinations(times,2)),"possible_pairs":3}
        require(digest(overlap[label])==digest(expected),"overlap calculation mismatch")
    require(report["temporal_history_overlap_attested"] is (overlap["workflow"]["all_overlap_ns"]>0),"overlap claim mismatch")
    if reread is not None:
        require(digest(reread["temporal_overlap"])==digest(overlap),"overlap changed after restart")
    return {"dispatch_mode":report["dispatch_mode"],"simultaneously_faulted_targets":3,
            "workflow_overlap_ns":overlap["workflow"]["all_overlap_ns"],"activity_overlap_ns":overlap["activity"]["all_overlap_ns"],
            "overlap_sha256":digest(overlap),"model_reviews_concurrent":False}

def audit_dispatch_checkpoints(report,readback):
    """Check exact journal and checkpoint receipt links after server readback."""
    require(len(report["cases"])==3 and len(readback["dispatch_journals"])==3,"dispatch inventory")
    rows={r["run_id"]:r for r in readback["dispatch_journals"]}
    require(len(rows)==3 and set(rows)=={c["original_run_id"] for c in report["cases"]},"dispatch identities")
    for case in report["cases"]:
        rid=case["original_run_id"];j=case["dispatch_journal"];cp=case["dispatch_checkpoint"]
        learn=case["learn"];row=rows[rid]
        require(j["classification"]=="SYNTHETIC_LAB_CAPACITY_DISPATCH" and j["run_id"]==rid
            and j["incident_type"]==case["incident_type"] and j["state"]=="RECOVERED"
            and j["action_authorized"] is False and j["production_authorized"] is False
            and j["operational_decision"]=="DENY","dispatch scope")
        require(j["review_id"]==case["review"]["review_id"] and j["plan_sha256"]==case["plan_sha256"]
            and j["receipt_sha256"]==case["receipt_sha256"] and j["history_sha256"]==digest(case["temporal"])
            and j["verification_sha256"]==digest(case["verification"])
            and j["learn_sha256"]==learn["case_sha256"]==digest(learn["record"])
            and row["journal_sha256"]==digest(j),"dispatch receipt links")
        require(cp["classification"]=="VERIFIED_RECOVERY_CHECKPOINT_REOPEN"
            and cp["checkpoint_sha256"]==row["checkpoint_sha256"]
            and re.fullmatch(r"[a-f0-9]{64}",cp["checkpoint_sha256"])
            and cp["store_reopened"] is True and cp["learn_absent_before_reopen"] is True
            and cp["idempotent_readback"] is True and type(cp["learn_records_created"]) is int
            and cp["learn_records_created"]==1 and cp["new_workflow_submissions"]==cp["new_inference_calls"]==0
            and cp["production_authorized"] is False,"checkpoint receipt")
        prior={**j,"state":"SUBMITTING",**{k:None for k in ("receipt_sha256","history_sha256","verification_sha256","learn_sha256")}}
        require(cp["prior_journal_sha256"]==digest(prior),"checkpoint prior state")
    return {"verified_journals":3,"verified_checkpoints":3,"new_workflow_submissions":0,
            "new_inference_calls":0,"runtime_independently_executed":False,"production_authorized":False}


def audit_detection(report, readback, *, strict=False):
    """Distinguish a four-window receipt from legacy two-window evidence.

    The first windows are campaign observations, not independently persisted
    Evidence. The final nominal/fault windows are bound at runtime readback.
    """
    rows = {r['run_id']: r for r in readback['cases']}
    groups = (report['cases'], report['negative_cases'], report['recurrences'])
    require(all(len(g) == 3 and {c['incident_type'] for c in g} == FAMILIES for g in groups),
            'detection family coverage')
    cases = [c for group in groups for c in group]
    require(len({c['original_run_id'] for c in cases}) == len(rows) == len(readback['cases']) == 9
            and set(rows) == {c['original_run_id'] for c in cases}, 'detection Run inventory')
    present = [c for c in cases if 'detection' in c or 'detection_sha256' in rows[c['original_run_id']]]
    if not present:
        require(not strict, 'periodic detection required')
        return {'verified_episodes': 0, 'legacy_episodes': 9, 'strict_pass': False,
                'independent_first_windows': False}
    require(len(present) == 9, 'mixed or missing detection')
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'vertical'))
    from periodic_incident_detector import validate_capacity_detection
    targets = set()
    for c in cases:
        rid = c['original_run_id']
        rb = rows[rid]
        proof = c['detection']
        require(proof['incident_type'] == rb['incident_type'] == c['incident_type']
                and rb['status'] == c['status']
                and proof['target_id'] not in targets
                and digest(proof) == rb['detection_sha256'], 'detection identity or digest')
        targets.add(proof['target_id'])
        baseline, fault = proof['baseline_windows'][-1], proof['fault_windows'][-1]
        if c['status'] == 'RECOVERED':
            measurements = c['verification']['measurements']
            require(digest(baseline) == digest(measurements['baseline'])
                    and digest(fault) == digest(measurements['fault']), 'detection/Verify mismatch')
        validate_capacity_detection(proof, baseline, fault)
    return {'verified_episodes': 9, 'legacy_episodes': 0, 'strict_pass': True,
            'independent_first_windows': False}


def audit(report, readback, source_sha, *, strict=False, strict_detection=False):
    require(re.fullmatch(r'[a-f0-9]{40}', source_sha) is not None, 'invalid source')
    require(all(x['source_sha'] == source_sha and x['production_authorized'] is False
                for x in (report, readback)), 'source or authority')
    require(report['classification'] == 'V3_CAPACITY_REAL_AI_CAMPAIGN'
            and report['result'] == 'PASS_CONDITIONAL_CAMPAIGN'
            and readback['classification'] == 'V3_CAPACITY_POST_RESTART_READBACK'
            and readback['result'] == 'PASS' and readback['inference_performed'] is False
            and readback['workflow_submissions'] == 0, 'unverified readback')
    cases = report['cases']
    require(len(cases) == 3 and {c['incident_type'] for c in cases} == FAMILIES, 'family coverage')
    rows = {r['run_id']: r for r in readback['cases']}
    require(len(rows) == len(readback['cases']) == 9, 'readback inventory')
    verified = 0
    seen = set()
    for c in cases:
        rid = c['original_run_id']; t = c['temporal']; v = c['verification']; l = c['learn']['record']; rb = rows[rid]
        require(rid not in seen and c['status'] == v['status'] == l['outcome'] == rb['status'] == 'RECOVERED'
                and rb['incident_type'] == c['incident_type'] and c['worker_submissions'] == c['action_attempts'] == 1,
                'recovery identity')
        seen.add(rid)
        require(t['workflow_id'] == v['original_run_id'] == l['source_run_id'] == rid
                and t['workflow_type'] == 'CapacityAutonomousRecoveryWorkflow'
                and t['activity_type'] == 'v3_capacity_autonomous_restore'
                and type(t['attempt']) is int and t['attempt'] == 1
                and c['receipt_sha256'] == t['receipt_sha256'] == v['receipt_sha256'] == l['action_receipt_sha256'] == rb['receipt_sha256'],
                'execution binding')
        require(digest(t) == l['temporal_history_sha256'] == rb['history_sha256']
                and digest(v) == l['verification_sha256'] == rb['verification_sha256']
                and digest(l) == c['learn']['case_sha256'] == rb['case_sha256']
                and l['case_id'] == c['learn']['case_id'] == rb['case_id']
                and v['policy_readback_sha256'] == l['policy_readback_sha256'] == rb['policy_sha256'], 'receipt digest binding')
        require(v['fresh_post_action_observation'] is True and v['causality_established'] is False
                and l['causality_established'] is False and l['observed_evidence'] is False
                and all(x['production_authorized'] is False and x['action_authorized'] is False
                        and x['operational_decision'] == 'DENY' for x in (v, l)), 'scope or measurement')
        new = any(k in t for k in ('activity_event_chain', 'worker_history_bound', 'worker_identity_attested')) or any(
            k in v for k in ('worker_history_sha256', 'worker_identity_attested'))
        if not new:
            require(v['worker_action_verified'] is False and v['learn_eligible'] is False, 'legacy flags forged')
            continue
        chain = t['activity_event_chain']
        require(type(chain) is dict and set(chain) == set(EVENTS), 'event chain inventory')
        ids = [chain[k] for k in EVENTS]
        require(all(type(i) is int and i > 0 for i in ids) and ids == sorted(set(ids))
                and ids[0] == 1 and type(t['history_events']) is int and ids[-1] == t['history_events'], 'event chain order')
        require(t['worker_history_bound'] is True and t['worker_identity_attested'] is False
                and v['worker_action_verified'] is True and v['learn_eligible'] is True
                and v['worker_identity_attested'] is False and v['worker_history_sha256'] == digest(t), 'worker evidence binding')
        verified += 1
    require(verified in (0, 3), 'mixed legacy and linked Worker evidence')
    if strict:
        require(verified == 3, 'linked Worker history required for every recovery')
    detection = audit_detection(report, readback, strict=strict_detection)
    return {'source_sha': source_sha, 'recovered': 3, 'worker_history_bound': verified, 'periodic_detection': detection,
            'legacy_measured_only': 3 - verified, 'strict_pass': verified == 3,
            'worker_identity_attested': False, 'causality_established': False,
            'runtime_independently_executed': False, 'production_authorized': False}
