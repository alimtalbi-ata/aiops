#!/usr/bin/env python3
"""Offline audit of AIOPS V3 installed-client LAB receipts; no runtime or inference.
Usage: python audit_client_autonomy.py ARCHIVE EXACT_SOURCE_SHA [--self-test]
Integrity and consistency, not independent proof of runtime execution or signature.
"""
import argparse, copy, hashlib, json, re, statistics, struct, zipfile
from datetime import datetime
from pathlib import Path
from audit_worker_history import audit as audit_worker_history
from capacity_navigation_contract import validate_navigation

FAMILIES = {'CPU_SATURATION', 'DISK_CAPACITY', 'DB_CONNECTION_SATURATION'}

def check(ok, reason):
    if not ok: raise ValueError(reason)

def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()).hexdigest()

def read_archive(path):
    with zipfile.ZipFile(path) as z:
        names=z.namelist()
        check(len(names)==len(set(names)) and len(names)<=100, 'archive inventory')
        check(sum(i.file_size for i in z.infolist())<=50*1024*1024, 'archive size')
        check(z.testzip() is None, 'archive CRC')
        files={}
        for name in names:
            if name.endswith(('.json','.png')):
                base=Path(name).name
                check(base not in files, 'ambiguous basename')
                files[base]=json.loads(z.read(name)) if name.endswith('.json') else z.read(name)
        return files

def audit_decision_chain(case, readback, *, disputed):
    """Check the installed capacity exercise against its expected LAB response."""
    review = case['review']
    hand = review['handoff']
    decision = hand['decision']
    record = review['receipt']['record']
    wrapper = case['plan']
    plan = wrapper['plan']
    obs = wrapper['observation']
    run, family = case['original_run_id'], case['incident_type']
    state = 'DISPUTED' if disputed else 'CANDIDATE_ONLY'
    check(decision['state'] == record['state'] == review['state'] == state
          and decision['context_sha256'] == record['context_sha256']
          and sorted(x['role'] for x in record['invocations']) == ['ANALYST', 'CRITIC'],
          'paired review state')
    check(all(x['production_authorized'] is False and x['operational_decision'] == 'DENY'
              for x in (decision, wrapper, plan, obs))
          and wrapper['action_authorized'] is plan['action_authorized'] is False
          and plan['root_cause'] == 'UNKNOWN' and plan['causality_established'] is False
          and plan['approval_required'] is True, 'proposal authority')
    check(plan['review_id'] == wrapper['review_id'] == review['review_id']
          and plan['review_receipt_sha256'] == decision['receipt_sha256'] == readback['review_sha256']
          and plan['decision_sha256'] == hand['decision_sha256']
          and digest(plan) == wrapper['plan_sha256'], 'proposal decision binding')
    check(plan['run_id'] == obs['run_id'] == run and plan['incident_id'] == obs['incident_id']
          and plan['incident_type'] == obs['incident_type'] == family and obs['phase'] == 'FAULT'
          and plan['observation_sha256'] == digest(obs)
          and obs['target_id'] == case['detection']['target_id'], 'proposal observation')
    analyst, critic = decision['analyst'], decision['critic']
    candidate = analyst['candidate_id']
    check(analyst['verdict'] == 'SELECT_CANDIDATE' and candidate and candidate == critic['candidate_id']
          and critic['verdict'] == ('CHALLENGE_CANDIDATE' if disputed else 'AGREE_CANDIDATE'),
          'unexpected analyst or critic verdict')
    refs = decision['observed_evidence']
    ids = {x['evidence_id'] for x in refs}
    original = [x for x in refs if x['run_id'] == run]
    check(len(ids) == len(refs) == 3 and len(original) == 2
          and {x['run_id'] for x in refs} == {run, review['support_run_id']} == set(decision['run_ids'])
          and all(x['incident_id'] == obs['incident_id'] for x in original)
          and all(sorted(role['evidence_ids']) == sorted(ids) for role in (analyst, critic)),
          'paired evidence selection')
    if disputed:
        check(case['scenario'] == 'REVERSE_OBSERVATION_ORDER'
              and case['reason'] == plan['reason'] == 'NO_AGREED_CANDIDATE'
              and wrapper['decision'] == plan['state'] == 'ESCALATE'
              and plan['candidate_id'] is plan['lab_action'] is None
              and plan['max_attempts'] == 0 and plan['observed_evidence'] == [], 'dispute must escalate')
    else:
        actions = {'CPU_SATURATION':'STOP_LAB_CPU_LOAD', 'DISK_CAPACITY':'REMOVE_LAB_FIXTURE_FILES',
                   'DB_CONNECTION_SATURATION':'RELEASE_LAB_CONNECTIONS'}
        check(wrapper['decision'] == 'POLICY_REVIEW_REQUIRED' and plan['state'] == 'PROPOSED'
              and plan['candidate_id'] == candidate and plan['observed_evidence'] == refs
              and plan['max_attempts'] == 1 and plan['lab_action'] == {
                  'action': actions[family], 'resource': obs['resource'], 'target_id': obs['target_id']}
              and wrapper['fresh_observation'] == case['fresh_observation']
              and plan['fresh_observation_sha256'] == digest(case['fresh_observation']), 'wrong LAB proposal')
        verify = case['verification']
        check(verify['incident_type'] == family and verify['worker_action_verified'] is True
              and verify['causality_established'] is verify['production_authorized'] is False
              and verify['action_authorized'] is False and verify['operational_decision'] == 'DENY'
              and sorted(verify['original_evidence'], key=lambda x:x['evidence_id']) ==
                  sorted([dict(evidence_id=x['evidence_id'], payload_hash=x['payload_hash'])
                          for x in original], key=lambda x:x['evidence_id']), 'verification source evidence')
    return dict(incident_type=family, run_id=run, review_id=review['review_id'],
                analyst=analyst['verdict'], critic=critic['verdict'], proposal=plan['state'],
                action=None if disputed else actions[family], outcome=case['status'],
                decision_sha256=hand['decision_sha256'], plan_sha256=wrapper['plan_sha256'],
                verification_sha256=readback.get('verification_sha256') if not disputed else None)


def audit(files, sha, *, require_worker_history=False, require_detection=False, require_navigation=False):
    check(re.fullmatch('[a-f0-9]{40}',sha) is not None, 'source SHA syntax')
    p,s,r,b=(files[n] for n in ('capacity-preparation-proof.json','capacity-start-proof.json','capacity-real-ai.json','capacity-real-ai-readback.json'))
    worker_proof=audit_worker_history(r,b,sha,strict=require_worker_history,strict_detection=require_detection)
    a=s['autonomy']; g=s['gamma_advisory']
    check(all(v['source_sha']==sha and v['production_authorized'] is False for v in (p,s,r,b,a,g)), 'source or authority')
    check(all(v['result']=='PASS' for v in (p,s,b,a,g)) and r['result']=='PASS_CONDITIONAL_CAMPAIGN', 'verdict')
    check(p['stopped_containers_preserved']==s['services_healthy']==s['resume']['containers_preserved']==a['installed_containers_preserved']==s['stopped_after_resume']==9, 'installed identity count')
    check(p['roles_prepared']==5 and p['role_reuse_verified'] and s['credentials_preserved'] and s['resume']['credentials_preserved'] and s['resume']['existing_images_preserved'], 'credential/image continuity')
    check(p['actions_submitted']==s['actions_submitted']==s['resume']['actions_submitted']==g['action_attempts']==g['worker_submissions']==0 and a['owner_removed'] is True, 'unexpected setup action')
    check(len(set(g['run_ids']))==3 and g['evidence_count']==6 and g['launcher_reopen_verified'] is True and g['faults_still_present_at_review'] is True, 'prior advisory')
    check(r['prior_reviews']=={g['review_id']:{'receipt_sha256':g['review_sha256'],'decision_sha256':g['decision_sha256']}} and b['prior_reviews_preserved']==1 and a['prior_advisory_review_preserved'] is True, 'prior review continuity')
    check(r['canonical_ledger'] is b['canonical_ledger'] is True and r['fixture_archive_used'] is False and r['worker']=='TEMPORAL', 'campaign provenance')
    check(r['recovered']==r['learned']==r['negative_escalated']==b['recovered']==b['learned']==b['negative_escalated']==a['recovered']==a['learned']==a['negative_escalated']==3, 'outcome counters')
    check(b['inference_performed'] is False and b['workflow_submissions']==0 and a['readback_without_inference_or_submission'] is True, 'readback mutation')
    check(b['ledger_counts']=={'ai_invocation_reviews':10,'ai_decision_handoffs':10,'measured_resolution_memory':3}, 'ledger count')
    groups=(r['cases'],r['negative_cases'],r['recurrences'])
    check(all(len(x)==3 and {c['incident_type'] for c in x}==FAMILIES for x in groups), 'family coverage')
    rows={c['run_id']:c for c in b['cases']}; check(len(rows)==len(b['cases'])==9,'readback run inventory')
    views={}; reviews=set(); runs=set(); calls=[]; timings=[]; learned={}; reuse_verdicts=[]
    chains=[]
    for i,group in enumerate(groups):
        for c in group:
            kind=c['incident_type']; rid=c['original_run_id']; review=c['review']; rec=review['receipt']; hand=review['handoff']; decision=hand['decision']; record=rec['record']; ident=review['review_id']
            check(rid not in runs and ident not in reviews and ident!=g['review_id'], 'duplicate run/review'); runs.add(rid);reviews.add(ident)
            check(digest(record)==rec['receipt_sha256'] and digest(decision)==hand['decision_sha256'], 'review or decision hash')
            check(record['review_id']==decision['review_id']==ident and record['run_ids']==decision['run_ids']==review['run_ids'] and rid in review['run_ids'], 'review identity')
            check(decision['receipt_sha256']==rec['receipt_sha256'] and decision['production_authorized'] is decision['action_authorized'] is False and record['production_authorized'] is False, 'review authority')
            rb=rows[rid]; check(rb['incident_type']==kind and rb['review_id']==ident and rb['status']==c['status'], 'readback identity')
            if 'detection' in c or 'detection_sha256' in rb:
                detection=c['detection']
                check(digest(detection)==rb['detection_sha256'] and detection['incident_type']==kind
                    and detection['classification']=='SYNTHETIC_LAB_PERIODIC_CAPACITY_DETECTION'
                    and detection['state']=='DETECTED' and detection['observation_count']==4
                    and len(detection['baseline_windows'])==len(detection['fault_windows'])==2
                    and detection['action_authorized'] is detection['production_authorized'] is False
                    and detection['operational_decision']=='DENY','periodic detection binding')
            check(len(record['invocations'])==review['invocations'] and all(v['status']=='VALIDATED' for v in record['invocations']), 'invocations')
            calls+=record['invocations']
            if i < 2 and (require_detection or 'detection' in c):
                chains.append(audit_decision_chain(c, rb, disputed=i==1))
            if i==0:
                v=c['verification']; l=c['learn']; m=l['record']; fresh=c['fresh_observation']; temporal=c['temporal']
                check(c['status']==v['status']==m['outcome']=='RECOVERED' and c['worker_submissions']==c['action_attempts']==temporal['attempt']==1 and temporal['workflow_id']==rid, 'recovery or workflow')
                check(c['receipt_sha256']==temporal['receipt_sha256']==v['receipt_sha256']==m['action_receipt_sha256']==rb['receipt_sha256'], 'action receipt link')
                check(digest(c['plan']['plan'])==c['plan_sha256']==m['plan_sha256'] and digest(v)==m['verification_sha256']==rb['verification_sha256'] and digest(temporal)==m['temporal_history_sha256']==rb['history_sha256'], 'plan/verify/temporal digest')
                check(v['policy_readback_sha256']==m['policy_readback_sha256']==rb['policy_sha256'], 'Policy link')
                check(digest(m)==l['case_sha256']==rb['case_sha256'] and m['case_id']==l['case_id']==rb['case_id'] and rb['learned'] is True, 'Learn hash')
                check(m['review_id']==ident and m['review_receipt_sha256']==rec['receipt_sha256']==rb['review_sha256'] and m['decision_sha256']==hand['decision_sha256'], 'Learn review link')
                check(m['source_run_id']==v['original_run_id']==rid and m['comparison_run_id']==v['comparison_run_id']==c['comparison_run_id'] and m['refresh_run_id']==fresh['run_id'], 'Learn run link')
                check(all(m[k] is False for k in ('production_authorized','action_authorized','observed_evidence','causality_established')) and m['operational_decision']=='DENY', 'Learn authority')
                check(m['measurements']==v['measurements'] and v['fresh_post_action_observation'] is True, 'measurement binding')
                measurements=m['measurements']; times=[datetime.fromisoformat(measurements[k]['at']) for k in ('baseline','fault','after')]
                if 'detection' in c:
                    check(c['detection']['baseline_windows'][-1]==measurements['baseline']
                        and c['detection']['fault_windows'][-1]==measurements['fault'],'detection/Verify measurement link')
                check(times[0]<=times[1]<times[2] and measurements['after']['a']==c['receipt_sha256'], 'measurement ordering')
                before,fault,after=(measurements[k]['m'] for k in ('baseline','fault','after'))
                if kind=='CPU_SATURATION': check([x['load_process_active'] for x in (before,fault,after)]==[False,True,False], 'CPU recovery')
                elif kind=='DISK_CAPACITY': check(before['free_bytes']==after['free_bytes']>fault['free_bytes'] and after['used_bytes']==0, 'disk recovery')
                else: check(before['active_connections']==after['active_connections']==0<fault['active_connections'] and [x['query_ok'] for x in (before,fault,after)]==[True,False,True], 'SQL recovery')
                timings.append((times[2]-times[1]).total_seconds());learned[kind]=l
                for run,flag in ((rid,True),(c['comparison_run_id'],True),(fresh['run_id'],False)):
                    check(run not in views,'duplicate view');views[run]=flag
            else:
                check(c['worker_submissions']==c['action_attempts']==0 and c['workflow_readback']=='NOT_FOUND' and rb['learned'] is False and 'learn' not in c, 'non-action outcome')
                if i==1:
                    denial=c['policy_http']; check(c['status']=='ESCALATED' and c['fault_still_present'] is True and denial['http_status']==409 and denial['admission_granted'] is False and denial['action_receipts_unchanged'] is True and denial['verified_context_sha256']==digest(c['plan']), 'Policy refusal')
                    for run in (rid,c['fresh_observation']['run_id']):
                        check(run not in views,'duplicate view');views[run]=False
                else:
                    ctx=review['learned_context'];refs=ctx['references'];l=learned[kind]
                    check(c['status']=='ADVISORY_ONLY' and rb['learned_context']==ctx and len(refs)==1, 'recurrence context')
                    ref=refs[0];check(ref['reference_id']==l['case_id'] and ref['sha256']==l['case_sha256'] and ref['run_id']==l['record']['source_run_id'] and ref['run_id'] not in review['run_ids'] and ref['observed_evidence'] is False, 'cross-run Learn reuse')
                    check(ctx['context_sha256']==record['context_sha256'] and set(ctx['model_reviews'])=={'ANALYST','CRITIC'}, 'model reuse context')
                    for role, verdicts in ctx['model_reviews'].items():
                        check(set(verdicts)=={ref['citation_id']} and verdicts[ref['citation_id']] in ('APPLICABLE_CHECK','NOT_APPLICABLE','UNCERTAIN'), 'model reuse review')
                        verdict=verdicts[ref['citation_id']]
                        check((ref['citation_id'] in decision[role.lower()]['reference_ids'])==(verdict=='APPLICABLE_CHECK'), 'model citation binding')
                        reuse_verdicts.append(verdict)
    check(len(runs)==len(reviews)==9 and set(rows)==runs,'campaign coverage')
    actual={v['run_id']:v['learned'] for v in a['gamma_views']};check(len(a['gamma_views'])==len(actual)==len(views)==15 and actual==views,'GAMMA views')
    browser=files.get('capacity-client-browser.json'); png_count=0
    navigation={'strict_pass':False,'transitions':0}
    check(browser is not None or not require_navigation,'navigation browser receipt required')
    check((browser is not None)==('desktop_browser' in a),'browser receipt presence')
    if browser is not None:
        check(browser['source_sha']==sha and browser['result']=='PASS' and browser['inference_performed'] is False and browser['positive_views']==6 and browser['negative_views']==9,'browser receipt')
        check(len(browser['views'])==15 and {v['run_id']:v['learned_reference_present'] for v in browser['views']}==views,'browser views')
        check(digest(browser)==a['desktop_browser']['manifest_sha256'],'browser manifest hash')
        shots=set()
        for v in browser['views']:
            name=v['screenshot'];raw=files[name];h=hashlib.sha256(raw).hexdigest()
            check(h==v['screenshot_sha256'] and h not in shots and raw[:8]==b'\x89PNG\r\n\x1a\n' and struct.unpack('>II',raw[16:24])==(1600,1000),'PNG hash/dimensions');shots.add(h)
        # New receipts include independent UI readback of prior Learn references.
        # Old campaign archives remain auditable without implying this coverage.
        if 'recurrence_views' in browser:
            recurrences={c['original_run_id']:c for c in r['recurrences']}
            rr=browser['recurrence_views']
            check(len(rr)==3 and {v['run_id'] for v in rr}==set(recurrences),'recurrence browser inventory')
            for v in rr:
                review=recurrences[v['run_id']]['review']
                ref=review['learned_context']['references'][0]
                check(v['review_id']==review['review_id'] and v['learn_reference']==ref['reference_id']
                      and v['historical_run_id']==ref['run_id'] and v['model_reviews']=={
                          role:values[ref['citation_id']] for role,values in review['learned_context']['model_reviews'].items()},
                      'recurrence browser binding')
                raw=files[v['screenshot']];h=hashlib.sha256(raw).hexdigest()
                check(h==v['screenshot_sha256'] and h not in shots and raw[:8]==b'\x89PNG\r\n\x1a\n'
                      and struct.unpack('>II',raw[16:24])==(1600,1000),'recurrence PNG hash/dimensions')
                shots.add(h)
        png_count=len(shots)
        navigation=validate_navigation(r,browser,strict=require_navigation)
    reopened=a.get('post_action_stack_restart')
    if reopened is not None: check(reopened['result']=='PASS' and reopened['containers_preserved']==reopened['services_healthy']==9 and reopened['actions_submitted']==0,'post-action restart')
    quality = dict(scope='LAB_CAPACITY_PAIRED_CONTROLS', root_cause='UNKNOWN',
                   expected=6, verified=len(chains), chains=chains,
                   agreements_recovered=sum(x['critic']=='AGREE_CANDIDATE' for x in chains),
                   challenges_escalated=sum(x['critic']=='CHALLENGE_CANDIDATE' for x in chains),
                   model_abstentions=sum(x['critic']=='ABSTAIN' for x in chains))
    return {'decision_quality':quality,'integrity_pass':True,'worker_history':worker_proof,'source_sha':sha,'recovered':3,'escalated':3,'recurrences':3,'validated_calls':len(calls),'tokens':sum(v['total_tokens'] for v in calls),'median_fault_to_after_s':statistics.median(timings),'gamma_views':15,'reuse_verdicts':{v:reuse_verdicts.count(v) for v in sorted(set(reuse_verdicts))},'desktop_png':png_count,'navigation':navigation,'post_action_restart_receipt_present':reopened is not None,'runtime_independently_executed':False,'l4_ready':False}

def self_test(files,sha,*,require_worker_history=False,require_detection=False,require_navigation=False):
    r='capacity-real-ai.json';s='capacity-start-proof.json';b='capacity-real-ai-readback.json'
    mutations=[('wrong source',lambda f:f[r].update(source_sha='0'*40)),('alter review',lambda f:f[r]['cases'][0]['review']['receipt']['record'].update(state='FORGED')),('replay action',lambda f:f[r]['negative_cases'][0].update(action_attempts=1)),('alter Learn',lambda f:f[r]['cases'][0]['learn']['record'].update(observed_evidence=True)),('swap recurrence',lambda f:f[r]['recurrences'][0]['review']['learned_context']['references'][0].update(run_id='RUN-0000000000000000')),('duplicate Run',lambda f:f[r]['cases'][1].update(original_run_id=f[r]['cases'][0]['original_run_id'])),('wrong Policy digest',lambda f:f[r]['cases'][0]['verification'].update(policy_readback_sha256='0'*64)),('readback inference',lambda f:f[b].update(inference_performed=True)),('wrong UI identity',lambda f:f[s]['autonomy']['gamma_views'][0].update(learned=False)),('missing container',lambda f:f[s]['autonomy'].update(installed_containers_preserved=8))]
    if require_detection:
        def alter_decision(files, change):
            hand=files[r]['negative_cases'][0]['review']['handoff']
            change(hand['decision'])
            hand['decision_sha256']=digest(hand['decision'])
        mutations.extend([
            ('relabel dispute', lambda f:alter_decision(f, lambda d:d['critic'].update(verdict='AGREE_CANDIDATE'))),
            ('foreign evidence', lambda f:alter_decision(f, lambda d:d['analyst'].update(evidence_ids=[]))),
            ('missing plan binding', lambda f:f[r]['cases'][0]['plan'].update(plan_sha256='0'*64)),
            ('foreign observation', lambda f:f[r]['cases'][0]['plan'].update(observation=f[r]['cases'][1]['plan']['observation'])),
            ('substitute negative scenario', lambda f:f[r]['negative_cases'][0].update(scenario='CONTROL')),
            ('wrong negative review', lambda f:next(x for x in f[b]['cases'] if x['status']=='ESCALATED').update(review_sha256='0'*64)),
        ])
        mutations.extend([('all detections missing',lambda f:[c.pop('detection') for g in ('cases','negative_cases','recurrences') for c in f[r][g]]),
            ('missing readback detection',lambda f:f[b]['cases'][0].pop('detection_sha256'))])
    for label,mutate in mutations:
        changed=copy.deepcopy(files);mutate(changed)
        try: audit(changed,sha,require_worker_history=require_worker_history,require_detection=require_detection,require_navigation=require_navigation)
        except (ValueError,KeyError,TypeError): continue
        raise ValueError('mutation accepted: '+label)
    return len(mutations)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('archive');p.add_argument('source_sha');p.add_argument('--self-test',action='store_true');p.add_argument('--require-worker-history',action='store_true');p.add_argument('--require-detection',action='store_true');p.add_argument('--require-navigation',action='store_true');args=p.parse_args()
    files=read_archive(args.archive);result=audit(files,args.source_sha,require_worker_history=args.require_worker_history,require_detection=args.require_detection,require_navigation=args.require_navigation)
    if args.self_test:result['mutations_rejected']=self_test(files,args.source_sha,require_worker_history=args.require_worker_history,require_detection=args.require_detection,require_navigation=args.require_navigation)
    result['archive_sha256']=hashlib.sha256(Path(args.archive).read_bytes()).hexdigest();print(json.dumps(result,indent=2,sort_keys=True))