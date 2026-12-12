import test from 'node:test';
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { arrayBaseline,arraySignals,arrayTransition,arrayCase } from './array-model.mjs';
import { NAS_CANONICAL,nasBaseline,nasTransition,nasView } from './nas-model.mjs';
import { validatedNasSignals } from './nas-observer-signals.mjs';
import { projection } from './mock-projections.mjs';
import { validatedBlockSignals } from './storage-block-observer-signals.mjs';
import { draftEvidence } from './storage-evidence-draft.mjs';
import { projectStorageForExistingRun } from './storage-p2-evidence.mjs';

import { publishStorageEvidence } from './storage-p2-publish.mjs';

const SIM='RUN-1111111111111111', CORE='RUN-2222222222222222';
const INSTANCE='11111111-2222-4444-8888-111111111111';
const CLOCK=Date.parse('2026-12-11T21:23:00.000Z');
function fixture(scenario,op) {
  const clean=arrayBaseline();
  const fault=arrayTransition(clean,scenario,'fault').data;
  const catchingUp=op==='converge'?arrayTransition(fault,scenario,'restore').data:fault;
  const a=op==='fault'?fault:arrayTransition(catchingUp,scenario,op).data;
  const profile='powermax', target='lab-array-01', revision=op==='fault'?1:op==='restore'?2:3;
  const state={source:'SAN_SIMULATOR_LAB',simulated:true,physical_io_verified:false,production_authorized:false,
    profile,target,revision,run_id:SIM,simulator_instance:INSTANCE,scenario,scenario_type:arrayCase(profile,scenario),
    array:a,...arraySignals(a)};
  const packet=projection(state,profile,SIM,'bundle');
  const raw=Buffer.from(JSON.stringify(packet));
  const {mapped,signals}=validatedBlockSignals(packet,profile);
  const x=draftEvidence({classification:'SYNTHETIC_LAB_COLLECTOR_RECEIPT',
    input_sha256:createHash('sha256').update(raw).digest('hex'), observed_at:new Date(CLOCK).toISOString(),
    profile,target,revision,run_id:SIM,simulator_instance:INSTANCE,scenario,candidate_incident_type:mapped,signals,
    core_written:false,evidence_written:false,action_authorized:false,physical_io_verified:false,production_authorized:false},raw);
  const core={mode:'DEMO',synthetic:true,status:'CREATED',run_id:CORE,incident_id:'INC-REPLICA-01',
    scenario_id:mapped,target,simulator_instance:INSTANCE,revision,sim_run_id:SIM,
    profile,input_sha256:x.evidence_request.payload.input_sha256};
  return {x,core};
}
test('real model: restored link with lag still outside RPO is not recovery',()=>{
  const {x,core}=fixture('replication-link','restore');
  const out=projectStorageForExistingRun(x,core,CLOCK);
  assert.equal(out.evidence_request.provenance.run_id,CORE);
  assert.equal(out.evidence_request.payload.run_id,CORE);
  assert.equal(out.evidence_request.payload.source_packet_base64,x.evidence_request.payload.source_packet_base64);
  assert.equal(out.model_observations.signals.replication_link_up,true);
  assert.equal(out.model_observations.signals.target_within_rpo,false);
  assert.equal(out.model_observations.signals.replication_lag_seconds,1800);
  assert.deepEqual(Object.keys(out.model_observations).sort(),['incident_id','observed_at','run_id','signals','source','target']);
  assert.equal(out.submitted,false);
  assert.equal(out.action_authorized,false);
  const fresh=fixture('replication-link','converge');
  assert.equal(projectStorageForExistingRun(fresh.x,fresh.core,CLOCK).model_observations.signals.target_within_rpo,true);
});
test('unmapped local success and lagging remote stay observation only',()=>{
  const {x,core}=fixture('snapshot-copy-lag','fault');
  const out=projectStorageForExistingRun(x,core,CLOCK);
  assert.equal(out.evidence_request,null);
  assert.equal(out.model_observations.signals.snapshot_job_state,'READY');
  assert.equal(out.model_observations.signals.snapshot_copy_state,'LAGGING');
  assert.equal(out.model_observations.signals.target_within_rpo,false);
});
test('fails closed on forged normalized signal, changed bytes, foreign Run, stale read',()=>{
  const {x,core}=fixture('replication-link','restore');
  const y=structuredClone(x); y.evidence_request.payload.signals.target_within_rpo=true;
  assert.throws(()=>projectStorageForExistingRun(y,core,CLOCK),/inconsistent_draft_signals/);
  y.evidence_request.payload.source_packet_base64=Buffer.from('{}').toString('base64');
  assert.throws(()=>projectStorageForExistingRun(y,core,CLOCK),/changed_origin_bytes/);
  for(const bad of [{revision:3},{sim_run_id:CORE},{run_id:SIM},{mode:'LIVE'},{scenario_id:'SAN_CAPACITY'}])
    assert.throws(()=>projectStorageForExistingRun(x,{...core,...bad},CLOCK),/ineligible_core_run/);
  assert.throws(()=>projectStorageForExistingRun(x,core,CLOCK+60001),/stale_or_future/);
  assert.throws(()=>projectStorageForExistingRun(x,core,CLOCK-1),/stale_or_future/);
});

test('PowerScale fixture: SMB unavailable while NFS remains available',()=>{
  const profile='powerscale', target='lab-nas-share-01', scenario='smb-unavailable', revision=1;
  const nas=nasView(nasTransition(nasBaseline(),scenario,'fault').data);
  const state={source:'SAN_SIMULATOR_LAB',simulated:true,physical_io_verified:false,production_authorized:false,
    profile,target,revision,run_id:SIM,simulator_instance:INSTANCE,scenario,scenario_type:NAS_CANONICAL[scenario],nas};
  const packet=projection(state,profile,SIM,'bundle');
  const raw=Buffer.from(JSON.stringify(packet));
  const {mapped,signals}=validatedNasSignals(packet);
  const x=draftEvidence({classification:'SYNTHETIC_LAB_COLLECTOR_RECEIPT',
    input_sha256:createHash('sha256').update(raw).digest('hex'), observed_at:new Date(CLOCK).toISOString(),
    profile,target,revision,run_id:SIM,simulator_instance:INSTANCE,scenario,candidate_incident_type:mapped,signals,
    core_written:false,evidence_written:false,action_authorized:false,physical_io_verified:false,production_authorized:false},raw);
  const core={mode:'DEMO',synthetic:true,status:'CREATED',run_id:CORE,incident_id:'INC-SMB-01',
    scenario_id:mapped,target,simulator_instance:INSTANCE,revision,sim_run_id:SIM};
  const out=projectStorageForExistingRun(x,core,CLOCK);
  assert.equal(out.model_observations.signals.smb_available,false);
  assert.equal(out.model_observations.signals.nfs_available,true);
  assert.equal(out.evidence_request.payload.scenario,'smb-unavailable');
  assert.equal(Object.hasOwn(out.model_observations,'scenario'),false);
});

function portsFor(core, options={}) {
  const calls=[];
  let stored;
  const hash='e'.repeat(64), evidence_id='EVD-3333333333333333';
  const ports={
    async readCoreSelection(rid) {
      calls.push('core');
      assert.equal(rid,CORE);
      return {...core,version:options.drift && calls.length===2 ? 2 : 1};
    },
    async appendEvidence(doc) {
      calls.push('append');
      stored=doc;
      return {evidence_id,payload_hash:hash, ...(options.dup?{deduplicated:true}:{synthetic:true})};
    },
    async readEvidence(id) {
      calls.push('read');
      assert.equal(id,evidence_id);
      return {...stored,evidence_id,payload_hash:hash,
        ...(options.mismatch?{provenance:{...stored.provenance,run_id:SIM}}:{})};
    },
  };
  return {ports,calls,get doc(){return stored;}};
}
test('publisher uses selected Core Run, allowlists fields and confirms evidence',async()=>{
  for (const dup of [false,true]) {
    const {x,core}=fixture('replication-link','restore');
    x.evidence_request.payload.untrusted='ignore';
    x.evidence_request.claim='ignore';
    const f=portsFor(core,{dup});
    const result=await publishStorageEvidence(x,CORE,f.ports,()=>CLOCK);
    assert.deepEqual(f.calls,['core','core','append','read']);
    assert.equal(f.doc.provenance.run_id,CORE);
    assert.equal(f.doc.payload.sim_run_id,SIM);
    assert.equal(Object.hasOwn(f.doc.payload,'untrusted'),false);
    assert.notEqual(f.doc.claim,'ignore');
    assert.equal(result.deduplicated,dup);
    assert.equal(result.evidence_ref.run_id,CORE);
    assert.equal(Object.hasOwn(result.model_observations,'source_packet_base64'),false);
    assert.equal(result.action_authorized,false);
  }
});
test('publisher does not append on stale or changed Core selection',async()=>{
  const {x,core}=fixture('replication-link','restore');
  const f=portsFor(core,{drift:true});
  await assert.rejects(publishStorageEvidence(x,CORE,f.ports,()=>CLOCK),/selection_changed/);
  assert.deepEqual(f.calls,['core','core']);
  const g=portsFor(core);
  await assert.rejects(publishStorageEvidence(x,CORE,g.ports,()=>CLOCK+60001),/stale_or_future/);
  assert.deepEqual(g.calls,['core']);
});
test('publisher rejects wrong-run readback without issuing a second append',async()=>{
  const {x,core}=fixture('replication-link','restore');
  const f=portsFor(core,{mismatch:true});
  await assert.rejects(publishStorageEvidence(x,CORE,f.ports,()=>CLOCK),/readback_mismatch/);
  assert.deepEqual(f.calls,['core','core','append','read']);
});

test('real Evidence PostgreSQL: append and read exact Storage observation', {
  skip: process.env.AIOPS_STORAGE_EVIDENCE_HTTP_TEST !== '1',
},async()=>{
  assert.equal(process.env.GITHUB_ACTIONS,'true');
  assert.equal(process.env.RUNNER_ENVIRONMENT,'github-hosted');
  const {writeFile}=await import('node:fs/promises');
  const now=Date.now();
  const {x,core}=fixture('replication-link','restore');
  x.evidence_request.observed_at=new Date(now).toISOString();
  const origin='http://127.0.0.1:18149';
  async function request(path,doc) {
    const response=await fetch(origin+path,{
      redirect:'error', signal:AbortSignal.timeout(3000),
      ...(doc?{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify(doc)}:{}),
    });
    assert.equal(response.status,200);
    return response.json();
  }
  const health=await request('/health');
  assert.equal(health.component,'evidence');
  assert.equal(health.append_only,true);
  async function query(rid) { return (await request('/api/evidence?run_id='+encodeURIComponent(rid))).items; }
  assert.deepEqual(await query(CORE),[]);
  let appendCalls=0;
  let reads=0;
  const ports={
    async readCoreSelection(rid) {
      assert.equal(rid,CORE);
      return {...core,version:1}; // Explicit fixture; not a qualified Core authority.
    },
    appendEvidence(doc) { appendCalls++; return request('/api/evidence',doc); },
    readEvidence(id) { reads++; return request('/api/evidence/'+id); },
  };
  const first=await publishStorageEvidence(x,CORE,ports,()=>now);
  const again=await publishStorageEvidence(x,CORE,ports,()=>now);
  assert.equal(first.deduplicated,false);
  assert.equal(again.deduplicated,true);
  assert.deepEqual(first.evidence_ref,again.evidence_ref);
  assert.equal(first.model_observations.signals.replication_link_up,true);
  assert.equal(first.model_observations.signals.target_within_rpo,false);
  assert.deepEqual(await query(SIM),[]);
  const rows=await query(CORE);
  assert.equal(rows.length,1);
  assert.equal(rows[0].payload_hash,first.evidence_ref.payload_hash);
  assert.equal(rows[0].payload.sim_run_id,SIM);
  assert.equal(rows[0].provenance.run_id,CORE);
  await writeFile(process.env.RUNNER_TEMP+'/storage-evidence-http.json',JSON.stringify({
    classification:'STORAGE_EVIDENCE_HTTP_POSTGRES_FIXTURE_ONLY',
    evidence_ref:first.evidence_ref, append_requests:appendCalls, id_readbacks:reads,
    repeat_reused_reference:true, run_query_count:rows.length, sim_run_query_count:0,
    core_selection:'fixture', action_authorized:false, no_incident_replay:true,
    signed_oci_qualified:false, production_authorized:false,
  })+'\n',{flag:'wx',mode:0o600});
});


test('live Core intake and Evidence join on one disposable PostgreSQL', {
  skip: process.env.AIOPS_STORAGE_COMBINED_TEST !== '1',
},async()=>{
  assert.equal(process.env.GITHUB_ACTIONS,'true');
  assert.equal(process.env.RUNNER_ENVIRONMENT,'github-hosted');
  const {execFile}=await import('node:child_process');
  const {promisify}=await import('node:util');
  const {writeFile}=await import('node:fs/promises');
  const child=promisify(execFile);
  const token=process.env.AIOPS_INTERNAL_TOKEN;
  assert.match(token,/^[a-f0-9]{64}$/);
  const coreOrigin='http://127.0.0.1:18148', evidenceOrigin='http://127.0.0.1:18149';
  async function http(origin,path,{doc,auth=false,status=200}={}) {
    const headers=doc?{'content-type':'application/json'}:{};
    if(auth) headers.authorization='Bearer '+token;
    const resp=await fetch(origin+path,{headers,redirect:'error',signal:AbortSignal.timeout(3000),
      ...(doc?{method:'POST',body:JSON.stringify(doc)}:{})});
    assert.equal(resp.status,status);
    return resp.json();
  }
  const {x,core}=fixture('replication-link','restore');
  const now=Date.now();
  x.evidence_request.observed_at=new Date(now).toISOString();
  const {scenario_id,sim_run_id,simulator_instance,revision,profile,target,input_sha256}=core;
  const incident={external_id:'CI-STORAGE-P2B-BOUND',title:'Synthetic storage replication LAB',
    severity:'P3',source:'aiops-storage-sim-lab/v1',synthetic:true,
    payload:{classification:'V3_STORAGE_LAB_CORE_BINDING_V1',scenario_id,sim_run_id,
      simulator_instance,revision,profile,target,input_sha256}};
  await http(coreOrigin,'/api/incidents',{doc:incident,status:401});
  const accepted=await http(coreOrigin,'/api/incidents',{doc:incident,auth:true});
  const created=await http(coreOrigin,'/api/runs',{auth:true,doc:{mode:'DEMO',scenario_id,
    incident_id:accepted.incident_id,idempotency_key:'ci-storage-p2b-bound-v1'}});
  const rid=created.run_id;
  assert.match(rid,/^RUN-[A-F0-9]{16}$/);
  assert.notEqual(rid,SIM);
  assert.equal(created.status,'CREATED');
  const before=await http(coreOrigin,'/api/runs/'+rid);
  assert.equal(before.events.length,1);
  assert.equal(before.events[0].event_type,'RUN_CREATED');
  async function query(id) {
    return (await http(evidenceOrigin,'/api/evidence?run_id='+encodeURIComponent(id))).items;
  }
  assert.deepEqual(await query(rid),[]);
  let appendRequests=0, readbacks=0;
  const ports={
    async readCoreSelection(id) {
      const cmd='import json,sys; from core.v3_storage_lab_run_source import read_storage_selection; print(json.dumps(read_storage_selection(sys.argv[1])))';
      const env={PATH:process.env.PATH,PYTHONPATH:'app',DATABASE_URL:'postgresql:///aiops_storage_combined_ci'};
      const {stdout}=await child(process.env.RUNNER_TEMP+'/storage-venv/bin/python',
        ['-B','-c',cmd,id],{env,timeout:3000,maxBuffer:16384});
      return JSON.parse(stdout);
    },
    appendEvidence(doc) { appendRequests++; return http(evidenceOrigin,'/api/evidence',{doc}); },
    readEvidence(id) { readbacks++; return http(evidenceOrigin,'/api/evidence/'+id); },
  };
  await assert.rejects(publishStorageEvidence(x,SIM,ports,()=>now),/Command failed/);
  const wrong=fixture('replication-link','converge').x;
  wrong.evidence_request.observed_at=x.evidence_request.observed_at;
  await assert.rejects(publishStorageEvidence(wrong,rid,ports,()=>now),/unbound_storage_origin|ineligible_core_run/);
  await assert.rejects(publishStorageEvidence(x,rid,ports,()=>now+60001),/stale_or_future/);
  assert.equal(appendRequests,0);
  const first=await publishStorageEvidence(x,rid,ports,()=>now);
  const repeat=await publishStorageEvidence(x,rid,ports,()=>now);
  assert.equal(first.deduplicated,false);
  assert.equal(repeat.deduplicated,true);
  assert.deepEqual(first.evidence_ref,repeat.evidence_ref);
  assert.equal(first.model_observations.signals.replication_link_up,true);
  assert.equal(first.model_observations.signals.target_within_rpo,false);
  assert.deepEqual(await query(SIM),[]);
  const rows=await query(rid);
  assert.equal(rows.length,1);
  assert.equal(rows[0].payload_hash,first.evidence_ref.payload_hash);
  assert.equal(rows[0].payload.sim_run_id,SIM);
  assert.equal(rows[0].provenance.run_id,rid);
  assert.deepEqual(await http(coreOrigin,'/api/runs/'+rid),before);
  await writeFile(process.env.RUNNER_TEMP+'/storage-combined.json',JSON.stringify({
    classification:'STORAGE_AUTHENTICATED_INTAKE_EVIDENCE_DISPOSABLE_LAB',
    evidence_ref:first.evidence_ref, append_requests:appendRequests, id_readbacks:readbacks,
    incident_id:accepted.incident_id, no_auth_status:401, negative_inputs_blocked:3,
    sim_run_query_count:0, run_query_count:1, core_status:before.run.status,
    core_version:before.run.version, repeat_reused_reference:true,
    source_profile:'powermax', link_up:true, within_rpo:false,
    action_authorized:false, no_incident_replay:true, signed_oci_qualified:false,
    production_authorized:false,
  })+'\n',{flag:'wx',mode:0o600});
});

test('publisher refuses stored Core binding for different raw bytes or profile',async()=>{
  const {x,core}=fixture('replication-link','restore');
  for (const change of [{input_sha256:'0'.repeat(64)},{profile:'flasharray'}]) {
    const f=portsFor({...core,...change});
    await assert.rejects(publishStorageEvidence(x,CORE,f.ports,()=>CLOCK),/unbound_storage_origin/);
    assert.deepEqual(f.calls,['core']);
  }
});
