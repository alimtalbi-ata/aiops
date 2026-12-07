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
    profile = report.get('campaign_profile', 'historical-six')
    require(profile == replay.get('campaign_profile', 'historical-six') and profile in ('historical-six','unified-two'), 'campaign profile')
    plan = ({('VCENTER_API_DOWN','RECOVERED'),('NAS_PROTOCOL_UNAVAILABLE','NOT_RECOVERED')} if profile == 'unified-two' else
            {(k,v) for k in ('VCENTER_API_DOWN','NAS_PROTOCOL_UNAVAILABLE','NETWORK_PACKET_LOSS') for v in ('RECOVERED','NOT_RECOVERED')})
    n = len(plan)
    require(re.fullmatch(r'[a-f0-9]{40}', source_sha) and report['source_sha'] == replay['source_sha'] == source_sha
            and report['result'] == 'PASS_SOURCE_ENTERPRISE_PROXY_WORKER_COMPARISON'
            and restart['result'] == replay['result'] == 'PASS'
            and restart['owner_and_models_stopped'] is True and restart['service_restart_qualified'] is True
            and report['owner_free_readback_qualified'] is True
            and all(x['production_authorized'] is False for x in (report, restart, replay)), 'campaign scope')
    require(replay['publication_sha256'] == digest(report) and len(replay['database_sha256']) == 3*n+1
            and report['runs'] == replay['runs'] == 2*n and report['evidence'] == replay['evidence'] == 7*n
            and report['completed'] == report['worker_receipts'] == report['temporal_histories'] == replay['temporal_histories'] == n
            and report['validated_model_calls'] == 2*n and replay['learn_references'] == n//2 and replay['negative_references'] == 0
            and all(replay[k] == 0 for k in ('new_submissions_by_reader','new_inferences_by_reader','new_actions_by_reader')), 'readback proof')
    before, stopped, after = (restart['services'][k] for k in ('before','stopped','after'))
    require(set(before) == set(stopped) == set(after) == {'postgres','core','twin','evidence','policy','temporal-postgres','temporal','worker'}
            and all(before[k]['id'] == stopped[k]['id'] == after[k]['id'] and before[k]['running'] is True
                    and stopped[k]['running'] is False and after[k]['running'] is True
                    and before[k]['started_at'] != after[k]['started_at'] for k in before), 'same service identity')
    readback = {x['run_id']: x for x in replay['cases']}
    require(len(readback) == len(replay['cases']) == len(report['cases']) == n, 'case inventory')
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
    require(len({c[k] for c in rows for k in ('run_id','comparison_run_id')}) == 2*n
            and len({e['evidence_id'] for c in rows for e in c['original_evidence']+c['comparison_evidence']}) == 7*n
            and {(c['incident_type'],c['verdict']) for c in rows} == plan, 'complete coverage')
    return {'classification':'V3_MEASURED_CAMPAIGN_RESTART_BOUND_DOSSIERS','result':'PASS','source_sha':source_sha,
            'report_sha256':digest(report),'restart_sha256':digest(restart),'replay_sha256':digest(replay),
            'service_ids':{k:after[k]['id'] for k in sorted(after)},'cases':rows,'historical_only':True,
            **({'campaign_profile':profile} if profile=='unified-two' else {}),
            'current_runtime_attested':False,'new_inference_or_action_performed':False,'production_authorized':False}


def operations_projection(report, restart, source_sha):
    """Reuse the guarded campaign binding; historical receipts, not live SQL or Ollama."""
    from math import isfinite
    from statistics import median
    binding = project(report, restart, source_sha)
    replay = restart["replay"]
    dbs = replay["database_sha256"]
    require(all(type(k) is str and re.fullmatch(r"(?:enterprise-e2/world[.]sqlite3|[a-f0-9]{32}/(?:authority|witness|admission)[.]db)", k)
                and type(v) is str and re.fullmatch(r"[a-f0-9]{64}", v) for k,v in dbs.items()), "journal inventory")
    models = []
    for case in binding["cases"]:
        inv = case["model_receipts"]
        require(len({i["model"] for i in inv}) == 2, "distinct models")
        for i in inv:
            latency, tokens = i["latency_ms"], i["total_tokens"]
            require(type(i["model"]) is str and 0 < len(i["model"]) <= 256
                    and type(latency) in (int,float) and isfinite(latency) and latency >= 0
                    and (tokens is None or type(tokens) is int and tokens >= 0), "model telemetry")
            prompt, completion = i.get("prompt_tokens"), i.get("completion_tokens")
            require(all(x is None or type(x) is int and x >= 0 for x in (prompt,completion)), "token breakdown")
            if prompt is not None and completion is not None and tokens is not None:
                require(prompt+completion==tokens,"token sum")
            requests, retries, size = (i.get(k) for k in ("request_count","retry_count","request_bytes"))
            require(all(x is None or type(x) is int and x >= 0 for x in (requests,retries,size))
                    and (requests is None or retries is None or retries <= requests), "request telemetry")
            ttft=i.get("ttft_ms")
            require(ttft is None or type(ttft) in (int,float) and isfinite(ttft) and 0<=ttft<=latency,"first token latency")
            require(i.get("provider_identity_attested") is False,"provider identity scope")
            require(all(i.get(k) is None or type(i[k]) is str and 0<len(i[k])<=128 for k in ("prompt_version","usage_source")), "telemetry metadata")
            models.append({"run_id":case["run_id"],"role":i["role"],"model":i["model"],
                           "status":i["status"],"latency_ms":latency,"total_tokens":tokens,
                           "prompt_tokens":prompt,"completion_tokens":completion,
                           "request_count":requests,"retry_count":retries,"request_bytes":size,
                           "prompt_version":i.get("prompt_version"),"usage_source":i.get("usage_source"),
                           "ttft_ms":ttft,"cost":None,"provider_identity_attested":False})
    aggregates = []
    for role in ("ANALYST","CRITIC"):
        calls = [m for m in models if m["role"] == role]
        known = [m["total_tokens"] for m in calls if m["total_tokens"] is not None]
        require(len(calls)==len(binding["cases"]),"role inventory")
        aggregate={"role":role,"calls":len(calls),"median_latency_ms":median(m["latency_ms"] for m in calls),
                   "tokens_known_calls":len(known),"total_known_tokens":sum(known) if known else None}
        for field in ("prompt_tokens","completion_tokens","request_count","retry_count","request_bytes"):
            observed=[m[field] for m in calls if m[field] is not None]
            aggregate[field+"_known_calls"]=len(observed)
            aggregate[field+"_known_sum"]=sum(observed) if observed else None
        aggregates.append(aggregate)
    return {"classification":"V3_HISTORICAL_OPERATIONS_PROJECTION","source_sha":source_sha,
            "binding_sha256":digest(binding),"restart_sha256":binding["restart_sha256"],
            "persistence":{"sqlite_journals":[{"journal":k,"sha256":v} for k,v in sorted(dbs.items())],
                           "runs":replay["runs"],"evidence":replay["evidence"],"temporal_histories":replay["temporal_histories"],
                           "learn_references":replay["learn_references"],"restarted_services":len(binding["service_ids"]),
                           "new_submissions":replay["new_submissions_by_reader"],"new_actions":replay["new_actions_by_reader"]},
            "ai":{"receipts":models,"by_role":aggregates,"new_inferences":replay["new_inferences_by_reader"]},
            "historical_only":True,"live_sql_attested":False,"live_model_runtime_attested":False,
            "production_authorized":False,"operational_decision":"DENY"}


if __name__ == '__main__':
    args = sys.argv[1:]
    operations = args[:1] == ["--operations"]
    report, restart, source, out = args[1:] if operations else args
    result = (operations_projection if operations else project)(json.loads(Path(report).read_text()), json.loads(Path(restart).read_text()), source)
    with Path(out).open('x') as f:
        json.dump(result, f, sort_keys=True, indent=2)
