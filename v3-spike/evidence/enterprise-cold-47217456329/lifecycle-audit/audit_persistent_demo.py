#!/usr/bin/env python3
"""Offline audit of the exact failed lifecycle run; never upgrades its verdict."""
import argparse
import hashlib
import io
import json
from pathlib import Path, PurePosixPath
import zipfile
from PIL import Image

SOURCE='da6a2f48d9cfa4e5a9eb9a8b220f04cf1b1c4d0b'
SUPPORT='c3392266a015e6b6fef2584f20ebc2c08876168d'
ARCHIVE='eff7708341f976ad8e29388473e176ae00a129a5ac9b7c966de73ece0c4b6d32'
BOM='sha256:6e43e7e5c26991d6f4ebdb13340b57214a4b953aca1a46d7dfbcb497817ac21a'
FAMILIES={'CPU_SATURATION','DISK_CAPACITY','DB_CONNECTION_SATURATION'}


def require(ok,message):
    if not ok: raise ValueError(message)


def sha(raw): return hashlib.sha256(raw).hexdigest()
def digest(value): return sha(json.dumps(value,sort_keys=True,separators=(',',':'),allow_nan=False).encode())


def audit(path,expected=ARCHIVE):
    require(path.is_file() and not path.is_symlink() and path.stat().st_size<=32*1024**2,'archive bounds')
    require(sha(path.read_bytes())==expected,'archive identity')
    with zipfile.ZipFile(path) as z:
        names=z.namelist()
        require(len(names)==len(set(names))==94 and z.testzip() is None,'archive inventory')
        def raw(name):
            hits=[n for n in names if PurePosixPath(n).name==name]
            require(len(hits)==1,'ambiguous receipt: '+name)
            return z.read(hits[0])
        def read(name): return json.loads(raw(name))
        q=read('qualification.json'); c=read('capacity-oci-campaign.json'); a=read('capacity-oci-real-ai.json'); b=read('capacity-oci-real-ai-readback.json'); f=read('autonomous-functional-checkpoint.json')
        require(all(x['source_sha']==SOURCE and x['production_authorized'] is False for x in (q,c,a,b,f)),'source/scope')
        require(q['result']=='PASS_AUTONOMOUS_DEMO_RETAINED' and q['bom_sha256']==c['bom_sha256']==BOM and q['capacity_campaign']['campaign']==c,'qualification binding')
        require(q['l4_ready'] is q['runtime_qualified'] is False and q['capacity_runtime_qualified'] is True and q['capacity_campaign']['owned_resources_removed'] is False,'qualification scope')
        require(q['blobs']==92 and len(q['images_verified'])==13 and q['product_build'] is False,'OCI coverage')
        require(f['base_startup']==q['base_startup'] and f['daemon_id']==q['daemon_id'] and f['images_verified']==q['images_verified'],'checkpoint binding')
        s,t,u=[read(n+'.json') for n in ('status','stop','start')]
        require(all(x['production_authorized'] is False for x in (s,t,u)),'lifecycle scope')
        require(s['operation']=='status' and s['running']==s['services']==9 and (s['catalogs_verified'],s['positive'],s['negative'])==(15,6,9),'status coverage')
        require(t['operation']=='stop' and t['services']==9 and t['running']==0,'stop coverage')
        require(u=={'result':'REFUSED','error_type':'CalledProcessError','production_authorized':False},'unexpected start verdict')
        require(c['result']=='PASS' and a['result']=='PASS_CONDITIONAL_CAMPAIGN' and b['result']=='PASS' and c['recovered']==c['negative_escalated']==c['recurrences']==c['learned']==3,'campaign coverage')
        runs=set()
        for key,status,count in [('cases','RECOVERED',1),('negative_cases','ESCALATED',0),('recurrences','ADVISORY_ONLY',0)]:
            rows=a[key];require(len(rows)==3 and {x['incident_type'] for x in rows}==FAMILIES,'incident coverage')
            for x in rows:
                require(x['status']==status and x['action_attempts']==x['worker_submissions']==count and x['original_run_id'] not in runs,'action/run coverage');runs.add(x['original_run_id'])
                if count==0:require(x['workflow_readback']=='NOT_FOUND','unexpected workflow')
        back={x['run_id']:x for x in b['cases']};require(set(back)==runs,'historical run coverage')
        for x in a['cases']:
            y=back[x['original_run_id']];l=x['learn'];require(l['case_sha256']==y['case_sha256']==digest(l['record']) and l['case_id']==y['case_id'] and x['receipt_sha256']==y['receipt_sha256']==x['temporal']['receipt_sha256'] and x['temporal']['worker_history_bound'] is True,'Learn/Worker receipt binding')
        require(b['inference_performed'] is False and b['workflow_submissions']==0,'campaign replay side effects')
        require(a['temporal_overlap']==b['temporal_overlap'],'history overlap binding')
        overlap={}
        for kind in ('activity','workflow'):
            iv=[(int(x['event_time_ns'][kind+'_started']),int(x['event_time_ns'][kind+'_completed'])) for x in a['temporal_overlap']['runs']]
            n=min(y for x,y in iv)-max(x for x,y in iv)
            require(len(iv)==3 and all(x<y for x,y in iv) and n>0 and n==c['concurrency'][kind+'_overlap_ns']==a['temporal_overlap'][kind]['all_overlap_ns'],'overlap')
            overlap[kind]=n
        seen=set();sizes=set();semantic=None
        for view in c['gamma_desktop_viewports']:
            w,h=view['viewport']['width'],view['viewport']['height'];sizes.add((w,h))
            base='capacity-oci-browser'+('' if (w,h)==(1600,1000) else f'-{w}x{h}')
            data=raw(base+'.json');d=json.loads(data)
            require(sha(data)==view['report_sha256'] and d['source_sha']==SOURCE and d['target']=='INSTALLED_OCI_GAMMA' and d['result']=='PASS' and d['inference_performed'] is d['production_authorized'] is False and d['read_only_network'] is True,'browser binding')
            rows=d['views']+d['recurrence_views']+d['operator_views'];require(len(rows)==view['screenshots']==27 and len(d['operator_views'])==9,'desktop count')
            projection=[{k:v for k,v in x.items() if k!='screenshot_sha256'} for x in rows]
            require(semantic is None or semantic==projection,'desktop semantics');semantic=projection
            for row in rows:
                name=row['screenshot'];require(PurePosixPath(name).name==name,'capture name')
                hits=[n for n in names if n.endswith('/'+base+'/'+name)]
                require(len(hits)==1 and hits[0] not in seen,'capture identity');n=hits[0];data=z.read(n)
                require(sha(data)==row['screenshot_sha256'],'capture hash')
                with Image.open(io.BytesIO(data)) as im:
                    require(im.format=='PNG' and im.size==(w,h),'capture format/dimensions');im.load()
                seen.add(n)
        require(sizes=={(1366,768),(1600,1000),(1920,1080)} and len(seen)==81 and seen=={n for n in names if n.endswith('.png')},'desktop closure')
        return {'classification':'OFFLINE_FAILED_LIFECYCLE_EVIDENCE_AUDIT_ONLY','source_sha':SOURCE,'support_sha':SUPPORT,'run_id':47324887557,'artifact_id':15838120932,'archive_sha256':expected,'archive_entries':len(names),'result':'PASS_RECEIPT_AUDIT_ONLY','source_workflow_conclusion':'FAILURE','installation_retained':'PASS','status_running':9,'stop_running':0,'catalogs_before_stop':15,'start':'FAIL','catalogs_after_start':'NOT_QUALIFIED','capacity_episodes':len(runs),'learn_references':3,'png_hashes_and_dimensions_verified':len(seen),'overlap_ns':overlap,'raw_database_audited':False,'raw_temporal_history_audited':False,'worker_identity_attested':False,'causality_attested':False,'persistent_lifecycle_qualified':False,'production_authorized':False,'l4_ready':False}


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('archive',type=Path);a=p.parse_args();print(json.dumps(audit(a.archive),sort_keys=True,indent=2))
