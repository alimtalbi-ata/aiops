import test from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { fixture,CORE,CLOCK } from './storage-p2b-case.mjs';
import { projectStorageForExistingRun } from './storage-p2-evidence.mjs';
import { readStorageForDiagnosis } from './storage-p2-readback.mjs';

function example() {
  const {x,core}=fixture('replication-link','restore');
  core.version=1;
  const doc=projectStorageForExistingRun(x,core,CLOCK).evidence_request;
  // Independent canonical hash from the same Python convention as Evidence.
  const hash=spawnSync('python3',['-c',
    "import hashlib,json,sys; print(hashlib.sha256(json.dumps(json.load(sys.stdin),sort_keys=True,separators=(',',':')).encode()).hexdigest())"],
    {input:JSON.stringify(doc.payload),encoding:'utf8'});
  assert.equal(hash.status,0);
  const ref={run_id:CORE,evidence_id:'EVD-3333333333333333',payload_hash:hash.stdout.trim()};
  const row={...doc,evidence_id:ref.evidence_id,payload_hash:ref.payload_hash,
    observed_at:doc.observed_at.replace('Z','+00:00')};
  let reads=0;
  return {core,ref,row,ports:{readCoreSelection:async()=>{reads++;return structuredClone(core);},
    readEvidence:async()=>structuredClone(row)},reads:()=>reads};
}
test('fresh persisted bytes yield observations only, never diagnosis or action',async()=>{
  const {ref,ports,reads}=example();
  const out=await readStorageForDiagnosis(CORE,ref,ports,()=>CLOCK);
  assert.equal(reads(),2);
  assert.equal(out.storage_binding.version,1);
  assert.equal(out.storage_binding.scenario_id,'SAN_REPLICATION_LAG');
  assert.equal(out.model_observations.signals.replication_link_up,true);
  assert.equal(out.model_observations.signals.target_within_rpo,false);
  assert.equal(out.model_observations.signals.replication_lag_seconds,1800);
  assert.deepEqual(Object.keys(out.model_observations).sort(),['incident_id','observed_at','run_id','signals','source','target']);
  assert.equal(out.root_cause,'UNKNOWN');
  assert.equal(out.twin_asset_binding_verified,false);
  assert.equal(out.action_authorized,false);
  assert.equal(out.model_inference_performed,false);
});
test('refuse foreign run or inconsistent persisted payload hash',async()=>{
  const a=example();
  a.row.payload.signals.target_within_rpo=true;
  await assert.rejects(readStorageForDiagnosis(CORE,a.ref,a.ports,()=>CLOCK),/hash_mismatch/);
  const b=example();
  b.row.provenance.incident_id='INC-FOREIGN';
  await assert.rejects(readStorageForDiagnosis(CORE,b.ref,b.ports,()=>CLOCK),/foreign_evidence_binding/);
});
test('refuse changed Core selection and stale observation',async()=>{
  const a=example();
  let n=0;
  a.ports.readCoreSelection=async()=>({...a.core,version:++n});
  await assert.rejects(readStorageForDiagnosis(CORE,a.ref,a.ports,()=>CLOCK),/selection_changed/);
  const b=example();
  await assert.rejects(readStorageForDiagnosis(CORE,b.ref,b.ports,()=>CLOCK+60001),/stale_or_future/);
});

test('native stdin adapter uses persisted snapshots, with exact run binding',()=>{
  const {core,ref,row}=example();
  // Fresh timestamp in the fixture; the payload hash is unchanged.
  row.observed_at=new Date().toISOString();
  const url=new URL('./storage-p2-native-readback.mjs',import.meta.url);
  const input={run_id:CORE,ref,before:core,after:core,evidence:row};
  const invoke=()=>spawnSync(process.execPath,[url.pathname],{input:JSON.stringify(input),encoding:'utf8',timeout:5000});
  const result=invoke();
  assert.equal(result.status,0,result.stderr);
  assert.equal(JSON.parse(result.stdout).model_observations.signals.target_within_rpo,false);
  input.after={...core,version:2};
  assert.notEqual(invoke().status,0);
});
