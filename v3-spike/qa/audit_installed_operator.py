"""Offline audit of installed OCI GAMMA evidence, never runtime authority."""
import argparse, copy, hashlib, io, itertools, json, zipfile
from pathlib import Path
from PIL import Image

KINDS = {'CPU_SATURATION', 'DISK_CAPACITY', 'DB_CONNECTION_SATURATION'}
STAGES = {'context', 'worker-verify', 'ai-decision'}

def require(ok, reason):
    if not ok: raise ValueError(reason)

def digest(x):
    return hashlib.sha256(json.dumps(x, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()).hexdigest()

def audit(a,b,g,c,l):
    require(len({x['source_sha'] for x in (a,b,g,c,l)})==1, 'source identity')
    require(all(x['production_authorized'] is False for x in (a,b,g,c,l)), 'production authority')
    require(g['target']=='INSTALLED_OCI_GAMMA' and g['read_only_network'] is True and g['inference_performed'] is False and g['result']==c['result']=='PASS', 'installed readback')
    require(c['checkout_required'] is c['product_build'] is c['runner_ci_flags_used'] is c['l4_ready'] is False and l['product_bom']=='NOT_QUALIFIED', 'release scope')
    require(l['capacity_autonomy_from_oci']=='PASS_BOUNDED_LAB', 'release binding')
    require(a['poll_receipts']==b['poll_receipts'] and b['inference_performed'] is False and b['workflow_submissions']==0, 'restart readback')
    byrun={x['run_id']:x for x in b['cases']}; positive={x['original_run_id']:x for x in a['cases']}
    require(len(byrun)==len(b['cases'])==9 and len(positive)==3 and {x['incident_type'] for x in positive.values()}==KINDS, 'case inventory')
    require(all(len(a[k])==3 and {x['incident_type'] for x in a[k]}==KINDS for k in ('negative_cases','recurrences')), 'negative inventory')
    for x in a['cases']+a['negative_cases']+a['recurrences']:
        r=byrun[x['original_run_id']]; review=x['review']; rr=review['receipt']
        require(r['review_id']==review['review_id'] and r['incident_type']==x['incident_type'] and r['status']==x['status'], 'review scope')
        require(rr['receipt_sha256']==digest(rr['record']) and r.get('review_sha256',rr['receipt_sha256'])==rr['receipt_sha256'], 'review hash')
        if x['status']!='RECOVERED':
            require(x['worker_submissions']==x['action_attempts']==0 and x['workflow_readback']=='NOT_FOUND' and r['learned'] is False, 'negative execution')
            if x['status']=='ADVISORY_ONLY': require(r['learned_context']==review['learned_context'], 'recurrence context')
            continue
        v=x['verification']; t=x['temporal']; m=x['learn']; j=x['dispatch_journal']
        require(x['worker_submissions']==x['action_attempts']==t['attempt']==1 and r['learned'] is True, 'worker count')
        require(r['verification_sha256']==digest(v)==j['verification_sha256'] and r['history_sha256']==digest(t)==j['history_sha256'], 'verify/history hash')
        require(r['receipt_sha256']==x['receipt_sha256']==t['receipt_sha256']==v['receipt_sha256']==j['receipt_sha256'], 'receipt scope')
        require(r['case_sha256']==m['case_sha256']==digest(m['record'])==j['learn_sha256'], 'Learn binding')
        require(v['worker_action_verified'] is True and v['learn_eligible'] is True and v['causality_established'] is v['worker_identity_attested'] is False, 'Verify boundary')
        d,=[d for d in b['dispatch_journals'] if d['run_id']==x['original_run_id']]
        require(d['journal_sha256']==digest(j), 'journal readback')
    seen=set()
    for x in g['operator_views']:
        rid=x['run_id']; p=positive[rid]; pair=(rid,x['stage'])
        require(pair not in seen and x['stage'] in STAGES and x['review_id']==p['review']['review_id'] and x['incident_type']==p['incident_type'], 'operator scope')
        require(x['screenshot']==f"operator-{x['stage']}-{x['incident_type']}-{rid}.png", 'operator image name')
        seen.add(pair)
    require(seen==set(itertools.product(positive,STAGES)) and len(g['operator_views'])==c['gamma_operator_views']==9, 'operator inventory')
    require(g['positive_views']==6 and g['negative_views']==9 and len(g['views'])==15 and len(g['recurrence_views'])==3 and c['gamma_browser_views']==18, 'browser inventory')
    require(g['navigation_views'][0]==g['navigation_views'][-1] and len(g['navigation_views'])==c['gamma_navigation']['transitions']==7, 'navigation replay')
    overlap=a['temporal_overlap']; require(overlap==b['temporal_overlap'] and digest(overlap)==c['concurrency']['overlap_sha256'], 'overlap readback')
    require(len(overlap['runs'])==3 and {x['run_id'] for x in overlap['runs']}==set(positive), 'overlap scope')
    for x in overlap['runs']:
        p=positive[x['run_id']]; require(x['receipt_sha256']==p['receipt_sha256'], 'overlap receipt')
        times=x['event_time_ns']; seq=[int(times[k]) for k in ('workflow_started','activity_scheduled','activity_started','activity_completed','workflow_completed')]
        require(seq==sorted(set(seq)), 'event order')
    results={}
    for k in ('activity','workflow'):
        intervals=[(int(x['event_time_ns'][k+'_started']),int(x['event_time_ns'][k+'_completed'])) for x in overlap['runs']]
        common=max(0,min(e for _,e in intervals)-max(s for s,_ in intervals))
        pairs=sum(min(x[1],y[1])>max(x[0],y[0]) for x,y in itertools.combinations(intervals,2))
        require(overlap[k]=={'all_overlap_ns':common,'overlapping_pairs':pairs,'possible_pairs':3} and common==c['concurrency'][k+'_overlap_ns'] and pairs==3, 'overlap calculation')
        results[k+'_overlap_ns']=common
    require(overlap['worker_identity_attested'] is False and a['model_reviews_concurrent'] is False, 'concurrency boundary')
    return results

def main():
    p=argparse.ArgumentParser(); p.add_argument('archive',type=Path); p.add_argument('--sha256',required=True); p.add_argument('--source-sha',required=True); args=p.parse_args()
    require(hashlib.sha256(args.archive.read_bytes()).hexdigest()==args.sha256, 'archive digest')
    with zipfile.ZipFile(args.archive) as z:
        require(z.testzip() is None and len(z.namelist())==len(set(z.namelist())), 'ZIP integrity')
        data=[json.loads(z.read(n)) for n in ('capacity-oci-real-ai.json','capacity-oci-real-ai-readback.json','capacity-oci-browser.json','capacity-oci-campaign.json','lab-release-status.json')]
        a,b,g,c,l=data; require(l['capacity_campaign_sha256']==hashlib.sha256(z.read('capacity-oci-campaign.json')).hexdigest(),'release file hash'); require(a['source_sha']==args.source_sha, 'source SHA'); metrics=audit(*data)
        shots=g['views']+g['recurrence_views']+g['operator_views']; require(len(shots)==len({x['screenshot'] for x in shots})==27,'screenshot inventory')
        dimensions={}; hashes=set()
        for x in shots:
            raw=z.read('capacity-oci-browser/'+x['screenshot']); h=hashlib.sha256(raw).hexdigest(); require(h==x['screenshot_sha256'] and h not in hashes,'image digest'); hashes.add(h)
            with Image.open(io.BytesIO(raw)) as im:
                require(im.format=='PNG','image type'); im.load(); key=f'{im.width}x{im.height}'; dimensions[key]=dimensions.get(key,0)+1
    mutations=('wrong_review','duplicate_stage','negative_worker','journal_hash','overlap','foreign_source','readback_action','release_scope')
    for m in mutations:
        x,y,u,v,w=copy.deepcopy(data)
        if m=='wrong_review': u['operator_views'][0]['review_id']='foreign'
        elif m=='duplicate_stage': u['operator_views'][1]=copy.deepcopy(u['operator_views'][0])
        elif m=='negative_worker': x['negative_cases'][0]['worker_submissions']=1
        elif m=='journal_hash': y['dispatch_journals'][0]['journal_sha256']='0'*64
        elif m=='overlap': x['temporal_overlap']['activity']['all_overlap_ns']+=1; y['temporal_overlap']=copy.deepcopy(x['temporal_overlap']); v['concurrency']['overlap_sha256']=digest(x['temporal_overlap']); v['concurrency']['activity_overlap_ns']+=1; w['capacity_campaign_sha256']=digest(v)
        elif m=='foreign_source': u['source_sha']='0'*40
        elif m=='readback_action': y['workflow_submissions']=1
        else: v['l4_ready']=True; w['capacity_campaign_sha256']=digest(v)
        try: audit(x,y,u,v,w)
        except ValueError: pass
        else: raise ValueError('mutation accepted '+m)
    print(json.dumps(dict(classification='OFFLINE_INSTALLED_OPERATOR_AUDIT_ONLY',source_sha=args.source_sha,operator_views=9,screenshots=27,dimensions=dimensions,mutations_rejected=len(mutations),production_authorized=False,causality_established=False,**metrics),sort_keys=True))

if __name__=='__main__': main()
