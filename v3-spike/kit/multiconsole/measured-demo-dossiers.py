"""Console-ready historical dossiers, derived from the existing verified archive projector."""
import argparse
import hashlib
import importlib
import json
from pathlib import Path
import re


def require(ok, message):
    if not ok:
        raise ValueError(message)


def render(p):
    require(p['classification']=='V3_HISTORICAL_MEASURED_DEMO_PROJECTION'
            and p['historical_only'] is True and p['live_runtime_bound'] is False
            and p['production_authorized'] is False, 'historical scope')
    require(all(re.fullmatch(r'[a-f0-9]{%d}' % n,p[k]) for k,n in [('source_sha',40),('archive_sha256',64)]),'provenance')
    return render_cases(p, provenance_label='Archive SHA-256', provenance_digest=p['archive_sha256'],
                        classification='V3_MEASURED_HISTORICAL_CONSOLE_DOSSIERS', provenance={'archive_sha256':p['archive_sha256']})


def render_cases(p, *, provenance_label, provenance_digest, classification, provenance):
    profile=p.get('campaign_profile','historical-six')
    require(profile in ('historical-six','unified-two'),'campaign profile')
    plan={(k,v) for k in ('VCENTER_API_DOWN','NAS_PROTOCOL_UNAVAILABLE','NETWORK_PACKET_LOSS') for v in ('RECOVERED','NOT_RECOVERED')} if profile=='historical-six' else {('VCENTER_API_DOWN','RECOVERED'),('NAS_PROTOCOL_UNAVAILABLE','NOT_RECOVERED')}
    n=len(plan)
    rows=[]
    for c in p['cases']:
        rid=c['run_id']; verdict=c['verdict']
        require(re.fullmatch(r'RUN-[A-F0-9]{16}',rid) and c['workflow_id']==rid
                and re.fullmatch(r'INC-CI-INGEST-[a-f0-9]{32}',c['incident_id'])
                and re.fullmatch(r'RUN-[A-F0-9]{16}',c['comparison_run_id']), 'identity')
        require(c['incident_type'] in ('VCENTER_API_DOWN','NAS_PROTOCOL_UNAVAILABLE','NETWORK_PACKET_LOSS')
                and verdict in ('RECOVERED','NOT_RECOVERED') and c['operational_decision']=='DENY', 'LAB case')
        require(c['measurements']=={'baseline':{'success':5,'total':5},'incident':{'success':0,'total':5},
                 'after':{'success':5 if verdict=='RECOVERED' else 0,'total':5}}, 'measurements')
        require(len(c['model_receipts'])==2 and {m['role'] for m in c['model_receipts']}=={'ANALYST','CRITIC'}
                and all(m['status']=='VALIDATED' for m in c['model_receipts']), 'model receipts')
        require(c['action_status']=='FIXTURE_ACTION_COMPLETED' and c['history_events']>0
                and (c['learn_state']=='REFERENCES_ONLY')==(verdict=='RECOVERED'), 'action and Learn scope')
        lines=['HISTORICAL MEASURED LAB — NOT A LIVE INCIDENT',
               'Incident: '+c['incident_id'],'Run: '+rid,'Comparison Run: '+c['comparison_run_id'],
               'Source SHA: '+p['source_sha'],provenance_label+': '+provenance_digest,
               '', '1. PHYSICAL LAB PROBES (SUCCESS / TOTAL)']
        for phase in ('baseline','incident','after'):
            q=c['measurements'][phase]; lines.append(f'{phase.upper()}: {q["success"]}/{q["total"]}')
        lines+=['Component verdict: '+verdict,'','2. RECORDED MODEL REVIEWS']
        for m in sorted(c['model_receipts'],key=lambda x:x['role']):
            lines.append(f'{m["role"]}: {m["model"]} — {m["status"]}; {m["latency_ms"]} ms; {m["total_tokens"]} tokens')
        lines+=['Root cause: UNKNOWN','', '3. RECORDED LAB INTERVENTION',
                'Worker: '+c['action_status'],'Action receipt SHA-256: '+c['action_receipt_sha256'],
                'Temporal workflow: '+rid,'History events: '+str(c['history_events']),
                'History SHA-256: '+c['history_sha256'],'Learn: '+c['learn_state'],
                'Operational decision: DENY','No production or live action authorization.','', '4. CANONICAL EVIDENCE']
        for group,count in [('original_evidence',4),('comparison_evidence',3)]:
            refs=c[group];require(len(refs)==count,'Evidence count')
            for e in refs:
                require(re.fullmatch(r'EVD-[A-F0-9]{16}',e['evidence_id']) and re.fullmatch(r'[a-f0-9]{64}',e['payload_hash']),'Evidence reference')
                lines.append(group+': '+e['evidence_id']+' '+e['payload_hash'])
        text='\n'.join(lines)
        rows.append({'run_id':rid,'incident_id':c['incident_id'],'comparison_run_id':c['comparison_run_id'],
                     'incident_type':c['incident_type'],'verdict':verdict,'evidence':c['original_evidence']+c['comparison_evidence'],
                     'glpi':{'name':'[HISTORICAL LAB] '+c['incident_type']+' — '+verdict+' — '+rid,'content':text},
                     'mattermost':{'response_type':'ephemeral','text':text},
                     'text_sha256':hashlib.sha256(text.encode()).hexdigest()})
    require(len(rows)==n and len({r[k] for r in rows for k in ('run_id','comparison_run_id')})==2*n
            and len({e['evidence_id'] for r in rows for e in r['evidence']})==7*n,'complete inventory')
    require({(r['incident_type'],r['verdict']) for r in rows}==plan,'planned outcomes')
    return {'classification':classification,'source_sha':p['source_sha'],'campaign_profile':profile,
            **provenance,'historical_only':True,'live_runtime_bound':False,
            'production_authorized':False,'cases':rows}


def main():
    a=argparse.ArgumentParser();a.add_argument('archive',type=Path);a.add_argument('sha256');a.add_argument('output',type=Path);args=a.parse_args()
    p=importlib.import_module('measured-demo-projection').project(args.archive,args.sha256)
    with args.output.open('x') as f: json.dump(render(p),f,sort_keys=True,indent=2)

if __name__=='__main__': main()
