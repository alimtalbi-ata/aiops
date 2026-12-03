"""Read-only KPI extraction for the exact archived #1034 LAB campaign."""
import hashlib,json,math,statistics,zipfile,sys,copy
from datetime import datetime
SOURCE='09627e9e7962d47f56ca4f5b185196c1f2262e77'
ARCHIVE='c626df97c895e810db8b2783c13150dbad925c49880694b6a4bb203364a7d974'
FAMILIES={'CPU_SATURATION','DISK_CAPACITY','DB_CONNECTION_SATURATION'}
def need(ok,msg):
    if not ok: raise ValueError(msg)
def digest(x): return hashlib.sha256(json.dumps(x,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()
def dt(x):
    t=datetime.fromisoformat(x);need(t.utcoffset() is not None,'timezone');return t

def seconds(a,b):
    v=(dt(b)-dt(a)).total_seconds();need(v>=0,'reversed time');return v

def extract(d,r):
    need(d['source_sha']==r['source_sha']==SOURCE and d['production_authorized'] is r['production_authorized'] is False,'source/authority')
    need(d['result']=='PASS_CONDITIONAL_CAMPAIGN' and r['result']=='PASS','result')
    rb={x['run_id']:x for x in r['cases']};need(len(rb)==len(r['cases'])==9,'readback inventory')
    times={x['run_id']:x for x in d['temporal_overlap']['runs']};need(len(times)==len(d['temporal_overlap']['runs'])==3,'temporal inventory')
    rows=[];seen=set();intervals=[]
    for group,status in [('cases','RECOVERED'),('negative_cases','ESCALATED'),('recurrences','ADVISORY_ONLY')]:
        need(len(d[group])==3 and {x['incident_type'] for x in d[group]}==FAMILIES,'family coverage')
        for c in d[group]:
            rid=c['original_run_id'];b=rb[rid];rev=c['review']['receipt'];record=rev['record'];det=c['detection'];good=status=='RECOVERED'
            need(rid not in seen and c['status']==b['status']==status and c['incident_type']==b['incident_type'],'episode identity');seen.add(rid)
            need(rid in record['run_ids'] and record['review_id']==b['review_id'] and digest(record)==rev['receipt_sha256'] and digest(det)==b['detection_sha256'],'review/detection binding')
            need(c['worker_submissions']==c['action_attempts']==int(good),'worker count')
            calls=record['invocations'];need([v['role'] for v in calls]==['ANALYST','CRITIC'],'roles')
            for v in calls:
                need(v['status']=='VALIDATED' and v['usage_source']=='provider_reported' and v['retry_count']==0 and v['request_count']==1,'invocation scope')
                need(type(v['latency_ms']) in (int,float) and math.isfinite(v['latency_ms']) and v['latency_ms']>=0,'latency')
                need(all(type(v[k]) is int and v[k]>=0 for k in ('prompt_tokens','completion_tokens','total_tokens')) and v['total_tokens']==v['prompt_tokens']+v['completion_tokens'],'tokens')
            f=det['fault_windows'];need(len(f)==2 and all(x['t']==det['target_id'] for x in f),'fault samples')
            row={'run_id':rid,'family':c['incident_type'],'status':status,'fault_sample_interval_s':seconds(f[0]['at'],f[-1]['at']),'last_fault_to_review_record_s':seconds(f[-1]['at'],record['recorded_at']),'analyst_ms':calls[0]['latency_ms'],'critic_ms':calls[1]['latency_ms'],'tokens':sum(v['total_tokens'] for v in calls),'worker_submissions':c['worker_submissions'],'last_fault_to_verified_after_s':None,'activity_s':None,'workflow_s':None,'measurements':None}
            if good:
                v=c['verification'];h=c['temporal'];t=times[rid];m=v['measurements'];e=t['event_time_ns']
                need(digest(v)==b['verification_sha256'] and digest(h)==b['history_sha256']==t['history_sha256'] and c['receipt_sha256']==v['receipt_sha256']==h['receipt_sha256']==t['receipt_sha256'],'verify/history link')
                need(m['fault']==f[-1] and m['after']['t']==det['target_id'] and m['after']['a']==c['receipt_sha256'] and v['status']=='RECOVERED','probe link')
                order=[int(e[k]) for k in ('workflow_started','activity_scheduled','activity_started','activity_completed','workflow_completed')];need(all(a<=b for a,b in zip(order,order[1:])),'temporal ordering')
                row.update(last_fault_to_verified_after_s=seconds(f[-1]['at'],m['after']['at']),activity_s=(order[3]-order[2])/1e9,workflow_s=(order[4]-order[0])/1e9,measurements={k:m[k]['m'] for k in ('baseline','fault','after')});intervals.append((order[2],order[3]))
            rows.append(row)
    need(seen==set(rb) and set(times)=={x['run_id'] for x in rows if x['status']=='RECOVERED'},'coverage')
    overlap=max(0,min(b for a,b in intervals)-max(a for a,b in intervals));need(overlap==d['temporal_overlap']['activity']['all_overlap_ns'],'overlap')
    return {'classification':'ARCHIVED_LAB_KPI_ONLY','source_sha':SOURCE,'archive_sha256':ARCHIVE,'rows':rows,'totals':{'episodes':len(rows),'tokens':sum(x['tokens'] for x in rows),'analyst_mean_ms':statistics.mean(x['analyst_ms'] for x in rows),'critic_mean_ms':statistics.mean(x['critic_ms'] for x in rows),'activity_overlap_s':overlap/1e9},'mttd':'NOT_MEASURED','mttr':'NOT_MEASURED','causality_established':False,'production_authorized':False}

def load(p):
    with open(p,'rb') as f: need(hashlib.file_digest(f,'sha256').hexdigest()==ARCHIVE,'archive digest')
    with zipfile.ZipFile(p) as z:
        need(z.testzip() is None and len(z.namelist())==len(set(z.namelist())),'zip integrity')
        return [json.loads(z.read(n)) for n in ('capacity-oci-real-ai.json','capacity-oci-real-ai-readback.json')]

def selftest(docs):
    mutations=[lambda d,r:d.update(source_sha='0'*40),lambda d,r:d.update(production_authorized=True),lambda d,r:d['cases'][0]['review']['receipt']['record']['invocations'][0].update(total_tokens=0),lambda d,r:d['negative_cases'][0].update(worker_submissions=1),lambda d,r:r['cases'][0].update(verification_sha256='0'*64),lambda d,r:d['temporal_overlap']['runs'][0]['event_time_ns'].update(activity_completed='0'),lambda d,r:d['temporal_overlap']['activity'].update(all_overlap_ns=0),lambda d,r:d['cases'][0]['detection']['fault_windows'].reverse()]
    for m in mutations:
        d,r=copy.deepcopy(docs);m(d,r)
        try:extract(d,r)
        except (ValueError,KeyError):continue
        raise ValueError('mutation accepted')
    return len(mutations)
if __name__=='__main__':
    docs=load(sys.argv[1]);report=extract(*docs);report['negative_tests_rejected']=selftest(docs);print(json.dumps(report,indent=2,sort_keys=True))
