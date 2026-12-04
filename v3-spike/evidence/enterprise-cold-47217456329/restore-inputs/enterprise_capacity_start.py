"""Run the verified capacity campaign on a separate project of the guarded LAB daemon."""
import copy
import errno
import time
import json
import os
import re
import runpy
import secrets
import socket
import subprocess
import sys
from pathlib import Path
from enterprise_restore_inputs import SOURCE, pref, require
from enterprise_base_start import project_bom, verify_config, project_inventory, SERVICES, VOLUMES, NETWORKS

PROJECT='v3-capacity-oci-idle-ci'
ROLE_NAMES=('ISSUER','CONSUMER','CONTEXT','READBACK','ACTIVITY')

def verify_graph(cfg,base,bundle,state,validate):
    require(validate(cfg,state,oci=True)['result']=='PASS','capacity contract failed')
    # The signed capacity contract separately verifies the one added policy bind.
    plain=copy.deepcopy(cfg)
    plain['services']['policy'].pop('volumes')
    verify_config(plain,base,bundle,PROJECT)
    gamma=cfg['services']['gamma']
    require(gamma['read_only'] is True and gamma['user']=='1000:1000','gamma confinement')

def verify_roles(name,row,roles):
    actual=dict(x.split('=',1) for x in row['Config']['Env'])
    expected={k:v for k,v in roles.items() if (name=='policy' and not k.endswith('_ACTIVITY_TOKEN'))
              or (name=='worker' and (k.endswith('_ACTIVITY_TOKEN') or k.endswith('_READBACK_TOKEN')))}
    require({k:v for k,v in actual.items() if k.startswith('V3_CAPACITY_')}==expected,'role leakage')
    if name in ('worker','policy'):
        require(actual['AIOPS_LAB_AUTONOMY_PROFILE']=='CAPACITY_DISPOSABLE_LAB_V1','profile missing')
    if name=='worker':
        require(actual['AIOPS_V3_CAPACITY_TARGET']=='http://capacity-target:817','worker target mismatch')

def verify_campaign(report):
    require(report['classification']=='V3_OCI_CAPACITY_BOUNDED_CAMPAIGN' and report['result']=='PASS'
            and report['source_sha']==SOURCE and report['bom_sha256']==pref('bom')
            and report['production_authorized'] is False and report['l4_ready'] is False,'campaign scope')
    require(report['services_preserved']==9 and report['recovered']==report['learned']==report['negative_escalated']==report['recurrences']==3,'campaign coverage')
    require(report['worker_history']['strict_pass'] is True and report['worker_history']['worker_history_bound']==3,'worker histories missing')
    require(report['readback_inference_performed'] is False and report['readback_workflow_submissions']==0 and report['product_build'] is False and report['runner_ci_flags_used'] is False,'unsafe replay or build')
    views=report['gamma_desktop_viewports']
    require(len(views)==3 and {(v['viewport']['width'],v['viewport']['height']) for v in views}=={(1366,768),(1600,1000),(1920,1080)}
            and all(v['screenshots']==27 and v['same_semantic_projection'] is True for v in views),'desktop coverage')
    return report

class CapacityFailure(RuntimeError):
    def __init__(self,phase,error):
        super().__init__('capacity qualification failed')
        self.phase=phase
        self.error_type=type(error).__name__
        self.errno=error.errno if isinstance(error,OSError) else None


def wait_for_port(port=18080,timeout=90,interval=1):
    # No SO_REUSEADDR or SO_REUSEPORT: require the original exclusive bind.
    deadline=time.monotonic()+timeout
    while True:
        try:
            with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as probe:
                probe.bind(('127.0.0.1',port))
            return
        except OSError as exc:
            if exc.errno!=errno.EADDRINUSE or time.monotonic()>=deadline:
                raise
            time.sleep(min(interval,max(0,deadline-time.monotonic())))


def qualify_capacity(root,inputs,bom,images,recheck,retain=False,daemon_id=None):
    stage=['prerequisites']
    try:
        return _qualify_capacity(root,inputs,bom,images,recheck,stage,retain,daemon_id) if retain else _qualify_capacity(root,inputs,bom,images,recheck,stage)
    except Exception as exc:
        raise CapacityFailure(stage[0],exc) from exc


def _qualify_capacity(root,inputs,bom,images,recheck,stage,retain=False,daemon_id=None):
    # No fabricated CI environment or changes to the signed capacity campaign.
    recheck()
    root=Path(root); state=root/'capacity-oci-idle'
    require(not state.exists() and (root/'browser-venv/bin/python').is_file() and (root/'chromium').is_dir(),'dedicated browser prerequisite')
    cli=next((p for p in (Path('/usr/bin/docker'),Path('/usr/local/bin/docker')) if p.is_file()),None)
    require(cli is not None,'Docker CLI missing')
    env={'PATH':'/usr/bin:/bin:/usr/local/bin','HOME':str(root),'LANG':'C','LC_ALL':'C',
         'DOCKER_HOST':'unix://'+str(root/'docker.sock'),'DOCKER_CONFIG':str(root/'docker-client'),
         'V3_ROOT':str(state),'PYTHONDONTWRITEBYTECODE':'1'}
    def docker(*args,timeout=60,data=None):
        recheck()
        p=subprocess.run([str(cli),'--config',str(root/'docker-client'),'--host',env['DOCKER_HOST'],*args],
                         env=env,cwd=root,input=data,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=timeout)
        require(p.returncode==0,'capacity Docker command failed')
        recheck();return p.stdout
    def text(*args):return docker(*args).decode().strip()
    base=project_bom(bom,images)
    require(project_inventory(text,PROJECT,base)==({},set(),set()),'foreign resources before capacity campaign')
    stage[0]='gamma_port_handoff'
    wait_for_port()
    recheck()
    require(project_inventory(text,PROJECT,base)==({},set(),set()),'foreign resources after port handoff')
    stage[0]='assemble_capacity'
    kit=inputs/'support/v3-spike/kit';release=kit/'release-lab'
    state.mkdir(mode=0o700);(state/'policy-capacity').mkdir(mode=0o700)
    base_path=state/'base-bom.json';base_path.write_text(json.dumps(base,sort_keys=True)+'\n')
    bundle=state/'bundle'
    subprocess.run([sys.executable,'-I','-B',str(release/'assemble.py'),str(base_path),str(bundle)],check=True,capture_output=True,timeout=60)
    roles={'V3_CAPACITY_'+r+'_TOKEN':secrets.token_hex(32) for r in ROLE_NAMES};token=secrets.token_hex(32)
    secret=state/'poc.env'
    fd=os.open(secret,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,'w') as f:
        f.write('V3_DB_PASSWORD='+secrets.token_hex(24)+'\nV3_LAB_TOKEN='+token+'\n')
        for k,v in roles.items():f.write(k+'='+v+'\n')
    overlay=kit/'compose.capacity-lab.yml'
    if retain:
        persistent_overlay=state/'compose.capacity-lab.yml'
        persistent_overlay.write_bytes(overlay.read_bytes());persistent_overlay.chmod(0o600)
        overlay=persistent_overlay
    kept=False;handoff=None
    prefix=('compose','--project-name',PROJECT,'--project-directory',str(bundle),'--env-file',str(secret),'-f',str(bundle/'compose.yml'),'-f',str(overlay))
    def run(*args,**kw):return docker(*prefix,*args,**kw)
    def inventory():
        current,vols,nets=project_inventory(text,PROJECT,base)
        require(set(current)==SERVICES and vols==VOLUMES and nets==NETWORKS and all(v['healthy'] and v['running'] for v in current.values()),'capacity inventory mismatch')
        rows={}
        for name,value in current.items():
            row,=json.loads(docker('container','inspect',value['id']))
            verify_roles(name,row,roles);rows[name]=row
        return rows
    try:
        stage[0]='compose_contract'
        validator=runpy.run_path(str(kit/'capacity_profile_contract.py'))['validate']
        verify_graph(json.loads(run('config','--format','json')),base,bundle,state,validator)
        require(project_inventory(text,PROJECT,base)==({},set(),set()),'foreign resources appeared')
        try:
            stage[0]='compose_start'
            run('up','-d','--no-build','--pull','never','--wait','--wait-timeout','300',*sorted(SERVICES),timeout=360)
            rows=inventory()
            # Original campaign uses exact project name and invokes Docker directly in a few
            # places. Its subprocess environment is bound to the same private socket/config.
            stage[0]='signed_campaign'
            sys.path.insert(0,str(release))
            try:
                from capacity_oci_campaign import campaign
                recheck()
                result=campaign(docker=docker,run=run,inventory=inventory,rows=rows,bom=bom,source=SOURCE,
                                expected=pref('bom'),project=PROJECT,roles=roles,token=token,env=env,root=root)
                recheck()
            finally:sys.path.remove(str(release))
            stage[0]='campaign_receipt'
            verify_campaign(result)
            require({k:v['Id'] for k,v in inventory().items()}=={k:v['Id'] for k,v in rows.items()},'capacity service identities changed')
            if retain:
                stage[0]='private_demo_handoff'
                from enterprise_demo_runtime import create_handoff
                handoff=create_handoff(root,daemon_id,text,recheck,result)
                kept=True
        finally:
            # Refuse broad cleanup if the original campaign left foreign or uncertain resources.
            if not kept:
                previous=stage[0]
                stage[0]='owned_cleanup'
                recheck();project_inventory(text,PROJECT,base);recheck()
                run('down','--volumes',timeout=180)
                require(project_inventory(text,PROJECT,base)==({},set(),set()),'capacity cleanup incomplete')
                stage[0]=previous
        return {'classification':'ENTERPRISE_AUTONOMOUS_CAPACITY_CAMPAIGN','result':'PASS_AUTONOMOUS_CAPACITY_CAMPAIGN',
                'source_sha':SOURCE,'campaign':result,'owned_resources_removed':not kept,'private_handoff':handoff,'production_authorized':False,'l4_ready':False}
    finally:
        if not kept:secret.unlink()
