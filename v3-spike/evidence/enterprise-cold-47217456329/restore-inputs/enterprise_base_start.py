"""Start and verify the signed nine-service LAB kit, then remove its owned resources."""
import hashlib
import json
import os
import re
import secrets
import socket
import subprocess
import sys
from pathlib import Path
from urllib.request import build_opener, ProxyHandler, HTTPRedirectHandler
from enterprise_restore_inputs import SOURCE, require
from enterprise_cold_pull import expected_images
from enterprise_functional_smoke import qualify_functional

SERVICES = set('postgres core twin evidence policy temporal-postgres temporal worker gamma'.split())
VOLUMES = {'postgres-data','temporal-data','gamma-audit'}
NETWORKS = {'backend','edge'}
SQL = {'001_schema.sql':'001_schema.sql','004_operational_model.sql':'004_operational_model.sql',
       '008_event_idempotency.sql':'008_event_idempotency.sql','poc-execution-receipts.sql':'009_poc_execution_receipts.sql'}

def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()

def project_bom(bom, images):
    rows=expected_images(bom)
    require(set(images)==set(rows),'local image coverage')
    for role,row in rows.items():
        local=images[role]
        require({k:v for k,v in local.items() if k!='cold_engine_image_id'}==row,'local image receipt differs')
        require(re.fullmatch(r'sha256:[a-f0-9]{64}',local['cold_engine_image_id']),'local image identity')
    return {**bom,'classification':'DISPOSABLE_POC_IMAGE_BOM','images':{r:{**rows[r],'engine_image_id':images[r]['cold_engine_image_id']} for r in SERVICES}}

def assemble(inputs,bom,images):
    base=project_bom(bom,images)
    path=inputs/'local-base-bom.json'; path.write_text(json.dumps(base,sort_keys=True)+'\n')
    bundle=inputs/'base-install'
    release=inputs/'support/v3-spike/kit/release-lab'
    subprocess.run([sys.executable,'-I','-B',str(release/'assemble.py'),str(path),str(bundle)],
                   capture_output=True,check=True,timeout=60)
    manifest=json.loads((bundle/'manifest.json').read_bytes())
    require(manifest['source_sha']==SOURCE and manifest['production_authorized'] is False and len(manifest['files'])==14,'bundle manifest scope')
    require(set(manifest['files'])=={p.relative_to(bundle).as_posix() for p in bundle.rglob('*') if p.is_file()}-{'manifest.json'},'bundle closure')
    for name,digest in manifest['files'].items(): require(sha(bundle/name)==digest,'bundle file hash')
    return bundle,base

def verify_config(cfg,base,bundle,project):
    require(cfg['name']==project and set(cfg['services'])==SERVICES,'compose scope')
    require(set(cfg['networks'])==NETWORKS and cfg['networks']['backend'].get('internal') is True,'network scope')
    require(set(cfg['volumes'])==VOLUMES,'volume scope')
    for kind in ('networks','volumes'):
        for name,row in cfg[kind].items():
            require(not row.get('external') and row['name']==project+'_'+name,'foreign resource')
    expected_mounts={'postgres':{('volume','postgres-data','/var/lib/postgresql/data',False)}|{('bind',str(bundle/'sql'/n),'/docker-entrypoint-initdb.d/'+t,True) for n,t in SQL.items()},
                     'temporal-postgres':{('volume','temporal-data','/var/lib/postgresql/data',False)},'gamma':{('volume','gamma-audit','/audit',False)}}
    for name,row in cfg['services'].items():
        require(row['image']==base['images'][name]['reference'] and not any(row.get(k) for k in ('build','privileged','devices','network_mode','pid','ipc','container_name','extra_hosts')),'unsafe service')
        require(set(row['networks'])==({'backend','edge'} if name=='gamma' else {'backend'}),'service network scope')
        mounts=[(v['type'],v['source'],v['target'],v.get('read_only',False)) for v in row.get('volumes',[])]
        require(len(mounts)==len(set(mounts)) and set(mounts)==expected_mounts.get(name,set()),'unexpected mount')
        ports=row.get('ports',[])
        if name=='gamma':
            require(len(ports)==1 and ports[0]['host_ip']=='127.0.0.1' and str(ports[0]['published'])=='18080' and ports[0]['target']==18080 and ports[0].get('protocol','tcp')=='tcp','gamma exposure')
        else: require(not ports,'unexpected published port')

def project_inventory(docker,project,base):
    """Check every resource on the previously empty dedicated daemon before cleanup."""
    containers={}; volumes=set(); networks=set()
    for cid in docker('container','ls','--all','--quiet','--no-trunc').splitlines():
        row=json.loads(docker('container','inspect',cid))[0]; labels=row['Config']['Labels']
        service=labels.get('com.docker.compose.service')
        require(row['Id']==cid and labels.get('com.docker.compose.project')==project and service in SERVICES and service not in containers,'foreign container')
        require(row['Image']==base['images'][service]['engine_image_id'] and row['Config']['Image']==base['images'][service]['reference'],'container image mismatch')
        containers[service]={'id':cid,'healthy':row['State'].get('Health',{}).get('Status')=='healthy','running':row['State']['Running'] is True}
    for name in docker('volume','ls','--quiet').splitlines():
        row=json.loads(docker('volume','inspect',name))[0]; labels=row['Labels'] or {}; key=labels.get('com.docker.compose.volume')
        require(row['Name']==name and labels.get('com.docker.compose.project')==project and key in VOLUMES and name==project+'_'+key,'foreign volume')
        volumes.add(key)
    for ident in docker('network','ls','--quiet','--no-trunc').splitlines():
        row=json.loads(docker('network','inspect',ident))[0]; name=row['Name']; labels=row['Labels'] or {}
        if name in ('bridge','host','none'):
            require(row['Driver']=={'bridge':'bridge','host':'host','none':'null'}[name] and not labels.get('com.docker.compose.project'),'default network changed');continue
        key=labels.get('com.docker.compose.network')
        require(row['Id']==ident and labels.get('com.docker.compose.project')==project and key in NETWORKS and name==project+'_'+key,'foreign network')
        require(row['Internal']==(key=='backend'),'network isolation mismatch');networks.add(key)
    return containers,volumes,networks

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs): return None

def gamma_readback():
    opener=build_opener(ProxyHandler({}),NoRedirect())
    with opener.open('http://127.0.0.1:18080/',timeout=15) as response:
        data=response.read(262145)
        require(response.status==200 and len(data)<=262144 and b'<html' in data.lower(),'GAMMA UI missing')
    return hashlib.sha256(data).hexdigest()

def qualify_base(docker,recheck,inputs,bom,images,functional=False):
    recheck(); bundle,base=assemble(inputs,bom,images)
    project='v3-autonomous-'+secrets.token_hex(12)
    require(project_inventory(docker,project,base)==({},set(),set()),'daemon not clean before startup')
    with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as probe: probe.bind(('127.0.0.1',18080))
    secret=inputs/'base-install.env'
    fd=os.open(secret,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,'w') as f: f.write('V3_DB_PASSWORD='+secrets.token_hex(24)+'\nV3_LAB_TOKEN='+secrets.token_hex(32)+'\n')
    prefix=('compose','--project-name',project,'--project-directory',str(bundle),'--env-file',str(secret),'-f',str(bundle/'compose.yml'))
    def compose(*args,input_text=None):
        return docker(*prefix,*args,input_text=input_text) if input_text is not None else docker(*prefix,*args)
    try:
        recheck(); verify_config(json.loads(compose('config','--format','json')),base,bundle,project);recheck()
        require(project_inventory(docker,project,base)==({},set(),set()),'resources appeared before startup')
        try:
            recheck(); compose('up','-d','--no-build','--pull','never','--wait','--wait-timeout','300');recheck()
            containers,volumes,networks=project_inventory(docker,project,base)
            require(set(containers)==SERVICES and volumes==VOLUMES and networks==NETWORKS and all(v['healthy'] and v['running'] for v in containers.values()),'service health or inventory mismatch')
            recheck(); html_sha=gamma_readback();recheck()
            # Read-only schema checks; no synthetic incident is submitted in this gate.
            counts=compose('exec','-T','postgres','psql','-v','ON_ERROR_STOP=1','-U','aiops','-d','aiops','-Atc',"select count(*) from aiops.incidents")
            require(counts.isdigit(),'database readback failed');recheck()
            report={'classification':'ENTERPRISE_BASE_STARTUP_ONLY','result':'PASS_BASE_STARTUP','source_sha':SOURCE,'services':containers,'volumes':sorted(volumes),'networks':sorted(networks),'gamma_html_sha256':html_sha,'incident_count':int(counts),'bundle_manifest_sha256':sha(bundle/'manifest.json'),'product_build':False,'product_pull_during_startup':False,'business_campaign_executed':False,'production_authorized':False,'l4_ready':False}
            if functional:
                def healthy():
                    current,vols,nets=project_inventory(docker,project,base)
                    require(set(current)==SERVICES and vols==VOLUMES and nets==NETWORKS and all(v['healthy'] and v['running'] for v in current.values()),'functional service health mismatch')
                    return current
                report['functional_smoke']=qualify_functional(bundle,compose,recheck,healthy,containers)
        finally:
            recheck(); project_inventory(docker,project,base);recheck()
            compose('down','--volumes');recheck()
            require(project_inventory(docker,project,base)==({},set(),set()),'owned cleanup incomplete')
        report['owned_resources_removed']=True
        return report
    finally:
        secret.unlink()
