#!/usr/bin/env python3
"""Offline latency decomposition for exact AIOPS LAB receipt archives.

Usage: python aiops_capacity_latency_audit.py ARCHIVE SHA256 SOURCE_SHA
Read-only: checks reported receipt links, not independent runtime provenance.
Cross-service UTC intervals are indicative, not a monotonic production MTTR.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import re
from statistics import median
from datetime import datetime, timezone
from zipfile import ZipFile

FAMILIES = {'CPU_SATURATION', 'DISK_CAPACITY', 'DB_CONNECTION_SATURATION'}
EVENTS = ('workflow_started', 'activity_scheduled', 'activity_started', 'activity_completed', 'workflow_completed')


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()).hexdigest()


def epoch_ns(value):
    dt = datetime.fromisoformat(value)
    require(dt.tzinfo is not None, 'timestamp must have timezone')
    delta = dt.astimezone(timezone.utc) - datetime(1970, 1, 1, tzinfo=timezone.utc)
    return (delta.days*86400 + delta.seconds)*10**9 + delta.microseconds*1000


def analyze(report, source):
    require(report['source_sha'] == source and report['production_authorized'] is False, 'source or authority mismatch')
    require(report['classification'] == 'V3_CAPACITY_REAL_AI_CAMPAIGN' and report['model_reviews_concurrent'] is False, 'wrong campaign type')
    cases = report['cases'] + report['negative_cases'] + report['recurrences']
    require(len(cases) == 9 and len({c['original_run_id'] for c in cases}) == 9, 'invalid run inventory')
    require(len({c['review']['review_id'] for c in cases}) == 9, 'duplicate review')
    for key, status in (('cases','RECOVERED'), ('negative_cases','ESCALATED'), ('recurrences','ADVISORY_ONLY')):
        require(len(report[key]) == 3 and {c['incident_type'] for c in report[key]} == FAMILIES and all(c['status'] == status for c in report[key]), 'invalid episode inventory')
    roles = {role: [] for role in ('ANALYST', 'CRITIC')}
    for c in cases:
        review = c['review']; saved = review['receipt']; handoff = review['handoff']; rec = saved['record']; dec = handoff['decision']
        require(digest(rec) == saved['receipt_sha256'] and digest(dec) == handoff['decision_sha256'] and dec['receipt_sha256'] == saved['receipt_sha256'], 'invalid review binding')
        require(rec['review_id'] == dec['review_id'] == review['review_id'] and c['original_run_id'] in rec['run_ids'] and dec['run_ids'] == rec['run_ids'], 'foreign review')
        require(rec['production_authorized'] is False and dec['production_authorized'] is False and dec['action_authorized'] is False, 'unsafe review')
        inv = rec['invocations']; require([i['role'] for i in inv] == ['ANALYST', 'CRITIC'], 'unexpected invocation inventory')
        for i in inv:
            require(i['status'] == 'VALIDATED' and i['request_count'] == 1 and i['retry_count'] == 0 and i['usage_source'] == 'provider_reported', 'invalid invocation')
            require(type(i['latency_ms']) in (int,float) and math.isfinite(i['latency_ms']) and i['latency_ms'] > 0, 'invalid latency')
            require(all(type(i[k]) is int and i[k] >= 0 for k in ('prompt_tokens','completion_tokens','total_tokens')) and i['prompt_tokens']+i['completion_tokens']==i['total_tokens'], 'invalid tokens')
            roles[i['role']].append(i)
    rows = report['temporal_overlap']['runs']; require(len(rows) == 3 and len({r['run_id'] for r in rows}) == 3, 'invalid history inventory')
    history = {r['run_id']:r for r in rows}; require(set(history) == {c['original_run_id'] for c in report['cases']}, 'foreign history')
    result = []
    for c in report['cases']:
        rid = c['original_run_id']; row = history[rid]; v = c['verification']; rev = c['review']['receipt']['record']; q = c['dispatch_journal']
        require(row['receipt_sha256'] == v['receipt_sha256'] == c['receipt_sha256'] and row['history_sha256'] == digest(c['temporal']) == q['history_sha256'] and digest(v) == q['verification_sha256'] and q['review_sha256'] == c['review']['receipt']['receipt_sha256'], 'history or verification mismatch')
        require(v['original_run_id'] == rid and q['run_id'] == rid and v['status'] == q['state'] == 'RECOVERED' and v['production_authorized'] is False, 'wrong recovery scope')
        t = row['event_time_ns']; require(set(t) == set(EVENTS) and all(type(t[k]) is str and re.fullmatch(r'[1-9][0-9]{9,21}',t[k]) for k in EVENTS),'bad event times')
        stamps = [int(t[k]) for k in EVENTS]; require(stamps == sorted(stamps), 'unordered history')
        fault = epoch_ns(v['measurements']['fault']['at']); reviewed = epoch_ns(rev['recorded_at']); refresh = epoch_ns(c['fresh_observation']['measured_at']); after = epoch_ns(v['measurements']['after']['at'])
        start, end = stamps[0], stamps[-1]
        require(fault <= reviewed <= refresh <= start <= end <= after, 'cross-service clocks or receipt order inconsistent')
        sec = lambda ns: round(ns/1e9,6)
        result.append({'family':c['incident_type'],'run_id':rid,'fault_to_after_s':sec(after-fault), 'fault_to_review_s':sec(reviewed-fault),'review_to_workflow_s':sec(start-reviewed), 'workflow_s':sec(end-start), 'workflow_to_after_s':sec(after-end), 'analyst_s':round(rev['invocations'][0]['latency_ms']/1000,6),'critic_s':round(rev['invocations'][1]['latency_ms']/1000,6)})
    totals = {role:sum(i['latency_ms'] for i in v) for role,v in roles.items()}
    return {'source_sha':source,'classification':'OFFLINE_LAB_LATENCY_DECOMPOSITION','production_authorized':False,'model_reviews_concurrent':False,'invocations':sum(map(len,roles.values())),'role_median_s':{r:round(median(i['latency_ms'] for i in v)/1000,6) for r,v in roles.items()},'role_total_s':{r:round(t/1000,6) for r,t in totals.items()},'critic_share_model_latency_pct':round(100*totals['CRITIC']/sum(totals.values()),2),'cases':result,'limitations':['provider latency is reported end-to-end HTTP latency, not inference-only','cross-service UTC durations are indicative','no new model run, no causal or production MTTR claim']}


def audit(path, expected_hash, source):
    require(re.fullmatch(r'[a-f0-9]{64}',expected_hash) and re.fullmatch(r'[a-f0-9]{40}',source),'exact hashes required')
    require(Path(path).stat().st_size <= 64*1024**2,'archive too large')
    require(hashlib.sha256(Path(path).read_bytes()).hexdigest()==expected_hash,'archive hash mismatch')
    with ZipFile(path) as z:
        require(sum(i.file_size for i in z.infolist())<=128*1024**2,'expanded archive too large')
        require(z.testzip() is None,'archive CRC failed')
        names=[n for n in z.namelist() if n in ('capacity-real-ai.json','capacity-oci-real-ai.json')]
        require(len(names)==1,'ambiguous campaign report')
        return analyze(json.loads(z.read(names[0])),source)


if __name__ == '__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('archive');p.add_argument('sha256');p.add_argument('source_sha');a=p.parse_args()
    print(json.dumps(audit(a.archive,a.sha256,a.source_sha),indent=2,sort_keys=True))
