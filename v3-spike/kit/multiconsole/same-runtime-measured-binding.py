"""Bind console dossiers to a completed campaign and its actual restart readback."""
import hashlib
import json
from pathlib import Path
import re
import sys


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':'),
                                     ensure_ascii=True, allow_nan=False).encode('ascii')).hexdigest()


def project(report, restart, source_sha):
    replay = restart['replay']
    require(re.fullmatch(r'[a-f0-9]{40}', source_sha) and report['source_sha'] == replay['source_sha'] == source_sha
            and report['result'] == 'PASS_SOURCE_ENTERPRISE_PROXY_WORKER_COMPARISON'
            and restart['result'] == replay['result'] == 'PASS'
            and restart['owner_and_models_stopped'] is True and restart['service_restart_qualified'] is True
            and report['owner_free_readback_qualified'] is True
            and all(x['production_authorized'] is False for x in (report, restart, replay)), 'campaign scope')
    require(replay['publication_sha256'] == digest(report) and len(replay['database_sha256']) == 19
            and report['runs'] == replay['runs'] == 12 and report['evidence'] == replay['evidence'] == 42
            and report['completed'] == report['worker_receipts'] == report['temporal_histories'] == replay['temporal_histories'] == 6
            and report['validated_model_calls'] == 12 and replay['learn_references'] == 3 and replay['negative_references'] == 0
            and all(replay[k] == 0 for k in ('new_submissions_by_reader','new_inferences_by_reader','new_actions_by_reader')), 'readback proof')
    before, stopped, after = (restart['services'][k] for k in ('before','stopped','after'))
    require(set(before) == set(stopped) == set(after) == {'postgres','core','twin','evidence','policy','temporal-postgres','temporal','worker'}
            and all(before[k]['id'] == stopped[k]['id'] == after[k]['id'] and before[k]['running'] is True
                    and stopped[k]['running'] is False and after[k]['running'] is True
                    and before[k]['started_at'] != after[k]['started_at'] for k in before), 'same service identity')
    readback = {x['run_id']: x for x in replay['cases']}
    require(len(readback) == len(replay['cases']) == len(report['cases']) == 6, 'case inventory')
    rows = []
    for c in report['cases']:
        rid = c['run_id']; x = c['comparison']; h = c['temporal_history']; a = c['action']; v = c['verify']; b = readback[rid]
        outcome = x['component_verdict']
        require(c['result'] == 'PASS' and rid == x['original_run_id'] == h['workflow_id']
                and b['comparison_run_id'] == x['comparison_run_id'] and b['admission_id'] == c['admission_id'] == x['admission_id']
                and b['verdict'] == outcome == c['expected'] and outcome in ('RECOVERED','NOT_RECOVERED')
                and all(y['production_authorized'] is False for y in (x,h,a)) and x['operational_decision'] == 'DENY', 'canonical case')
        require(b['historical_sha256'] == digest(c['historical']) and b['history_sha256'] == h['history_sha256']
                and digest(a) == x['action_receipt_sha256'] == h['receipt_sha256'] == c['historical']['action_sha256']
                and v['receipt_sha256'] == x['verify_record_sha256'] == c['historical']['verify_sha256']
                and c['review']['receipt_sha256'] == c['historical']['review_sha256']
                and x['comparison_sha256'] == c['historical']['comparison_sha256'], 'receipt binding')
        verification = v['record']['verification']; inv = c['review']['assessment']['invocations']
        require(verification['run_id'] == rid and verification['incident_id'] == x['original_incident_id']
                and verification['component_verdict'] == outcome and len(inv) == 2
                and {i['role'] for i in inv} == {'ANALYST','CRITIC'} and all(i['status'] == 'VALIDATED' for i in inv), 'measured diagnosis')
        require((b['learn_case_sha256'] is not None) == (outcome == 'RECOVERED')
                and b['learn_case_sha256'] == c['learn'].get('case_sha256'), 'Learn binding')
        require(len(x['original_evidence']) == 4 and len(x['comparison_evidence']) == 3, 'Evidence scope')
        rows.append({'run_id':rid,'incident_id':x['original_incident_id'],'comparison_run_id':x['comparison_run_id'],
                     'comparison_incident_id':x['comparison_incident_id'],'incident_type':c['incident_type'],'verdict':outcome,
                     'original_evidence':x['original_evidence'],'comparison_evidence':x['comparison_evidence'],
                     'measurements':verification['measurements'],'model_receipts':inv,'worker_action_sha256':digest(a),
                     'worker_status':a['status'],'workflow_id':h['workflow_id'],'history_sha256':h['history_sha256'],
                     'verify_sha256':v['receipt_sha256'],'learn_case_sha256':b['learn_case_sha256'],'operational_decision':'DENY'})
    require(len({c[k] for c in rows for k in ('run_id','comparison_run_id')}) == 12
            and len({e['evidence_id'] for c in rows for e in c['original_evidence']+c['comparison_evidence']}) == 42
            and {(c['incident_type'],c['verdict']) for c in rows} == {(k,v) for k in ('VCENTER_API_DOWN','NAS_PROTOCOL_UNAVAILABLE','NETWORK_PACKET_LOSS') for v in ('RECOVERED','NOT_RECOVERED')}, 'complete coverage')
    return {'classification':'V3_MEASURED_CAMPAIGN_RESTART_BOUND_DOSSIERS','result':'PASS','source_sha':source_sha,
            'report_sha256':digest(report),'restart_sha256':digest(restart),'replay_sha256':digest(replay),
            'service_ids':{k:after[k]['id'] for k in sorted(after)},'cases':rows,'historical_only':True,
            'current_runtime_attested':False,'new_inference_or_action_performed':False,'production_authorized':False}


if __name__ == '__main__':
    report, restart, source, out = sys.argv[1:]
    result = project(json.loads(Path(report).read_text()), json.loads(Path(restart).read_text()), source)
    with Path(out).open('x') as f:
        json.dump(result, f, sort_keys=True, indent=2)
