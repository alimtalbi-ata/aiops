"""Cold OCI idle capacity activation: no actions, models or Learn claims.

Reuses the existing pinned nine-service installer, capacity role contract,
and GAMMA volume. Runs only on the already verified disposable CI receiver.
"""
import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys

from oci_transport import read_bom, digest, require
from assemble import main as assemble, SERVICES

ROOT = Path('/tmp/aiops-v3-rootless-ci')
KIT = Path(__file__).resolve().parents[1]
PROJECT = 'v3-capacity-oci-idle-ci'
sys.path.insert(0,str(KIT))
from capacity_profile_contract import validate, ROLES

LEDGER_PROBE = r"""
import hashlib,json,os,pathlib,sqlite3,stat
p=pathlib.Path('/audit/enterprise-e2/world.sqlite3')
s=p.lstat()
assert os.getuid()==1000 and stat.S_ISREG(s.st_mode) and s.st_uid==1000
assert s.st_nlink==1 and not s.st_mode&0o077 and p.resolve()==p
with sqlite3.connect(p.as_uri()+'?mode=ro',uri=True) as db:
    db.execute('PRAGMA query_only=ON')
    assert db.execute('PRAGMA quick_check').fetchone()==('ok',)
    names={r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert 'journal' in names
    counts={n:db.execute('SELECT COUNT(*) FROM '+n).fetchone()[0] if n in names else 0
            for n in ('journal','ai_invocation_reviews','ai_decision_handoffs','measured_resolution_memory')}
    assert not any(counts.values())
print(json.dumps({'sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'counts':counts},sort_keys=True))
"""


def main():
    require(os.getenv('GITHUB_ACTIONS')=='true' and os.getenv('RUNNER_ENVIRONMENT')=='github-hosted'
        and os.getuid()!=0 and ROOT.resolve()==ROOT and ROOT.stat().st_uid==os.getuid()
        and not ROOT.stat().st_mode&0o077 and
        os.environ.get('DOCKER_HOST')==f'unix:///run/user/{os.getuid()}/docker.sock','dedicated receiver required')
    source=os.environ['GITHUB_SHA']
    expected=os.environ['EXPECTED_BOM_SHA']
    raw=(ROOT/'e17-content-export/image-bom.json').read_bytes()
    bom=read_bom(raw)
    require(digest(raw)==expected and bom['source_sha']==source
        and bom['classification']=='DISPOSABLE_POC_E17_CAPACITY_IMAGE_BOM','unverified distribution')
    cold=json.loads((ROOT/'cold-content-pull.json').read_text())
    require(cold['result']=='PASS' and cold['bom_sha256']==expected and cold['source_sha']==source
        and cold['empty_distinct_daemon'] is True and cold['product_build'] is False
        and cold['images']==11,'cold receipt required')
    env={k:v for k,v in os.environ.items() if not k.startswith(('COMPOSE_','V3_','AIOPS_'))}
    def call(args,timeout=60,data=None):
        p=subprocess.run(args,env=env,cwd=ROOT,input=data,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=timeout)
        require(p.returncode==0,'idle OCI command failed')
        return p.stdout
    def docker(*args,**kw):return call(['docker',*args],**kw)
    require(b'name=rootless' in docker('info','--format','{{json .SecurityOptions}}')
        and docker('info','--format','{{.DockerRootDir}}').decode().strip()==str(ROOT/'docker-data'),'wrong daemon')
    for kind in ('container','volume','network'):
        require(not docker(kind,'ls','-aq' if kind=='container' else '-q','--filter',
            'label=com.docker.compose.project='+PROJECT).strip(),'existing project')
    state=ROOT/'capacity-oci-idle'
    state.mkdir(mode=0o700,exist_ok=False)
    (state/'policy-capacity').mkdir(mode=0o700)
    env['V3_ROOT']=str(state)
    base=json.loads((ROOT/'bom/image-bom.json').read_text())
    require(base['source_sha']==source and set(base['images'])==set(SERVICES),'invalid local image view')
    for name,row in base['images'].items():
        signed=bom['images'][name]
        require(all(row[k]==signed[k] for k in ('reference','manifest_digest','config_digest','os','architecture')),
            'local view differs from signed BOM')
    bundle=state/'bundle'
    with contextlib.redirect_stdout(io.StringIO()):
        assemble(ROOT/'bom/image-bom.json',bundle)
    role_keys=['V3_CAPACITY_'+r+'_TOKEN' for r in ROLES]
    roles={k:secrets.token_hex(32) for k in role_keys}
    token=secrets.token_hex(32)
    secret=state/'poc.env'
    fd=os.open(secret,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,'w') as stream:
        stream.write('V3_DB_PASSWORD='+secrets.token_hex(24)+'\nV3_LAB_TOKEN='+token+'\n')
        for k,v in roles.items():stream.write(k+'='+v+'\n')
    compose=['docker','compose','--project-name',PROJECT,'--project-directory',str(bundle),
        '--env-file',str(secret),'-f',str(bundle/'compose.yml'),'-f',str(KIT/'compose.capacity-lab.yml')]
    def run(*args,**kw):return call([*compose,*args],**kw)
    def inspect(cid):
        row,=json.loads(docker('inspect','--type','container',cid))
        return row
    def inventory():
        result={}
        for name in SERVICES:
            cid=run('ps','-q',name).decode().strip()
            require(re.fullmatch(r'[a-f0-9]{12,64}',cid) is not None,'missing OCI service')
            row=inspect(cid);labels=row['Config']['Labels']
            require(labels['com.docker.compose.project']==PROJECT and labels['com.docker.compose.service']==name
                and row['Image']==base['images'][name]['engine_image_id']
                and row['Config']['Image']==base['images'][name]['reference']
                and row['State']['Health']['Status']=='healthy','OCI service identity or health')
            actual=dict(x.split('=',1) for x in row['Config']['Env'])
            expected_roles={k:v for k,v in roles.items() if (name=='policy' and not k.endswith('_ACTIVITY_TOKEN'))
                or (name=='worker' and (k.endswith('_ACTIVITY_TOKEN') or k.endswith('_READBACK_TOKEN')))}
            require({k:v for k,v in actual.items() if k.startswith('V3_CAPACITY_')}==expected_roles,'role leakage')
            if name in ('worker','policy'):
                require(actual['AIOPS_LAB_AUTONOMY_PROFILE']=='CAPACITY_DISPOSABLE_LAB_V1','profile missing')
            if name=='worker':
                require(actual['AIOPS_V3_CAPACITY_TARGET']=='http://capacity-target:817'
                    and not row['HostConfig'].get('PortBindings'),'worker route or port')
            result[name]=row
        return result
    def ledger(rows):
        mount,=[m for m in rows['gamma']['Mounts'] if m['Destination']=='/audit']
        require(mount['Type']=='volume' and mount['RW'] is True and mount['Name']==PROJECT+'_gamma-audit','GAMMA store mismatch')
        ref=bom['images']['capacity-client']['reference']
        value=json.loads(docker('run','--rm','--pull','never','--network','none','--read-only',
            '--user','1000:1000','--cap-drop','ALL','--security-opt','no-new-privileges',
            '--mount','type=volume,source='+mount['Name']+',target=/audit,readonly',
            '--entrypoint','python',ref,'-I','-B','-c',LEDGER_PROBE,timeout=60))
        actual=json.loads(run('exec','-T','gamma','python','-I','-B','-c',LEDGER_PROBE))
        require(actual==value,'runner/GAMMA ledger mismatch')
        return value
    cfg=json.loads(run('config','--format','json'))
    validate(cfg,state,oci=True)
    require(set(cfg['services'])==set(SERVICES),'unexpected services')
    for name,row in cfg['services'].items():
        require(row['image']==base['images'][name]['reference'] and 'build' not in row
            and not row.get('privileged') and not row.get('devices') and not row.get('network_mode'),'unsafe graph')
        require(name=='gamma' or not row.get('ports'),'unexpected published port')
    require(cfg['services']['gamma']['read_only'] is True and cfg['services']['gamma']['user']=='1000:1000','GAMMA confinement')
    mounts=cfg['services']['gamma']['volumes']
    require(len(mounts)==1 and mounts[0]['type']=='volume' and mounts[0]['source']=='gamma-audit'
        and mounts[0]['target']=='/audit' and not mounts[0].get('read_only'),'GAMMA volume must be isolated')
    started=False
    try:
        started=True
        run('up','-d','--no-build','--pull','never','--wait','--wait-timeout','300',*SERVICES,timeout=360)
        before=inventory()
        first=ledger(before)
        run('stop','--timeout','20',timeout=180)
        run('up','-d','--no-recreate','--no-build','--pull','never','--wait','--wait-timeout','300',*SERVICES,timeout=360)
        after=inventory()
        require({k:v['Id'] for k,v in before.items()}=={k:v['Id'] for k,v in after.items()},'restart recreated services')
        require(ledger(after)==first,'idle ledger changed after restart')
        require(not docker('ps','-aq','--filter','name=^/capacity-target$').strip(),'unexpected active owner')
        print(json.dumps({'classification':'V3_OCI_CAPACITY_IDLE_ACTIVATION','result':'PASS',
            'source_sha':source,'bom_sha256':expected,'services_healthy':9,'containers_preserved':9,
            'role_count':len(roles),'shared_gamma_store_readback':True,'ledger':first,
            'checkout_required':False,'product_build':False,'actions_submitted':0,
            'inference_performed':False,'autonomy_qualified':False,'production_authorized':False},sort_keys=True))
        from capacity_oci_campaign import campaign
        campaign(docker=docker,run=run,inventory=inventory,rows=after,bom=bom,source=source,
            expected=expected,project=PROJECT,roles=roles,token=token,env=env,root=ROOT)
    finally:
        if started:run('down','--volumes','--remove-orphans',timeout=180)


if __name__=='__main__':main()
