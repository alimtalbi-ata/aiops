"""Run the existing bounded client campaign on the verified OCI receiver.

No build, arbitrary targets, host actions or CI flags in the product runner.
Model artifacts are fetched separately, not part of the eleven-image BOM.
"""
import json
import re
import sys
import time
from pathlib import Path
from oci_transport import require
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'qa'))
from audit_worker_history import audit as audit_worker_history, verify_concurrent_report, audit_dispatch_checkpoints

MODEL_IMAGE = 'ollama/ollama@sha256:1514372d3cef7387b6202b253e761d820e00e44b28f268aad5029389d0479e99'
MODELS = (('a','qwen2.5:0.5b-instruct','a8b0c51577010a279d933d14c2a8ab4b268079d44c5c8830c0a93900f1827c67'),
          ('c','qwen2.5:7b-instruct','845dbda0ea48ed749caafd9e6037047aa19acfcfd82e704d7ca97d631a0b697e'))
FAMILIES = {'CPU_SATURATION','DISK_CAPACITY','DB_CONNECTION_SATURATION'}

# Executed as GAMMA's existing nonroot UID in the shared named volume.
WRITE = r"""
import os,pathlib,sys,json
root=pathlib.Path('/audit')
assert os.getuid()==1000 and root.resolve()==root
name=sys.argv[1]
assert name in ('client-binding.json','capacity-oci-report.json')
raw=sys.stdin.buffer.read(8*1024*1024+1)
assert 0<len(raw)<=8*1024*1024 and type(json.loads(raw)) is dict
if name=='client-binding.json':
    (root/'capacity-real-ai').mkdir(mode=0o700,exist_ok=False)
fd=os.open(root/name,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
with os.fdopen(fd,'wb') as f:f.write(raw);f.flush();os.fsync(f.fileno())
"""

def campaign(*,docker,run,inventory,rows,bom,source,expected,project,roles,token,env,root):
    require(project=='v3-capacity-oci-idle-ci' and bom['source_sha']==source,'wrong deployment')
    backend=project+'_backend'
    owned={v['Id'] for v in rows.values() if backend in v['NetworkSettings']['Networks']}
    def inspect(ident,kind='container'):
        value,=json.loads(docker('inspect','--type',kind,ident));return value
    def network(expected_ids):
        value=inspect(backend,'network')
        require(value['Internal'] is True and value['Labels']['com.docker.compose.project']==project
            and set(value.get('Containers') or {})==expected_ids,'backend membership changed')
    network(owned)
    mount,=[m for m in rows['gamma']['Mounts'] if m['Destination']=='/audit']
    require(mount['Type']=='volume' and mount['Name']==project+'_gamma-audit','GAMMA store mismatch')
    ref=bom['images']['capacity-client']['reference']
    image=inspect(ref,'image')
    require(ref in image['RepoDigests'] and image['Config']['Labels']['org.opencontainers.image.revision']==source,
        'runner digest or source mismatch')
    marker={'classification':'OCI_CLIENT_DEMO_ATTEMPTED','source_sha':source,
        'worker_image_id':rows['worker']['Image'],'runner_image_id':image['Id'],'project':project,'bom_sha256':expected}
    marker_raw=json.dumps(marker,sort_keys=True).encode()
    run('exec','-T','postgres','psql','-v','ON_ERROR_STOP=1','-U','aiops','-d','aiops',
        data=(root/'capacity-oci-idle/bundle/sql/poc-seed.sql').read_bytes())
    run('exec','-T','gamma','python','-I','-B','-c',WRITE,'client-binding.json',data=marker_raw)
    models=[]
    def clean_models():
        failed=False
        for cid in reversed(models):
            try:docker('rm','-f','-v',cid,timeout=60)
            except Exception:failed=True
        models.clear()
        require(not failed,'model cleanup failed')
    def execute(mode):
        selected={k:v for k,v in roles.items() if mode=='publish' or k=='V3_CAPACITY_READBACK_TOKEN'}
        variables={**selected,'V3_ROOT':'/lab-state','V3_CLIENT_SOURCE_SHA':source,
            'V3_CLIENT_BOM_SHA256':expected,'V3_LAB_TOKEN':token,'AIOPS_INTERNAL_TOKEN':token,
            'AIOPS_LAB_AUTONOMY_PROFILE':'CAPACITY_DISPOSABLE_LAB_V1'}
        flags=[item for key in variables for item in ('-e',key)]
        args=['docker','create','--name','capacity-target' if mode=='publish' else 'capacity-oci-readback',
            '--network',backend,'--pull','never','--user','1000:1000','--cap-drop','ALL',
            '--security-opt','no-new-privileges','--read-only','--tmpfs','/tmp:rw,noexec,nosuid,nodev,size=64m',
            '--label','io.aiops.client-project='+project,
            '--mount','type=volume,source='+mount['Name']+',target=/lab-state']
        if mode=='publish':args+=['--network-alias','capacity-target']
        # Supply names, not values, on the command line; never print environment.
        import subprocess
        launch_env={k:v for k,v in env.items() if not k.startswith(('V3_','AIOPS_','GITHUB_','RUNNER_'))}
        launch_env.update(variables)
        p=subprocess.run(args+flags+[ref,mode],env=launch_env,cwd=root,
            stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=60)
        require(p.returncode==0,'runner create failed')
        cid=p.stdout.decode().strip()
        require(re.fullmatch(r'[a-f0-9]{64}',cid) is not None,'runner identity')
        try:
            row=inspect(cid);host=row['HostConfig']
            actual=dict(x.split('=',1) for x in row['Config']['Env'])
            require(row['Image']==image['Id'] and row['Config']['Image']==ref and row['Config']['User']=='1000:1000'
                and host['NetworkMode']==backend and host['ReadonlyRootfs'] is True and not host['Privileged']
                and not host.get('PortBindings') and 'ALL' in host['CapDrop']
                and not {'GITHUB_ACTIONS','GITHUB_SHA','RUNNER_ENVIRONMENT'}&set(actual)
                and {k:v for k,v in actual.items() if k.startswith('V3_CAPACITY_')}==selected
                and all(actual.get(k)==v for k,v in variables.items()),'runner confinement')
            mounts=[m for m in row['Mounts'] if m['Type']!='tmpfs']
            require(len(mounts)==1 and mounts[0]['Name']==mount['Name']
                and mounts[0]['Destination']=='/lab-state' and mounts[0]['RW'] is True,'runner volume mismatch')
            p=subprocess.run(['docker','start','-a',cid],env=launch_env,cwd=root,
                stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=1400)
            if p.returncode:
                error=p.stderr.decode(errors='replace').strip()
                if re.fullmatch(r'CAPACITY_RUNNER_(BINDING|STORES|IMPORTS|ROLES|RELAYS|CAMPAIGN)',error):
                    print(error,file=__import__('sys').stderr)
                raise ValueError('OCI campaign runner failed')
            return json.loads(p.stdout)
        finally:docker('rm','-f',cid,timeout=60)
    try:
        docker('pull','--platform','linux/amd64',MODEL_IMAGE,timeout=420)
        model_image=inspect(MODEL_IMAGE,'image')
        require(MODEL_IMAGE in model_image['RepoDigests'] and model_image['Os']=='linux'
            and model_image['Architecture']=='amd64','model image mismatch')
        for role,model,_ in MODELS:
            name='v3-capacity-ai-'+role
            cid=docker('create','--name',name,'--network','bridge','--pull','never','--cap-drop','ALL',
                '--security-opt','no-new-privileges','--label','io.aiops.client-project='+project,
                '-e','OLLAMA_NUM_PARALLEL=1','-e','OLLAMA_MAX_LOADED_MODELS=1','-e','OLLAMA_CONTEXT_LENGTH=4096',
                MODEL_IMAGE).decode().strip()
            require(re.fullmatch(r'[a-f0-9]{64}',cid) is not None,'model container identity')
            models.append(cid);docker('start',cid,timeout=60)
            for attempt in range(60):
                try:docker('exec',cid,'ollama','list',timeout=5);break
                except (ValueError,TimeoutError,__import__('subprocess').SubprocessError):
                    if attempt==59:raise
                    time.sleep(1)
            docker('exec',cid,'ollama','pull',model,timeout=600)
            docker('network','connect','--alias',name,backend,cid)
            docker('network','disconnect','bridge',cid)
            row=inspect(cid)
            require(row['Image']==model_image['Id'] and set(row['NetworkSettings']['Networks'])=={backend}
                and not row['HostConfig'].get('PortBindings') and not row['HostConfig']['Privileged']
                and not any(x.startswith(('V3_','AIOPS_')) for x in row['Config']['Env']),'model isolation')
        network(owned|set(models))
        report=execute('publish')
        require(report['source_sha']==source and report['result']=='PASS_CONDITIONAL_CAMPAIGN'
            and report['production_authorized'] is False and report['fixture_archive_used'] is False
            and report['canonical_ledger'] is True and report['prior_reviews']=={}
            and report['recovered']==report['learned']==report['negative_escalated']==3
            and report['reuse_contexts']==len(report['recurrences'])==3,'campaign outcome')
        verify_concurrent_report(report)
        for field in ('cases','negative_cases','recurrences'):
            require(len(report[field])==3 and {c['incident_type'] for c in report[field]}==FAMILIES,'family coverage')
        require(all(c['worker_submissions']==c['action_attempts']==c['temporal']['attempt']==1 for c in report['cases'])
            and all(c['worker_submissions']==c['action_attempts']==0 and c['workflow_readback']=='NOT_FOUND'
                for c in report['negative_cases']+report['recurrences']),'action counters')
        require([(v['model'],v['manifest_sha256']) for v in report['model_attestations']]==
            [(m,d) for _,m,d in MODELS],'pinned model attestations')
        raw=json.dumps(report,sort_keys=True).encode()
        (root/'capacity-oci-real-ai.json').write_bytes(raw)
        run('exec','-T','gamma','python','-I','-B','-c',WRITE,'capacity-oci-report.json',data=raw)
    finally:clean_models()
    network(owned)
    run('stop','--timeout','20',timeout=180)
    run('up','-d','--no-recreate','--no-build','--pull','never','--wait','--wait-timeout','300',*rows,timeout=360)
    after=inventory()
    require({k:v['Id'] for k,v in after.items()}=={k:v['Id'] for k,v in rows.items()},'product identity changed')
    network(owned)
    reread=execute('readback')
    require(reread['source_sha']==source and reread['result']=='PASS'
        and reread['recovered']==reread['learned']==reread['negative_escalated']==3
        and reread['inference_performed'] is False and reread['workflow_submissions']==0
        and reread['ledger_counts']=={'ai_invocation_reviews':9,'ai_decision_handoffs':9,'measured_resolution_memory':3},
        'readback mismatch')
    (root/'capacity-oci-real-ai-readback.json').write_text(json.dumps(reread,sort_keys=True))
    concurrency=verify_concurrent_report(report,reread)
    lifecycle=audit_dispatch_checkpoints(report,reread)
    worker_proof=audit_worker_history(report,reread,source,strict=True,strict_detection=True)
    require(worker_proof['strict_pass'] is True and worker_proof['worker_history_bound']==3,'unverified Worker histories')
    # Use the installed GAMMA HTTP service, never a second host GAMMA instance.
    import subprocess
    browser_dir=root/'capacity-oci-browser'
    require(not browser_dir.exists(),'browser output already exists')
    browser_env={**env,'PLAYWRIGHT_BROWSERS_PATH':str(root/'chromium'),'PYTHONDONTWRITEBYTECODE':'1'}
    browser_script=Path(__file__).resolve().parents[2]/'qa'/'capacity_oci_browser.py'
    p=subprocess.run([str(root/'browser-venv/bin/python'),str(browser_script),
        str(root/'capacity-oci-real-ai.json'),str(root/'capacity-oci-real-ai-readback.json'),
        source,str(browser_dir)],env=browser_env,cwd=root,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=240)
    require(p.returncode==0,'installed GAMMA browser failed')
    browser=json.loads(p.stdout)
    from capacity_navigation_contract import validate_navigation
    navigation=validate_navigation(report,browser,strict=True)
    require(browser['target']=='INSTALLED_OCI_GAMMA' and browser['source_sha']==source
        and browser['result']=='PASS' and browser['read_only_network'] is True
        and len(browser['views'])+len(browser['recurrence_views'])==18
        and len(browser['operator_views'])==9,'browser proof missing')
    (root/'capacity-oci-browser.json').write_bytes(p.stdout)
    # Reuse the same restored runtime and persisted cases at additional desktop sizes.
    # No Worker, model, owner or action is started by these read-only journeys.
    import hashlib
    def semantic(value):
        if isinstance(value,dict):
            return {k:semantic(v) for k,v in value.items() if k not in ('viewport','screenshot_sha256')}
        if isinstance(value,list):
            return [semantic(v) for v in value]
        return value
    def viewport_proof(report,raw):
        return {'viewport':report['viewport'],'report_sha256':hashlib.sha256(raw).hexdigest(),
                'screenshots':len(report['views'])+len(report['recurrence_views'])+len(report['operator_views']),
                'operator_views':len(report['operator_views']),'same_semantic_projection':True}
    desktop=[viewport_proof(browser,p.stdout)]
    for width,height in ((1366,768),(1920,1080)):
        label=f'{width}x{height}'
        directory=root/f'capacity-oci-browser-{label}'
        require(not directory.exists(),'additional browser output already exists')
        extra=subprocess.run([str(root/'browser-venv/bin/python'),str(browser_script),
            str(root/'capacity-oci-real-ai.json'),str(root/'capacity-oci-real-ai-readback.json'),
            source,str(directory),str(width),str(height)],env=browser_env,cwd=root,
            stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=240)
        require(extra.returncode==0,'installed GAMMA desktop '+label+' failed')
        view=json.loads(extra.stdout)
        require(view['viewport']=={'width':width,'height':height} and semantic(view)==semantic(browser),
                'desktop viewport changed persisted projection')
        (root/f'capacity-oci-browser-{label}.json').write_bytes(extra.stdout)
        desktop.append(viewport_proof(view,extra.stdout))
        require(execute('readback')==reread,'additional browser changed persisted campaign')
    require(execute('readback')==reread,'browser changed persisted campaign')
    require(run('exec','-T','gamma','cat','/audit/client-binding.json')==marker_raw,'binding changed')
    network(owned)
    result={'classification':'V3_OCI_CAPACITY_BOUNDED_CAMPAIGN','result':'PASS',
        'source_sha':source,'bom_sha256':expected,'services_preserved':9,'recovered':3,'learned':3,
        'worker_history':worker_proof,'concurrency':concurrency,'dispatch_lifecycle':lifecycle,'gamma_browser_views':18,'gamma_operator_views':9,'gamma_browser_readback':'PASS','gamma_navigation':navigation,'gamma_desktop_viewports':desktop,
        'negative_escalated':3,'recurrences':3,'model_artifacts_fetched_separately':True,
        'runner_ci_flags_used':False,'checkout_required':False,'product_build':False,
        'readback_inference_performed':False,'readback_workflow_submissions':0,
        'production_authorized':False,'l4_ready':False}
    (root/'capacity-oci-campaign.json').write_text(json.dumps(result,sort_keys=True))
    return result
