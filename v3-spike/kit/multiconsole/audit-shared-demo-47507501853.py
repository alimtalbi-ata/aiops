"""Offline audit of a pinned E12 qualification, not a new runtime qualification."""
import hashlib,json,struct,sys,zipfile
from pathlib import Path
from contextlib import ExitStack

SOURCE='e202edcd32940e6fe9934136f18c35b4a0a6e9fa'
RUN='47507501853'
ARTIFACTS={
 'n8n':(15927746919,'ed4bf842de952475340cf2535c9e32c14ab2828c4b0c6361b48ec7d1c671751b'),
 'mattermost':(15927736922,'0dd91a4354970e746542ae8c5015dd504d41fff217a65a425dc87cfff2464c41'),
 'index':(15927806434,'3872becbd28375febbe38477577a95870ce31fa1a914adda8a718826479655ce'),
 'alert':(15927722015,'8b882da6b510184d9f94926e142a26bdbb45e4a3cefbe1203366f4994e401920'),
 'glpi':(15927905894,'2fc0aa0908fd4c79d9b7097a43741a0c47248eedff493a7ba840852aeda8f689'),
 'temporal':(15928050355,'3f63ef454a21a08adf452dd1f49bba82dbf8ab8ce83ac76a4a1c0a21bc6ffa4f'),
 'gamma':(15927846278,'69ecb8b8f4b3e2f9eb5584a82192d1efae053cc50ae29a433a4e703bed456140'),
 'observability':(15928120181,'a31eb0f6b845ff0bbf241ccb9e60baba582e04d78de47ad6ee8d2bf625971062')}

def check(ok,msg):
    if not ok: raise ValueError(msg)

def sha(raw): return hashlib.sha256(raw).hexdigest()

def audit(root):
    with ExitStack() as stack:
        zs={}
        for k,(aid,digest) in ARTIFACTS.items():
            p=root/f'github-actions-artifact-{aid}.zip'
            check(sha(p.read_bytes())==digest,f'{k} archive hash')
            zs[k]=stack.enter_context(zipfile.ZipFile(p))
        def load(k,name):
            r=json.loads(zs[k].read(name))
            check(r['source_sha']==SOURCE and r['production_authorized'] is False,f'{k} provenance')
            check(r.get('result','PASS')=='PASS',f'{k} verdict')
            return r
        i=load('index','demo-capture-index.json');n=load('n8n','e12-n8n.json');m=load('mattermost','e12-mattermost.json')
        g=load('glpi','glpi-proof/e12-receipt.json');t=load('temporal','e12-temporal.json')
        e=load('gamma','receipt.json');o=load('observability','receipt.json');a=load('alert','receipt.json')
        raw=zs['glpi'].read('v3-observability/e12-cases.json');c=load('glpi','v3-observability/e12-cases.json')
        check(i['workflow_run_id']==RUN and i['modeled_only'] and not i['business_execution'],'index scope')
        def index(rows):
            check(len(rows)==16 and len({r['run_id'] for r in rows})==16,'Run inventory')
            for r in rows: check(len(r['evidence'])==4 and len({x['evidence_id'] for x in r['evidence']})==4,'Evidence inventory')
            return {r['run_id']:(r['incident_id'],r['scenario_id'],{x['evidence_id']:x['payload_hash'] for x in r['evidence']}) for r in rows}
        idx=index(i['cases']);check(idx==index(c['cases'])==index(g['tickets'])==index(t['workflows'])==index(m['cases']),'canonical binding')
        check(len({x for _,_,refs in idx.values() for x in refs})==64,'global Evidence inventory')
        check(n['manifest_sha256']==sha(raw) and sorted(n['run_ids'])==sorted(idx) and n['evidence_count']==64 and n['native_cli_exit_success'] and n['replay_denied'] and not n['execution_submitted'],'n8n binding')
        check(m['response_type']=='ephemeral' and m['canonical_tables_unchanged']==6 and not m['model_inference_qualified'] and not m['browser_qualified'],'Mattermost scope')
        check(not t['business_execution'] and not e['observed_recovery_established'] and o['canonical_counts_unchanged'],'audit scope')
        check(a['canonical_tables_unchanged']==6 and a['same_prometheus_runtime'] and not a['business_incident_binding'] and not a['notification_delivery_qualified'],'alert scope')
        check([a['phases'][x]['up'] for x in ('baseline','firing','recovered')]==[1,0,1],'alert transition')
        def png(k,name,digest):
            raw=zs[k].read(name)
            check(raw[:8]==bytes.fromhex('89504e470d0a1a0a') and raw[12:16]==b'IHDR' and struct.unpack('>II',raw[16:24])==(1920,1080) and sha(raw)==digest,'PNG integrity: '+name)
        mapping={'GAMMA':('gamma','v3-observability/episode-proof/'),'Grafana':('observability','v3-observability/proof/'),'Prometheus':('observability','v3-observability/proof/'),'GLPI':('glpi',''),'Temporal':('temporal','v3-observability/')}
        for f in i['frames']:
            k,prefix=mapping[f['application']];check(f['file'].startswith(prefix),'frame path');png(k,f['file'][len(prefix):],f['sha256'])
        png('alert','alertmanager-active.png',a['phases']['firing']['capture_sha256'])
        check(len(i['frames'])==len({f['sha256'] for f in i['frames']})==22,'frame inventory')
        return {'classification':'V3_E12_PINNED_OFFLINE_CONSOLIDATED_AUDIT','result':'PASS','source_sha':SOURCE,'workflow_run_id':RUN,'archive_count':len(zs),'artifact_sha256':{str(aid):digest for aid,digest in ARTIFACTS.values()},'canonical_incidents':16,'canonical_evidence':64,'native_images_verified':23,'physical_worker_availability':[1,0,1],'business_remediation_qualified':False,'native_n8n_browser_execution_qualified':False,'native_mattermost_browser_qualified':False,'visual_review_performed':False,'production_authorized':False}

if __name__=='__main__':
    print(json.dumps(audit(Path(sys.argv[1])),indent=2,sort_keys=True))
