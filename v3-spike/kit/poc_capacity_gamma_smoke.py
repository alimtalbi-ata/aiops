"""CI-only actual installed capacity GAMMA launcher and real advisory readback."""
import contextlib,json,os,re,selectors,signal,subprocess,sys,time
from pathlib import Path
from datetime import datetime,timezone
from urllib.request import Request,build_opener,ProxyHandler
from capacity_client_advisory import running_profile,SPECS
from dual_model_advisory import NoRedirect
from lab_capacity_fixtures import CapacityFixture
from pocctl import require,private

HERE=Path(__file__).resolve().parent
RESOURCES={'CPU_SATURATION':'NODE-CI-ENT-LINUX-PAR',
           'DISK_CAPACITY':'NODE-CI-ENT-STORAGE-PAR',
           'DB_CONNECTION_SATURATION':'NODE-CI-ENT-DB-PAY'}

@contextlib.contextmanager
def gamma(ctl,*,with_origin=False):
    proc=subprocess.Popen([sys.executable,str(HERE/'pocctl.py'),'capacity-gamma','--orchestration'],
        cwd=HERE,env=ctl.env,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
        text=True,start_new_session=True)
    try:
        with selectors.DefaultSelector() as selector:
            selector.register(proc.stdout,selectors.EVENT_READ)
            require(bool(selector.select(90)),'GAMMA startup timeout')
            line=proc.stdout.readline().strip()
        match=re.fullmatch(r'POC GAMMA: (http://127\.0\.0\.1:[0-9]{4,5})',line)
        require(match is not None,'GAMMA startup failed')
        origin=match.group(1)
        opener=build_opener(ProxyHandler({}),NoRedirect())
        def call(path,payload=None):
            req=Request(origin+path,data=None if payload is None else json.dumps(payload).encode(),
                        headers={'Origin':origin,'Content-Type':'application/json'})
            with opener.open(req,timeout=265 if path.endswith('/ai-review') else 30) as resp:
                data=resp.read(1048577)
                require(len(data)<=1048576,'GAMMA response bound')
                return json.loads(data)
        status=call('/api/v1/ai-runtime/status')
        require(status['enabled'] is True and status['production_authorized'] is False
                and status['operational_decision']=='DENY','runtime unavailable')
        yield (call,origin) if with_origin else call
    finally:
        try:os.killpg(proc.pid,signal.SIGTERM)
        except ProcessLookupError:pass
        try:proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid,signal.SIGKILL);proc.wait(timeout=10)
        proc.stdout.close()

def qualify(ctl):
    require(os.environ.get('GITHUB_ACTIONS')=='true' and os.environ.get('RUNNER_ENVIRONMENT')=='github-hosted'
        and str(ctl.root)=='/tmp/aiops-v3-ci','CI scope')
    product,config,attestations=running_profile(ctl)
    before=ctl._capacity_binding(ctl._capacity_inventory('running'))
    with gamma(ctl) as call,contextlib.ExitStack() as stack:
        targets={kind:stack.enter_context(CapacityFixture(kind,orchestrated=True,model_review=True))
                 for kind in RESOURCES}
        def sample(target,phase):
            observed=datetime.now(timezone.utc)
            return {'phase':phase,'probe':target.probe(),'measured_at':observed.isoformat(),
                    'stamp':observed.strftime('%Y-%m-%dT%H:%M:%SZ')}
        baselines={kind:sample(target,'baseline') for kind,target in targets.items()}
        time.sleep(1.05)
        for target in targets.values():target.inject()
        faults={kind:sample(target,'fault') for kind,target in targets.items()}
        cases=[]
        for kind,target in targets.items():
            rows=[]
            for record in (baselines[kind],faults[kind]):
                msg=json.dumps({'classification':target.classification,'phase':record['phase'],
                    'probe':record['probe'],'measured_at':record['measured_at']},sort_keys=True,separators=(',',':'))
                require(len(msg)<=256,'measurement bound')
                rows.append({'id':'client-gamma-'+target.target_id+'-'+record['phase'],'kind':'event',
                    'source':'lab-client-gamma-probe','resource':RESOURCES[kind],'tenant':'synthetic-demo',
                    'synthetic':True,'severity':'critical' if record['phase']=='fault' else 'warning',
                    'enterprise':{'asset_id':RESOURCES[kind],'occurred_at':record['stamp'],'message':msg}})
            persisted=call('/api/v1/ingest/create',rows)
            run=persisted['core']['run']
            require(run['mode']=='DEMO' and len(persisted['stored_evidence'])==2,'ingestion binding')
            cases.append({'incident_type':kind,'run_id':run['run_id'],'incident_id':run['incident_id'],
                          'evidence':persisted['stored_evidence']})
        ids=sorted(c['run_id'] for c in cases)
        payload={'run_ids':ids,'window_seconds':120}
        history=call('/api/v1/enterprise-correlation/historical',payload)
        expected={e['evidence_id']:(c['run_id'],e['payload_hash']) for c in cases for e in c['evidence']}
        refs=[ref for group in history['groups'] for item in group['signals'] for ref in item['evidence_refs']]
        require(len(set(ids))==3 and len(refs)==len(expected)==6
                and {e['evidence_id']:(e['run_id'],e['payload_hash']) for e in refs}==expected
                and history['candidate_count']>0 and history['causality_established'] is False,'historical binding')
        review=call('/api/v1/enterprise-correlation/ai-review',payload)
        assessment=review['assessment']
        invocations=assessment['invocations']
        require(review['run_ids']==ids and review['production_authorized'] is False
                and review['operational_decision']=='DENY' and assessment['state'] in ('UNKNOWN','DISPUTED')
                and 1<=len(invocations)<=2 and all(v['status']=='VALIDATED' for v in invocations)
                and [v['model'] for v in invocations]==[v[0] for v in SPECS[:len(invocations)]],
                'advisory review failed')
        request={'run_ids':ids,'review_id':review['review_id']}
        decision=call('/api/v1/ai-decision',request)
        require(decision['action_authorized'] is False and decision['inference_performed'] is False,
                'readback authority')
        for kind,target in targets.items():
            require(target.attempts==0 and target.probe()==faults[kind]['probe'],'unexpected fault mutation')
    with gamma(ctl) as call:
        require(call('/api/v1/ai-decision',request)==decision,'launcher reopen changed decision')
    require(ctl._capacity_binding(ctl._capacity_inventory('running'))==before,'runtime identity changed')
    return {'classification':'SOURCE_CAPACITY_GAMMA_REAL_ADVISORY','source_sha':os.environ['GITHUB_SHA'],
        'result':'PASS','run_ids':ids,'evidence_count':6,'review_id':review['review_id'],
        'review_sha256':review['receipt_sha256'],'decision_sha256':decision['decision_sha256'],
        'review_state':assessment['state'],'model_attestations':attestations,'invocations':invocations,
        'launcher_reopen_verified':True,'faults_still_present_at_review':True,'worker_submissions':0,
        'action_attempts':0,'production_authorized':False,'runtime_qualified':False}
