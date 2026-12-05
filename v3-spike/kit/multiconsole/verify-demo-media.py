"""Verify native demonstration media for one measured campaign; no runtime or replay."""
import hashlib,json,struct,sys,zipfile
from pathlib import Path

CAMPAIGN_SHA='cd6e3dba6dd20b5295c1d80f69829d1dd7cad337'
GRAFANA_SHA='369038f68563affed7c89edfa567c35939b8bef2'
ARCHIVES={15937889083:'d29de7dcd026e559444d59dd5388a5fcfbf91d1c7af3addf22701ad94f687aad',15939287436:'48bcb95583d5b3045228c6475b91b0bd31d870be8517d66c580bc795667c59c7'}
def check(ok,msg):
    if not ok: raise ValueError(msg)
def sha(raw): return hashlib.sha256(raw).hexdigest()
def digest(obj): return sha(json.dumps(obj,sort_keys=True,separators=(',',':'),ensure_ascii=True,allow_nan=False).encode('ascii'))
def audit(campaign,supervision):
    media=[]
    with zipfile.ZipFile(campaign) as a,zipfile.ZipFile(supervision) as b:
        for path,aid in ((campaign,15937889083),(supervision,15939287436)):
            check(sha(path.read_bytes())==ARCHIVES[aid],'archive hash')
        def read(z,n): return json.loads(z.read(n))
        def png(z,aid,n,expected,app,kind,run=None,viewport=None):
            raw=z.read(n); check(raw[:8]==b'\x89PNG\r\n\x1a\n' and sha(raw)==expected,'PNG hash')
            size=list(struct.unpack('>II',raw[16:24])); check(all(v>0 for v in size),'PNG dimensions')
            if kind=='FULL_VIEWPORT': check(size==viewport,'desktop dimensions')
            media.append(dict(artifact_id=aid,path=n,sha256=expected,app=app,kind=kind,run_id=run,png_dimensions=size,viewport=viewport))
        binding=read(a,'enterprise-measured-binding.json'); cases={x['run_id']:x for x in binding['cases']}
        check(binding['result']=='PASS' and binding['source_sha']==CAMPAIGN_SHA and not binding['production_authorized'] and len(cases)==6,'binding')
        def identity(c,refs): return (c['incident_id'],c['comparison_run_id'],c['incident_type'],c['verdict'],{e['evidence_id']:e['payload_hash'] for e in refs})
        canonical={k:identity(c,c['original_evidence']+c['comparison_evidence']) for k,c in cases.items()}
        check(len({e for x in canonical.values() for e in x[-1]})==42,'evidence inventory')
        g=read(a,'glpi-proof/historical-receipt.json'); m=read(a,'mm-proof/historical-receipt.json'); t=read(a,'enterprise-temporal-readback.json'); gamma=read(a,'enterprise-gamma-captures/receipt.json')
        for r in (g,m,t,gamma): check(r['result']=='PASS' and r['source_sha']==CAMPAIGN_SHA and not r['production_authorized'],'console scope')
        for r in (g,m): check(r['same_campaign_runtime_verified'] and r['binding_sha256']==digest(binding) and r['report_sha256']==binding['report_sha256'],'binding hash')
        check(canonical=={c['run_id']:identity(c,c['evidence']) for c in g['tickets']}=={c['run_id']:identity(c,c['evidence']) for c in m['cases']},'console identities')
        check({c['run_id']:c['text_sha256'] for c in g['tickets']}=={c['run_id']:c['text_sha256'] for c in m['cases']} and m['canonical_tables_unchanged']==6 and m['browser_qualified'] is False,'ChatOps scope')
        check(t['report_sha256']==binding['report_sha256'] and t['new_actions']==t['new_workflows']==0,'Temporal scope')
        check({(c['run_id'],c['history_sha256'],c['verdict']) for c in t['workflows']}=={(k,c['history_sha256'],c['verdict']) for k,c in cases.items()},'Temporal identity')
        check(len(gamma['cases'])==24 and gamma['captures']==72 and gamma['no_response_fixtures'] is True,'GAMMA scope')
        for c in gamma['cases']:
            rid=c['run_id'];check(c['comparison_run_id']==cases[rid]['comparison_run_id'] and c['verdict']==cases[rid]['verdict'],'GAMMA identity')
            for f in c['captures']:
                kind='FULL_VIEWPORT' if f['file'].endswith('-overview.png') else 'ELEMENT_DETAIL'
                png(a,15937889083,'enterprise-gamma-captures/'+f['file'],f['sha256'],'GAMMA',kind,rid,c['viewport'])
        for rid,c in cases.items():
            prefix='enterprise-temporal-captures/'+rid+'/'
            r=read(a,prefix+'receipt.json');check(r['result']=='PASS' and r['source_sha']==CAMPAIGN_SHA and r['workflow_id']==rid and r['history_sha256']==c['history_sha256'] and r['forwarded_nonread_requests']==0,'Temporal capture')
            png(a,15937889083,prefix+'temporal-history.png',r['capture_sha256'],'Temporal','FULL_VIEWPORT',rid,[1920,1080])
        r=read(a,'glpi-proof/historical-capture/receipt.json');check(r['result']=='PASS' and r['binding_sha256']==digest(binding) and r['canonical_readback_unchanged'] and r['business_writes_forwarded']==0,'GLPI capture')
        for rid in cases:
            n='glpi-history-'+rid+'.png';png(a,15937889083,'glpi-proof/historical-capture/'+n,r['captures'][n],'GLPI','FULL_VIEWPORT',rid,[1920,1080])
        prom=read(b,'native-receipt.json'); r=read(b,'grafana-history-receipt.json'); exp=read(b,'receipt.json')
        check(prom['result']==r['result']=='PASS' and prom['source_sha']==r['source_sha']==GRAFANA_SHA and prom['native_samples']==r['raw_samples_verified']==180 and r['query_count']==72 and r['browser_qualified'],'supervision scope')
        check(prom['archive_sha256']==r['archive_sha256']==ARCHIVES[15937889083] and r['campaign_binding_sha256']==digest(binding) and r['campaign_report_sha256']==binding['report_sha256'] and set(r['run_ids'])==set(cases),'supervision provenance')
        check({(x['run_id'],x['incident_id'],x['verdict']) for x in exp['rows']}=={(k,c['incident_id'],c['verdict']) for k,c in cases.items()} and len(exp['rows'])==90,'measurement identity')
        check(prom['openmetrics_sha256']==sha(b.read('historical-probes.om')) and prom['readback_sha256']==sha(b.read('native-readback.om')),'metrics integrity')
        for n,h in r['captures'].items(): png(b,15939287436,n,h,'Grafana','FULL_VIEWPORT',viewport=[1920,1080])
        native=read(b,'prometheus-console/receipt.json')
        check(native['result']=='PASS' and native['source_sha']==GRAFANA_SHA and native['historical_source_sha']==CAMPAIGN_SHA and native['browser_qualified'] is True and native['historical_only'] is True and native['live_runtime_bound'] is False and native['production_authorized'] is False,'Prometheus browser scope')
        check(native['campaign_binding_sha256']==digest(binding) and native['campaign_report_sha256']==binding['report_sha256'] and native['archive_sha256']==ARCHIVES[15937889083],'Prometheus provenance')
        check(native['native_phase_rows']==18 and len(native['queries'])==3,'phase inventory')
        families={c['incident_type'] for c in cases.values()}
        check({q['incident_type'] for q in native['queries']}==families,'domain coverage')
        for q in native['queries']:
            family=q['incident_type']; ids=sorted(k for k,c in cases.items() if c['incident_type']==family)
            check(len(ids)==2 and q['run_ids']==ids and q['api_verified'] is True and q['browser_verified'] is True and q['matched_query_responses']>=1 and q['blocked_nonread']==0,'native query identity')
            n=family.lower()+'.png';png(b,15939287436,'prometheus-console/'+n,native['captures'][n],'Prometheus','FULL_VIEWPORT',viewport=[1920,1080])
            media[-1]['related_run_ids']=ids
        check(len(media)==len({x['sha256'] for x in media})==89,'distinct media')
        check({(x['artifact_id'],x['path']) for x in media}=={(aid,n) for z,aid in ((a,15937889083),(b,15939287436)) for n in z.namelist() if n.endswith('.png')},'complete PNG inventory')
        check(sum(x['kind']=='FULL_VIEWPORT' for x in media)==41,'desktop inventory')
        return {'classification':'V3_MEASURED_CAMPAIGN_DEMO_MEDIA_INDEX','result':'PASS','campaign_source_sha':CAMPAIGN_SHA,'campaign_report_sha256':binding['report_sha256'],'campaign_binding_sha256':digest(binding),'supervision_source_sha':GRAFANA_SHA,'archive_sha256':ARCHIVES,'case_count':6,'evidence_count':42,'run_ids':sorted(cases),'full_viewports':41,'element_details':48,'media':media,'mattermost_browser_qualified':False,'n8n_same_campaign_qualified':False,'prometheus_browser_qualified':True,'historical_only':True,'live_runtime_bound':False,'production_authorized':False}
if __name__=='__main__':
    a,b,out=map(Path,sys.argv[1:]); result=audit(a,b)
    with out.open('x') as f: json.dump(result,f,sort_keys=True,indent=2)
