#!/usr/bin/env python3
"""Resume the retained historical LAB under a new cooperative lease; never recreate it."""
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from urllib.request import build_opener, ProxyHandler, HTTPRedirectHandler
from enterprise_demo_handoff import (SOURCE, PROJECT, SERVICES, VOLUMES, NETWORKS,
    require, private_file, build_handoff, verify_handoff, campaign_ok, lifecycle)
from enterprise_daemon_guard import capture
from enterprise_install_lease import _lease
from enterprise_demo_start import start_existing, StartFailure

OVERLAY='9b349790b44d2e3acf8d4fed05107bbdb23b61cc49597f762d9cf01f23039e93'
STATE='capacity-oci-idle'
HANDOFF='demo-handoff.json'
SQL={'001_schema.sql':'001_schema.sql','004_operational_model.sql':'004_operational_model.sql',
     '008_event_idempotency.sql':'008_event_idempotency.sql','poc-execution-receipts.sql':'009_poc_execution_receipts.sql'}


def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()


def read_private(path,uid):
    require(path.lstat().st_size<=1024*1024,'private file too large')
    expected=private_file(path,uid)
    raw=path.read_bytes()
    require(len(raw)<=1024*1024 and hashlib.sha256(raw).hexdigest()==expected,'private file changed')
    return json.loads(raw)


def inventory(docker,state,base):
    containers={};volumes={};networks={};default=set()
    def inspect(kind,ident):
        row,=json.loads(docker(kind,'inspect',ident));return row
    for cid in docker('container','ls','--all','--quiet','--no-trunc').splitlines():
        row=inspect('container',cid);cfg=row['Config'];host=row['HostConfig'];labels=cfg['Labels'];name=labels.get('com.docker.compose.service')
        require(row['Id']==cid and labels.get('com.docker.compose.project')==PROJECT and name in SERVICES and name not in containers,'foreign container')
        image=base['images'][name]
        require(row['Image']==image['engine_image_id'] and cfg['Image']==image['reference'],'foreign image')
        require(host['Privileged'] is False and not host.get('Devices') and not host.get('CapAdd') and not host.get('PidMode') and host['NetworkMode'] in {PROJECT+'_'+n for n in (NETWORKS if name=='gamma' else {'backend'})},'unsafe container')
        expected_ports={'18080/tcp':[{'HostIp':'127.0.0.1','HostPort':'18080'}]} if name=='gamma' else {}
        require((host.get('PortBindings') or {})==expected_ports,'foreign port')
        require(set(row['NetworkSettings']['Networks'])=={PROJECT+'_'+n for n in (NETWORKS if name=='gamma' else {'backend'})},'foreign network attachment')
        expected={'postgres':{('volume',PROJECT+'_postgres-data','/var/lib/postgresql/data',True)}|{('bind',str(state/'bundle/sql'/n),'/docker-entrypoint-initdb.d/'+t,False) for n,t in SQL.items()},
                  'temporal-postgres':{('volume',PROJECT+'_temporal-data','/var/lib/postgresql/data',True)},
                  'gamma':{('volume',PROJECT+'_gamma-audit','/audit',True)},
                  'policy':{('bind',str(state/'policy-capacity'),'/var/lib/aiops-lab-policy',True)}}.get(name,set())
        mounts=[(m['Type'],m['Name'] if m['Type']=='volume' else m['Source'],m['Destination'],m['RW']) for m in row['Mounts'] if m['Type']!='tmpfs']
        require(len(mounts)==len(expected) and set(mounts)==expected,'foreign mount')
        if name=='gamma':require(cfg['User']=='1000:1000' and host['ReadonlyRootfs'] is True,'gamma confinement')
        containers[name]={'id':cid,'running':row['State']['Running'] is True,'healthy':row['State'].get('Health',{}).get('Status')=='healthy'}
    for ident in docker('volume','ls','--quiet').splitlines():
        row=inspect('volume',ident);labels=row['Labels'] or {};name=labels.get('com.docker.compose.volume')
        require(name in VOLUMES and name not in volumes and row['Name']==ident==PROJECT+'_'+name and labels.get('com.docker.compose.project')==PROJECT and row['Driver']=='local' and not row.get('Options') and row.get('CreatedAt'),'foreign volume')
        # Docker has no immutable volume ID: bind its observed metadata, not a fictional ID.
        volumes[name]=digest({k:row[k] for k in ('Name','Driver','CreatedAt','Mountpoint','Labels','Scope')})
    for ident in docker('network','ls','--quiet','--no-trunc').splitlines():
        row=inspect('network',ident);name=row['Name'];labels=row['Labels'] or {}
        require(row['Id']==ident,'network identity mismatch')
        if name in ('bridge','host','none'):
            require(name not in default and row['Driver']=={'bridge':'bridge','host':'host','none':'null'}[name] and not row.get('Containers'),'default network changed');default.add(name);continue
        key=labels.get('com.docker.compose.network')
        require(key in NETWORKS and key not in networks and name==PROJECT+'_'+key and labels.get('com.docker.compose.project')==PROJECT and row['Internal']==(key=='backend'),'foreign network')
        allowed={v['id'] for svc,v in containers.items() if key=='backend' or svc=='gamma'}
        require(set(row.get('Containers') or {})<=allowed,'foreign endpoint')
        networks[key]=ident
    require(default=={'bridge','host','none'},'default network inventory')
    return containers,volumes,networks


def expected_catalogs(detail):
    require(detail['source_sha']==SOURCE and detail['result']=='PASS_CONDITIONAL_CAMPAIGN' and detail['production_authorized'] is False and detail['fixture_archive_used'] is False,'foreign detail receipt')
    require(len(detail['cases'])==len(detail['negative_cases'])==3,'detail coverage')
    records={}
    def add(run,cases):
        require(re.fullmatch(r'RUN-[A-F0-9]{16}',run) and run not in records,'invalid or duplicate Run')
        records[run]={'classification':'SYNTHETIC_MEASURED_RESOLUTION_CATALOG','run_id':run,'state':'REFERENCES_ONLY' if cases else 'NO_LOCAL_REFERENCE','cases':cases,'limit':20,'observed_evidence':False,'production_authorized':False,'operational_decision':'DENY'}
    for case in detail['cases']:
        record=case['learn']['record'];sha=case['learn']['case_sha256']
        require(case['status']=='RECOVERED' and digest(record)==sha and record['source_run_id']==case['original_run_id'] and record['comparison_run_id']==case['comparison_run_id'],'Learn binding mismatch')
        value=[{'case':record,'case_sha256':sha}]
        add(case['original_run_id'],value);add(case['comparison_run_id'],value);add(case['fresh_observation']['run_id'],[])
    for case in detail['negative_cases']:
        add(case['original_run_id'],[]);add(case['fresh_observation']['run_id'],[])
    require(len(records)==15,'catalog coverage')
    return records


def verify_catalogs(detail,fetch):
    expected=expected_catalogs(detail)
    for run,row in expected.items():require(fetch(run)==row,'historical catalog changed')
    return {'catalogs_verified':len(expected),'positive':sum(bool(v['cases']) for v in expected.values()),'negative':sum(not v['cases'] for v in expected.values())}


def fetch_catalog(run):
    require(re.fullmatch(r'RUN-[A-F0-9]{16}',run),'invalid Run')
    with build_opener(ProxyHandler({}),NoRedirect()).open('http://127.0.0.1:18080/api/v1/resolution-memory?run_id='+run,timeout=15) as response:
        raw=response.read(1048577);require(response.status==200 and len(raw)<=1048576,'invalid catalog response')
    return json.loads(raw)


def create_handoff(root,daemon_id,docker,recheck,campaign):
    state=root/STATE;uid=os.getuid();recheck()
    require(private_file(state/'compose.capacity-lab.yml',uid)==OVERLAY,'overlay differs from signed support')
    base=read_private(state/'base-bom.json',uid)
    c,v,n=inventory(docker,state,base)
    handoff=build_handoff(state,uid,daemon_id,c,v,n,campaign)
    detail=read_private(root/'capacity-oci-real-ai.json',uid)
    catalogs=verify_catalogs(detail,fetch_catalog);recheck()
    handoff['detail_sha256']=digest(detail)
    path=state/HANDOFF
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,'w') as stream:
        json.dump(handoff,stream,sort_keys=True);stream.flush();os.fsync(stream.fileno())
    recheck()
    return {'result':'PASS_PRIVATE_HANDOFF','services':9,**catalogs,'production_authorized':False,'new_actions_authorized':False}


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None


def gamma_probe():
    with build_opener(ProxyHandler({}),NoRedirect()).open('http://127.0.0.1:18080/',timeout=15) as response:
        raw=response.read(262145)
        require(response.status==200 and len(raw)<=262144 and b'<html' in raw.lower(),'GAMMA unavailable')


def operate(root,operation):
    uid=os.getuid();require(uid!=0 and root.name=='aiops-v3-enterprise-lab','dedicated nonroot LAB required')
    with _lease(root,uid) as lease_check:
        state=root/STATE;handoff=read_private(state/HANDOFF,uid);identity=handoff['daemon_id']
        paths=capture(root,uid,identity)
        def recheck():
            lease_check();capture(root,uid,identity,paths);lease_check()
        cli=next((p for p in (Path('/usr/bin/docker'),Path('/usr/local/bin/docker')) if p.is_file()),None)
        require(cli is not None,'Docker CLI missing')
        env={'PATH':'/usr/bin:/bin:/usr/local/bin','HOME':str(root),'LANG':'C','LC_ALL':'C','V3_ROOT':str(state)}
        def docker(*args):
            return subprocess.check_output([str(cli),'--config',str(root/'docker-client'),'--host','unix://'+str(root/'docker.sock'),*args],env=env,cwd=root,stdin=subprocess.DEVNULL,stderr=subprocess.PIPE,timeout=360,text=True).strip()
        prefix=('compose','--project-name',PROJECT,'--project-directory',str(state/'bundle'),'--env-file',str(state/'poc.env'),'-f',str(state/'bundle/compose.yml'),'-f',str(state/'compose.capacity-lab.yml'))
        def verify():
            require(read_private(state/HANDOFF,uid)==handoff,'handoff changed')
            require(private_file(state/'compose.capacity-lab.yml',uid)==OVERLAY,'overlay differs from signed support')
            campaign=read_private(root/'capacity-oci-campaign.json',uid);campaign_ok(campaign)
            require(digest(campaign)==handoff['campaign_sha256'],'campaign changed')
            base=read_private(state/'base-bom.json',uid)
            c,v,n=inventory(docker,state,base)
            verify_handoff(handoff,state,uid,identity,c,v,n)
            # START is a mutation: authenticate the detailed campaign and its
            # catalog bindings before the first and each subsequent start.
            # STOP remains available without the detailed historical receipt.
            if operation=='start':
                detail=read_private(root/'capacity-oci-real-ai.json',uid)
                require(digest(detail)==handoff['detail_sha256'],'detail receipt changed')
                expected_catalogs(detail)
            return c
        def command(*args):
            if args[0]=='start':
                start_existing(docker,verify,recheck)
            else:
                docker(*prefix,*args)
        result=lifecycle(operation,verify,command,recheck,gamma_probe)
        if result['running']==9:
            recheck();detail=read_private(root/'capacity-oci-real-ai.json',uid)
            require(digest(detail)==handoff['detail_sha256'],'detail receipt changed')
            result.update(verify_catalogs(detail,fetch_catalog));recheck()
        return result


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('root',type=Path);p.add_argument('operation',choices=('status','stop','start'));a=p.parse_args()
    try:report=operate(a.root,a.operation)
    except StartFailure as exc:
        print(json.dumps({'result':'REFUSED','operation':a.operation,'service':exc.service,'phase':exc.phase,'exit_code':exc.code,'categories':exc.categories,'production_authorized':False}));return 1
    except (OSError,ValueError,TypeError,KeyError,subprocess.SubprocessError) as exc:
        print(json.dumps({'result':'REFUSED','error_type':type(exc).__name__,'production_authorized':False}));return 1
    print(json.dumps(report,sort_keys=True));return 0

if __name__=='__main__':sys.exit(main())
