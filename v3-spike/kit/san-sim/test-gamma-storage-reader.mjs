// Minimal contract test: the existing mock projection and draft encoder produce the input.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { createHash, webcrypto } from 'node:crypto';
import { projection } from './mock-projections.mjs';
import { draftEvidence } from './storage-evidence-draft.mjs';
import { NAS_PROFILES, NAS_CASES, NAS_CANONICAL, nasBaseline, nasTransition, nasView } from './nas-model.mjs';
import { validatedNasSignals } from './nas-observer-signals.mjs';
import { ARRAY_PROFILES, ARRAY_CASES, arrayBaseline, arraySignals, arrayTransition, arrayCase } from './array-model.mjs';
const html=readFileSync(new URL('../../vertical/operator.html',import.meta.url),'utf8');
const codec=html.match(/\/\* STORAGE_DEMO_READER:[\s\S]*?\/\* END_STORAGE_DEMO_READER \*\//);
assert.ok(codec,'storage reader must be part of shipped GAMMA');
const { decodeStorageDemoDraft, storageDemoSeries, storageDemoSymptom }=new Function(codec[0]+';return {decodeStorageDemoDraft,storageDemoSeries,storageDemoSymptom};')();
const run='RUN-1234567890ABCDEF', instance='11111111-2222-3333-4444-555555555555';
function draft(profile, scenario, state, revision, inst=instance){
 const nas=['ontap-nas','flashblade','powerscale'].includes(profile);
 const common={source:'SAN_SIMULATOR_LAB',simulated:true,physical_io_verified:false,production_authorized:false,profile,run_id:run,simulator_instance:inst,revision,target:nas?'lab-nas-share-01':'lab-array-01',scenario,scenario_type:nas?NAS_CANONICAL[scenario]:arrayCase(profile,scenario)};
 const p=projection(nas?{...common,nas:nasView(state)}:{...common,array:state,...arraySignals(state),snapshot_copy_ok:state.copy.state==='SYNCED'},profile,run,'bundle');
 const raw=Buffer.from(JSON.stringify(p)+'\n');
 let mapped,signals;
 if(nas)({mapped,signals}=validatedNasSignals(p));
 else{
  const c=p.data.capacity,a=p.data.paths,r=p.data.replication,s=p.data.snapshots,x=p.data.copies;
  mapped=p.scenario_type;signals={pool_free_bytes:c.free_bytes,pool_min_free_bytes:c.min_free_bytes,active_paths:a.active_paths,replication_link_up:r.volume_link_up,replication_lag_seconds:r.volume_lag_seconds,replication_rpo_seconds:r.volume_rpo_seconds,snapshot_job_state:s.local_state,snapshot_last_success_age_seconds:s.last_success_age_seconds,snapshot_copy_state:x.remote_state,snapshot_copy_lag_seconds:x.lag_seconds,snapshot_copy_rpo_seconds:x.rpo_seconds,target_within_rpo:r.target_within_rpo};
 }
 return draftEvidence({classification:'SYNTHETIC_LAB_COLLECTOR_RECEIPT',observed_at:new Date(1760000000000+revision*1000).toISOString(),profile,run_id:run,simulator_instance:inst,revision,target:common.target,scenario,candidate_incident_type:mapped,input_sha256:createHash('sha256').update(raw).digest('hex'),signals,core_written:false,evidence_written:false,action_authorized:false,physical_io_verified:false,production_authorized:false},raw);
}
const decode=x=>decodeStorageDemoDraft(JSON.stringify(x),webcrypto.subtle);
const n=nasBaseline(),nf=nasTransition(n,'nfs-unavailable','fault').data,nr=nasTransition(nf,'nfs-unavailable','restore').data;
const nd=[draft('ontap-nas','nfs-unavailable',n,1),draft('ontap-nas','nfs-unavailable',nf,2),draft('ontap-nas','nfs-unavailable',nr,3)];
const series=storageDemoSeries(await Promise.all([nd[2],nd[0],nd[1]].map(decode)));
assert.deepEqual(series.map(x=>x.signals.nfs_available),[true,false,true]);
assert.ok(series.every(x=>x.signals.smb_available));
const a=arrayBaseline(), af=arrayTransition(a,'replication-link','fault').data, ar=arrayTransition(af,'replication-link','restore').data, ac=arrayTransition(ar,'replication-link','converge').data;
const bd=[draft('powermax','replication-link',af,2),draft('powermax','replication-link',ar,3),draft('powermax','replication-link',ac,4)];
const bs=storageDemoSeries(await Promise.all(bd.map(decode)));
assert.deepEqual(bs.map(x=>x.signals.target_within_rpo),[false,false,true]);
assert.deepEqual(bs.map(x=>x.signals.replication_link_up),[false,true,true]);
for(const mutate of [
 x=>{x.evidence_request.payload.input_sha256='0'.repeat(64);},
 x=>{x.evidence_request.payload.signals.nfs_available=false;},
 x=>{x.production_authorized=true;},
 x=>{x.evidence_request.payload.source_packet_base64='YQ==';},
 x=>{x.evidence_request.provenance.run_id=run;}
]){
 const x=structuredClone(nd[0]);mutate(x);await assert.rejects(decode(x));
}
assert.throws(()=>storageDemoSeries([series[0],series[0]]));
assert.throws(()=>storageDemoSeries([series[0],bs[0]]));
const foreign=await decode(draft('ontap-nas','nfs-unavailable',nf,2,'22222222-2222-3333-4444-555555555555'));
assert.throws(()=>storageDemoSeries([series[0],foreign]));
// Check scenario-specific labels on every existing profile/case using real model transitions.
const expected={
 'capacity':['Capacité sous le seuil','Capacité au-dessus ou au seuil'],
 'path-loss':['Multipath dégradé','Deux chemins disponibles'],
 'nfs-unavailable':['NFS indisponible','NFS disponible'],
 'smb-unavailable':['SMB indisponible','SMB disponible'],
 'quota-exhaustion':['Quota épuisé','Quota disponible'],
 'snapshot-failure':['Snapshot local en échec','Snapshot local prêt'],
 'snapshot-copy-lag':['Copie distante hors RPO','Copie distante hors RPO','Copie distante dans le RPO'],
 'replication-link':['Lien de réplication indisponible','Lien disponible · hors RPO','Lien disponible · dans le RPO'],
 'replication-lag':['Lien disponible · hors RPO','Lien disponible · hors RPO','Lien disponible · dans le RPO'],
};
let symptomCases=0;
for(const [profiles,cases,baseline,transition] of [[ARRAY_PROFILES,ARRAY_CASES,arrayBaseline,arrayTransition],[NAS_PROFILES,NAS_CASES,nasBaseline,nasTransition]]){
 for(const profile of profiles)for(const scenario of cases){
  let state=baseline();
  const observations=[];
  const phases=expected[scenario].length===3?['fault','restore','converge']:['fault','restore'];
  for(const [index,phase] of phases.entries()){
   state=transition(state,scenario,phase).data;
   observations.push(await decode(draft(profile,scenario,state,index+1)));
  }
  assert.deepEqual(storageDemoSeries(observations).map(storageDemoSymptom),expected[scenario],profile+' '+scenario);
  symptomCases++;
 }
}
assert.equal(symptomCases,42);
console.log('PASS — 42 profile/scenario combinations; modeled symptom and RPO distinction');
if(process.env.STORAGE_DEMO_FIXTURE_DIR){
 const {writeFileSync,mkdirSync}=await import('node:fs');const {join}=await import('node:path');
 mkdirSync(process.env.STORAGE_DEMO_FIXTURE_DIR,{recursive:true});
 for(const [name,docs] of [['nas',nd],['san',bd]])docs.forEach((d,i)=>writeFileSync(join(process.env.STORAGE_DEMO_FIXTURE_DIR,name+'-'+i+'.json'),JSON.stringify(d)));
}
console.log('PASS — mock/draft integration, NAS protocol isolation, SAN catch-up, 5 altered drafts, duplicate/foreign series');
