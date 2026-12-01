"""CI-only qualification of autonomy on the *same* installed client LAB.

Reuse the existing guarded campaign runner; no production launcher or arbitrary
target, no host/shell command supplied by an incident or a model.
"""
import json,os,re,subprocess,sys
from pathlib import Path
from pocctl import require,private
from capacity_client_advisory import running_profile
from poc_capacity_gamma_smoke import gamma
from model_attestation import IMAGE
from enterprise_context import digest
from enterprise_clock import EnterpriseClock

HERE=Path(__file__).resolve().parent
REPO=HERE.parents[1]
FAMILIES={'CPU_SATURATION','DISK_CAPACITY','DB_CONNECTION_SATURATION'}

def qualify_autonomy(ctl,advisory):
    require(os.environ.get('GITHUB_ACTIONS')=='true' and os.environ.get('RUNNER_ENVIRONMENT')=='github-hosted'
        and str(ctl.root)=='/tmp/aiops-v3-ci','CI scope')
    sha=os.environ['GITHUB_SHA']
    require(re.fullmatch(r'[a-f0-9]{40}',sha) is not None,'source identity')
    require(ctl.command(['git','rev-parse','HEAD'],capture_output=True,text=True,timeout=10).stdout.strip()==sha,'source mismatch')
    product,config,attestations=running_profile(ctl)
    rows=ctl._capacity_inventory('running')
    before=ctl._capacity_binding(rows)
    worker=rows['worker']['Image']
    backend=ctl.project+'_backend'
    def docker(args,timeout=30,env=None):
        return subprocess.run(['docker',*args],cwd=REPO,env=ctl.env if env is None else env,
            check=True,capture_output=True,text=True,timeout=timeout).stdout.strip()
    def inspect(ident,kind='container'):
        value=json.loads(docker(['inspect','--type',kind,ident]))
        require(isinstance(value,list) and len(value)==1,'inspect identity')
        return value[0]
    def write_private(path,data):
        fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
        with os.fdopen(fd,'w') as stream:
            json.dump(data,stream,sort_keys=True);stream.write('\n');stream.flush();os.fsync(stream.fileno())
        private(path)
    roles=dict(line.split('=',1) for line in (ctl.root/'capacity.env').read_text().splitlines())
    token=dict(line.split('=',1) for line in ctl.envfile.read_text().splitlines())['V3_LAB_TOKEN']
    env={**ctl.env,**roles,'V3_LAB_TOKEN':token,'AIOPS_INTERNAL_TOKEN':token,
        'AIOPS_LAB_AUTONOMY_PROFILE':'CAPACITY_DISPOSABLE_LAB_V1','CAPACITY_REAL_AI':'1',
        'GITHUB_ACTIONS':os.environ['GITHUB_ACTIONS'],'RUNNER_ENVIRONMENT':os.environ['RUNNER_ENVIRONMENT'],
        'GITHUB_SHA':sha,'V3_ROOT':str(ctl.root)}
    from capacity_profile_contract import ROLES
    require(set(roles)=={'V3_CAPACITY_'+r+'_TOKEN' for r in ROLES}
            and len(set([token,*roles.values()]))==6,'invalid roles')
    base='aiops-v3-client-worker:'+sha
    image='aiops-v3-client-capacity-lab:'+sha
    docker(['tag',worker,base])
    require(inspect(base,'image')['Id']==worker,'base identity')
    docker(['build','--pull=false','--network','none','-f','v3-spike/kit/capacity-lab.Dockerfile',
            '--build-arg','WORKER_BASE='+base,'--build-arg','SOURCE_SHA='+sha,'-t',image,'.'],timeout=300)
    runner=inspect(image,'image')
    image_id=runner['Id']
    labels=runner['Config']['Labels']
    require(re.fullmatch(r'sha256:[a-f0-9]{64}',image_id) is not None
            and labels['org.opencontainers.image.revision']==sha
            and labels['io.aiops.scope']=='CAPACITY_DISPOSABLE_LAB_ONLY'
            and runner['Config']['Entrypoint']==['python','/lab/qa/capacity_temporal_ci.py'],
            'runner identity')
    model_ids={}
    for role,port in (('a',18134),('c',18135)):
        row=inspect('v3-client-advisory-'+role)
        require(row['State']['Status']=='running' and IMAGE in inspect(row['Image'],'image')['RepoDigests']
                and row['HostConfig']['PortBindings']=={'11434/tcp':[{'HostIp':'127.0.0.1','HostPort':str(port)}]}
                and set(row['NetworkSettings']['Networks'])=={'bridge'}
                and not row['HostConfig']['Privileged'],'model identity or network mismatch')
        model_ids[role]=row['Id']
    receipt_root=ctl.root/'capacity-real-ai'
    proof_root=ctl.root/'capacity-client-proof'
    for path in (receipt_root,proof_root):
        path.mkdir(mode=0o700,exist_ok=False);private(path,directory=True)
    private(ctl.root/'enterprise-e2',directory=True)
    require((ctl.root/'enterprise-e2'/'world.sqlite3').is_file(),'canonical ledger missing')
    marker='capacity-client-autonomy.pending.json'
    ctl._capacity_write_once(marker,{'classification':'CI_CLIENT_AUTONOMY_ATTEMPTED','source_sha':sha,
                                    'worker_image_id':worker,'runner_image_id':image_id})
    names=('GITHUB_ACTIONS','RUNNER_ENVIRONMENT','GITHUB_SHA','V3_ROOT','V3_LAB_TOKEN',
           'AIOPS_INTERNAL_TOKEN','AIOPS_LAB_AUTONOMY_PROFILE','CAPACITY_REAL_AI',*roles)
    common=['--network',backend,'--cap-drop','ALL','--security-opt','no-new-privileges']
    common+=['-v',str(receipt_root)+':'+str(receipt_root),
             '-v',str(ctl.root/'enterprise-e2')+':'+str(ctl.root/'enterprise-e2')]
    def run_owned(name,extra,tail):
        read_only=tail==['readback']
        selected=tuple(k for k in names if not k.startswith('V3_CAPACITY_')
                       or k=='V3_CAPACITY_READBACK_TOKEN') if read_only else names
        credential_args=[arg for key in selected for arg in ('-e',key)]
        run_env={k:v for k,v in env.items() if not k.startswith('V3_CAPACITY_') or k in selected}
        cid=docker(['create','--name',name,*common,*credential_args,*extra,image_id,*tail],env=run_env)
        require(re.fullmatch(r'[a-f0-9]{64}',cid) is not None,'runner container identity')
        try:
            row=inspect(cid)
            require(row['Image']==image_id and not row['HostConfig'].get('PortBindings')
                and row['HostConfig']['NetworkMode']==backend
                and not row['HostConfig']['Privileged'],'runner network scope')
            if read_only:
                supplied={item.split('=',1)[0] for item in row['Config']['Env']
                          if item.startswith('V3_CAPACITY_')}
                require(supplied=={'V3_CAPACITY_READBACK_TOKEN'},'readback role leakage')
            return json.loads(docker(['start','-a',cid],timeout=1400,env=run_env))
        finally:
            docker(['rm','-f',cid])
    connected=[]
    try:
        for role,ident in model_ids.items():
            docker(['network','connect','--alias','v3-capacity-ai-'+role,backend,ident])
            connected.append(ident)
        net=inspect(backend,'network')
        require(net['Internal'] is True and set(net['Containers'])=={
            *[row['Id'] for row in rows.values() if backend in row['NetworkSettings']['Networks']],
            *model_ids.values()},'unexpected backend membership')
        report=run_owned('capacity-target',['--network-alias','capacity-target'],[])
        write_private(proof_root/'capacity-real-ai.json',report)
    finally:
        for ident in reversed(connected):
            docker(['network','disconnect',backend,ident])
    ctl._capacity_network(ctl._capacity_inventory('running'))
    require(report['source_sha']==sha and report['result']=='PASS_CONDITIONAL_CAMPAIGN'
            and report['production_authorized'] is False
            and report['recovered']==report['learned']==3 and report['negative_escalated']==3
            and {c['incident_type'] for c in report['cases']}==FAMILIES
            and {c['incident_type'] for c in report['negative_cases']}==FAMILIES
            and report['prior_reviews']=={advisory['review_id']:{
                'receipt_sha256':advisory['review_sha256'],'decision_sha256':advisory['decision_sha256']}},
            'autonomous campaign or prior review mismatch')
    require(all(c['worker_submissions']==c['action_attempts']==c['temporal']['attempt']==1
                and c['verification']['status']=='RECOVERED' for c in report['cases']),'recovery mismatch')
    require(all(c['worker_submissions']==c['action_attempts']==0
                and c['policy_http']['http_status']==409 for c in report['negative_cases']),'refusal mismatch')
    require(len(report['recurrences'])==3 and report['reuse_contexts']==3,'Learn recurrence mismatch')
    require(set(p.name for p in receipt_root.glob('ACT-*.json'))=={c['receipt_id']+'.json' for c in report['cases']},
            'unexpected action receipts')
    # The target and model network attachments are gone. Restart the entire
    # installed product, rather than only reopening the GAMMA process.
    ctl.stop()
    stopped=ctl._capacity_inventory('exited')
    ctl._capacity_network(stopped)
    require(ctl._capacity_binding(stopped)==before,'post-action stopped identity mismatch')
    reopened=ctl.capacity_reopen()
    require(reopened['result']=='PASS' and reopened['containers_preserved']==9
            and reopened['services_healthy']==9 and reopened['actions_submitted']==0,'post-action restart mismatch')
    reread=run_owned('capacity-client-readback',
        ['-v',str(proof_root/'capacity-real-ai.json')+':/proof/capacity-real-ai.json:ro'],['readback'])
    write_private(proof_root/'capacity-real-ai-readback.json',reread)
    require(reread['result']=='PASS' and reread['recovered']==reread['learned']==3
            and reread['prior_reviews_preserved']==1 and reread['inference_performed'] is False
            and reread['workflow_submissions']==0,'readback mismatch')
    # Reopen the real client launcher after the owner has been removed.
    visible=[]
    with gamma(ctl,with_origin=True) as (call,origin):
        for case in report['cases']+report['negative_cases']:
            review=case['review']
            decision=call('/api/v1/ai-decision',{'review_id':review['review_id'],'run_ids':review['run_ids']})
            require(decision['decision_sha256']==review['handoff']['decision_sha256']
                    and decision['inference_performed'] is False,'GAMMA decision mismatch')
            ids=[case['original_run_id']]
            if case['status']=='RECOVERED':ids.append(case['comparison_run_id'])
            ids.append(case['fresh_observation']['run_id'])
            for rid in ids:
                expected=[{'case':case['learn']['record'],'case_sha256':case['learn']['case_sha256']}] if (
                    case['status']=='RECOVERED' and rid!=case['fresh_observation']['run_id']) else []
                observed=call('/api/v1/resolution-memory?run_id='+rid)
                require(observed['cases']==expected,'GAMMA Learn mismatch')
                visible.append({'run_id':rid,'learned':bool(expected)})
        # The exact same desktop test used by the component campaign now
        # exercises the real installed client launcher, not a second server.
        sys.path.insert(0,str(HERE.parent/'qa'))
        from capacity_learn_browser import readback_views
        clock=EnterpriseClock(str(ctl.root))
        browser=readback_views(report,clock,call,origin,proof_root/'browser')
        require(browser['result']=='PASS' and browser['source_sha']==sha
                and browser['positive_views']==6 and browser['negative_views']==9
                and browser['inference_performed'] is False
                and {v['run_id']:v['learned_reference_present'] for v in browser['views']}
                    =={v['run_id']:v['learned'] for v in visible},'client browser proof mismatch')
        write_private(proof_root/'capacity-client-browser.json',browser)
    rows_after=ctl._capacity_inventory('running')
    ctl._capacity_network(rows_after)
    require(ctl._capacity_binding(rows_after)==before,'installed runtime identity changed')
    return {'classification':'CI_INSTALLED_CLIENT_CAPACITY_AUTONOMY','source_sha':sha,'result':'PASS',
        'worker_image_id':worker,'runner_image_id':image_id,'installed_containers_preserved':9,
        'prior_advisory_review_preserved':True,'recovered':3,'learned':3,'negative_escalated':3,
        'readback_without_inference_or_submission':True,'gamma_views':visible,
        'post_action_stack_restart':reopened,
        'desktop_browser':{'positive_views':browser['positive_views'],'negative_views':browser['negative_views'],
                           'manifest_sha256':digest(browser)},
        'owner_removed':True,'source_bound_runner':True,'production_authorized':False,
        'client_autonomous_launcher_qualified':False,'oci_distribution_qualified':False}
