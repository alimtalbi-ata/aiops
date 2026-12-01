"""One-shot source LAB demonstration on a dedicated attested rootless client.

This is not a continuous incident service, production permission, or OCI release.
All targets are existing bounded fixtures. No caller-supplied target, command,
endpoint, image or source SHA is accepted. Failed attempts are not replayed.
"""
import json,os,re,sqlite3,stat,subprocess,tempfile
from contextlib import closing
from pathlib import Path
from pocctl import require,private,CapacityActivationError
from capacity_client_advisory import running_profile
from capacity_client_models import status_models

HERE=Path(__file__).resolve().parent
REPO=HERE.parents[1]
FAMILIES={'CPU_SATURATION','DISK_CAPACITY','DB_CONNECTION_SATURATION'}
STATE='/lab-state'

def archive_client_source(ctl,sha,archive):
    # Lifecycle.command runs from the kit directory. Git archive interprets
    # pathspecs relative to cwd, so explicitly anchor to the source root.
    ctl.command(['git','-C',str(REPO),'archive','--format=tar',sha,'--',
                 'app/policy','v3-spike/vertical','v3-spike/qa',
                 'v3-spike/kit/capacity-client-lab.Dockerfile'],
                stdout=archive,stderr=subprocess.PIPE,timeout=60)
    archive.seek(0)


def prior_reviews(root):
    from ai_invocation_ledger import InvocationLedger
    db=root/'enterprise-e2'/'world.sqlite3'
    info=db.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_uid==os.getuid() and info.st_nlink==1
            and db.resolve(strict=True)==db,'invalid existing ledger')
    with closing(sqlite3.connect(db.as_uri()+'?mode=ro',uri=True)) as conn:
        conn.execute('PRAGMA query_only=ON')
        tables={row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        require({'ai_invocation_reviews','ai_decision_handoffs'}<=tables,'initial advisory review required')
        ids=[row[0] for row in conn.execute('SELECT review_id FROM ai_invocation_reviews ORDER BY review_id LIMIT 101')]
        require(1<=len(ids)<=100 and len(set(ids))==len(ids),'bounded existing advisory reviews required')
        require(conn.execute('SELECT COUNT(*) FROM ai_decision_handoffs').fetchone()[0]==len(ids),'prior handoff count')
        require('measured_resolution_memory' not in tables or
                conn.execute('SELECT COUNT(*) FROM measured_resolution_memory').fetchone()[0]==0,'fresh demo Learn store required')
    ledger=InvocationLedger(str(root))
    return {ident:{'receipt_sha256':ledger.read(ident)['receipt_sha256'],
                   'decision_sha256':ledger.read_decision(ident)['decision_sha256']} for ident in ids}

def verify_concurrent_report(report,reread=None):
    """Client-side receipt consistency; server history is re-read in the runner."""
    from enterprise_context import digest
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

def run_demo(ctl):
    phase=['PRECHECK']
    try:
        return _run_demo(ctl,phase)
    except (OSError,ValueError,KeyError,TypeError,RuntimeError,AssertionError,subprocess.SubprocessError):
        raise CapacityActivationError('CAPACITY_DEMO_'+phase[0]) from None

def _run_demo(ctl,phase):
    require(ctl.orchestration,'orchestration required')
    ctl.installed()
    # Dedicated client entrypoint; never impersonate a GitHub-hosted CI runner.
    require(not any(k in ctl.env for k in ('GITHUB_ACTIONS','RUNNER_ENVIRONMENT','GITHUB_SHA')),
            'client demo requires no CI execution flags')
    phase[0]='SOURCE'
    sha=ctl.command(['git','-C',str(REPO),'rev-parse','HEAD'],capture_output=True,text=True,timeout=10).stdout.strip()
    require(re.fullmatch(r'[a-f0-9]{40}',sha) is not None,'source identity')
    require(not ctl.command(['git','-C',str(REPO),'status','--porcelain','--untracked-files=normal'],
        capture_output=True,text=True,timeout=20).stdout.strip(),'clean source checkout required')
    phase[0]='STATE'
    for name in ('capacity-resume.pending','capacity-resume.verified.json'):
        private(ctl.root/name)
    for name in ('capacity-reopen.pending','capacity-reopen.verified.json','capacity-client-autonomy.pending.json',
                 'capacity-client-autonomy.verified.json','capacity-real-ai','capacity-client-proof'):
        require(not (ctl.root/name).exists() and not (ctl.root/name).is_symlink(),'demo already attempted')
    private(ctl.root/'enterprise-e2',directory=True)
    phase[0]='LEDGER'
    prior=prior_reviews(ctl.root)
    phase[0]='PROFILE'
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
    env={**{k:v for k,v in ctl.env.items() if not k.startswith('V3_CAPACITY_')},**roles,
        'V3_LAB_TOKEN':token,'AIOPS_INTERNAL_TOKEN':token,
        'AIOPS_LAB_AUTONOMY_PROFILE':'CAPACITY_DISPOSABLE_LAB_V1',
        'V3_CLIENT_SOURCE_SHA':sha,'V3_ROOT':STATE}
    from capacity_profile_contract import ROLES
    require(set(roles)=={'V3_CAPACITY_'+r+'_TOKEN' for r in ROLES}
            and len(set([token,*roles.values()]))==6,'invalid roles')
    base='aiops-v3-client-worker:'+sha
    image='aiops-v3-client-demo:'+sha
    phase[0]='MODELS'
    managed=status_models(ctl)
    phase[0]='INVENTORY'
    model_ids={role:managed['model_containers']['v3-client-advisory-'+role] for role in ('a','c')}
    require(set(docker(['ps','-aq','--no-trunc']).split())=={
        *[row['Id'] for row in rows.values()],*model_ids.values()},'unexpected dedicated daemon inventory')
    # Build only the exact committed source, never arbitrary untracked files.
    phase[0]='BUILD_BASE'
    docker(['tag',worker,base])
    require(inspect(base,'image')['Id']==worker,'base identity')
    phase[0]='BUILD_ARCHIVE'
    with tempfile.TemporaryFile(dir=ctl.root) as archive:
        archive_client_source(ctl,sha,archive)
        phase[0]='BUILD_IMAGE'
        subprocess.run(['docker','build','--pull=false','--network','none','-f','v3-spike/kit/capacity-client-lab.Dockerfile',
            '--build-arg','WORKER_BASE='+base,'--build-arg','SOURCE_SHA='+sha,'-t',image,'-'],
            cwd=REPO,env=ctl.env,stdin=archive,capture_output=True,check=True,timeout=300)
    phase[0]='BUILD_VERIFY'
    runner=inspect(image,'image')
    image_id=runner['Id']
    labels=runner['Config']['Labels']
    require(re.fullmatch(r'sha256:[a-f0-9]{64}',image_id) is not None
            and labels['org.opencontainers.image.revision']==sha
            and labels['io.aiops.scope']=='CAPACITY_CLIENT_DISPOSABLE_LAB_ONLY'
            and runner['Config']['Entrypoint']==['python','/lab/qa/capacity_client_runner.py'],
            'runner identity')
    phase[0]='BINDING'
    receipt_root=ctl.root/'capacity-real-ai'
    proof_root=ctl.root/'capacity-client-proof'
    for path in (receipt_root,proof_root):
        path.mkdir(mode=0o700,exist_ok=False);private(path,directory=True)
    private(ctl.root/'enterprise-e2',directory=True)
    require((ctl.root/'enterprise-e2'/'world.sqlite3').is_file(),'canonical ledger missing')
    marker='capacity-client-autonomy.pending.json'
    ctl._capacity_write_once(marker,{'classification':'SOURCE_CLIENT_DEMO_ATTEMPTED','source_sha':sha,
                                    'worker_image_id':worker,'runner_image_id':image_id,'project':ctl.project})
    names=('V3_CLIENT_SOURCE_SHA','V3_ROOT','V3_LAB_TOKEN','AIOPS_INTERNAL_TOKEN','AIOPS_LAB_AUTONOMY_PROFILE',*roles)
    common=['--network',backend,'--cap-drop','ALL','--security-opt','no-new-privileges',
            '--read-only','--tmpfs','/tmp:rw,noexec,nosuid,nodev,size=64m',
            '--label','io.aiops.client-project='+ctl.project,
            '--mount','type=bind,src='+str(receipt_root)+',dst='+STATE+'/capacity-real-ai',
            '--mount','type=bind,src='+str(ctl.root/'enterprise-e2')+',dst='+STATE+'/enterprise-e2',
            '--mount','type=bind,src='+str(ctl.root/marker)+',dst=/client-binding.json,readonly']
    def run_owned(name,extra,tail):
        read_only=tail==['readback']
        selected=tuple(k for k in names if not k.startswith('V3_CAPACITY_')
                       or k=='V3_CAPACITY_READBACK_TOKEN') if read_only else names
        credential_args=[arg for key in selected for arg in ('-e',key)]
        run_env={k:v for k,v in env.items() if not k.startswith('V3_CAPACITY_') or k in selected}
        stage='READBACK' if read_only else 'PUBLISH'
        phase[0]=stage+'_CREATE'
        cid=docker(['create','--name',name,*common,*credential_args,*extra,image_id,*tail],env=run_env)
        require(re.fullmatch(r'[a-f0-9]{64}',cid) is not None,'runner container identity')
        try:
            phase[0]=stage+'_INSPECT'
            row=inspect(cid)
            require(row['Image']==image_id and not row['HostConfig'].get('PortBindings')
                and row['HostConfig']['NetworkMode']==backend
                and not row['HostConfig']['Privileged'] and row['HostConfig']['ReadonlyRootfs']
                and row['Config']['Labels']['io.aiops.client-project']==ctl.project,'runner network scope')
            supplied={item.split('=',1)[0] for item in row['Config']['Env']}
            require(not supplied.intersection({'GITHUB_ACTIONS','RUNNER_ENVIRONMENT','GITHUB_SHA'}),'CI flag leakage')
            require({k for k in supplied if k.startswith('V3_CAPACITY_')}==
                    ({'V3_CAPACITY_READBACK_TOKEN'} if read_only else set(roles)),'role leakage')
            expected={STATE+'/capacity-real-ai':(str(receipt_root),True),
                      STATE+'/enterprise-e2':(str(ctl.root/'enterprise-e2'),True),
                      '/client-binding.json':(str(ctl.root/marker),False)}
            if read_only:expected['/proof/capacity-real-ai.json']=(str(proof_root/'capacity-real-ai.json'),False)
            require({v['Destination']:(v['Source'],v['RW']) for v in row['Mounts'] if v['Type']=='bind'}==expected
                    and all(v['Type'] in ('bind','tmpfs') for v in row['Mounts']),'runner mount scope')
            phase[0]=stage+'_EXECUTE'
            try:
                raw=docker(['start','-a',cid],timeout=1400,env=run_env)
            except subprocess.CalledProcessError as exc:
                # Forward only a fixed allowlisted diagnostic from the runner.
                match=re.fullmatch(r'CAPACITY_RUNNER_(BINDING|STORES|IMPORTS|ROLES|RELAYS|CAMPAIGN)\s*',exc.stderr or '')
                if match:phase[0]=stage+'_'+match.group(1)
                raise
            phase[0]=stage+'_RESULT'
            return json.loads(raw)
        finally:
            docker(['rm','-f',cid])
    connected=[]
    phase[0]='ATTACH'
    try:
        for role,ident in model_ids.items():
            docker(['network','connect','--alias','v3-capacity-ai-'+role,backend,ident])
            connected.append(ident)
        net=inspect(backend,'network')
        require(net['Internal'] is True and set(net['Containers'])=={
            *[row['Id'] for row in rows.values() if backend in row['NetworkSettings']['Networks']],
            *model_ids.values()},'unexpected backend membership')
        phase[0]='PUBLISH'
        report=run_owned('capacity-target',['--network-alias','capacity-target'],['publish'])
        write_private(proof_root/'capacity-real-ai.json',report)
    finally:
        # Attempt every owned detachment even when an earlier detach fails.
        # Never retry the action or disconnect unrelated containers.
        failed=False
        for ident in reversed(connected):
            try:
                docker(['network','disconnect',backend,ident])
            except (OSError,ValueError,subprocess.SubprocessError):
                failed=True
        if failed:
            phase[0]='DETACH'
            raise ValueError('owned network cleanup failed')
    phase[0]='VERIFY'
    ctl._capacity_network(ctl._capacity_inventory('running'))
    verify_concurrent_report(report)
    require(report['source_sha']==sha and report['result']=='PASS_CONDITIONAL_CAMPAIGN'
            and report['production_authorized'] is False
            and report['recovered']==report['learned']==3 and report['negative_escalated']==3
            and {c['incident_type'] for c in report['cases']}==FAMILIES
            and {c['incident_type'] for c in report['negative_cases']}==FAMILIES
            and report['prior_reviews']==prior,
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
    phase[0]='RESTART'
    ctl.stop()
    stopped=ctl._capacity_inventory('exited')
    ctl._capacity_network(stopped)
    require(ctl._capacity_binding(stopped)==before,'post-action stopped identity mismatch')
    reopened=ctl.capacity_reopen()
    require(reopened['result']=='PASS' and reopened['containers_preserved']==9
            and reopened['services_healthy']==9 and reopened['actions_submitted']==0,'post-action restart mismatch')
    phase[0]='READBACK'
    reread=run_owned('capacity-client-readback',
        ['-v',str(proof_root/'capacity-real-ai.json')+':/proof/capacity-real-ai.json:ro'],['readback'])
    write_private(proof_root/'capacity-real-ai-readback.json',reread)
    require(reread['result']=='PASS' and reread['recovered']==reread['learned']==3
            and reread['prior_reviews_preserved']==len(prior) and reread['inference_performed'] is False
            and reread['workflow_submissions']==0,'readback mismatch')
    concurrency=verify_concurrent_report(report,reread)
    phase[0]='FINAL'
    after=ctl._capacity_inventory('running');ctl._capacity_network(after)
    require(ctl._capacity_binding(after)==before,'installed runtime identity changed')
    require(status_models(ctl)==managed,'managed models changed')
    result={'classification':'SOURCE_CLIENT_BOUNDED_DEMO','source_sha':sha,'result':'PASS',
        'worker_image_id':worker,'runner_image_id':image_id,'installed_containers_preserved':9,
        'prior_reviews_preserved':len(prior),'recovered':3,'learned':3,'negative_escalated':3,
        'readback_without_inference_or_submission':True,'post_action_stack_restart':reopened,
        'owner_removed':True,'source_bound_runner':True,'ci_execution_flags_used':False,
        'concurrency':concurrency,
        'production_authorized':False,'oci_distribution_qualified':False}
    ctl._capacity_write_once('capacity-client-autonomy.verified.json',result)
    return result
