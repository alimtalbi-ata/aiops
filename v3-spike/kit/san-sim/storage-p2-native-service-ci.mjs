// Disposable CI only: one real Core admission and one Evidence append.
import { randomBytes } from 'node:crypto';
import { fixture } from './storage-p2b-case.mjs';
import { publishStorageEvidence } from './storage-p2-publish.mjs';
import assert from 'node:assert/strict';
assert.equal(process.env.GITHUB_ACTIONS,'true');
assert.equal(process.env.RUNNER_ENVIRONMENT,'github-hosted');
assert.equal(process.env.GITHUB_REPOSITORY,'alimtalbi-ata/aiops');
assert.equal(process.env.GITHUB_REF_NAME,'archive/v3-po-storage-native-core-20261212');
assert.equal(process.env.GITHUB_RUN_ATTEMPT,'1');
const token=process.env.AIOPS_INTERNAL_TOKEN;
assert.match(token,/^[a-f0-9]{64}$/);
async function request(port,path,doc) {
  const response=await fetch('http://127.0.0.1:'+port+path,{
    redirect:'error',signal:AbortSignal.timeout(3000),
    headers:{'content-type':'application/json',...(port===18141?{Authorization:'Bearer '+token}:{})},
    ...(doc?{method:'POST',body:JSON.stringify(doc)}:{})});
  assert.equal(response.status,200);
  const bytes=await response.arrayBuffer();
  assert.ok(bytes.byteLength<=65536);
  return JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(bytes));
}
const {x,core}=fixture('replication-link','restore');
const nonce=randomBytes(16).toString('hex');
const binding=Object.fromEntries(['scenario_id','sim_run_id','simulator_instance','revision','profile','target','input_sha256'].map(k=>[k,core[k]]));
const incident=await request(18141,'/api/incidents',{external_id:'CI-STORAGE-NATIVE-'+nonce,title:'Synthetic Storage native service QA',severity:'P3',source:'aiops-storage-sim-lab/v1',synthetic:true,payload:{...binding,classification:'V3_STORAGE_LAB_CORE_BINDING_V1'}});
const run=await request(18141,'/api/runs',{mode:'DEMO',scenario_id:binding.scenario_id,incident_id:incident.incident_id,idempotency_key:'ci-storage-native:'+nonce});
assert.match(run.run_id,/^RUN-[A-F0-9]{16}$/);
assert.notEqual(run.run_id,binding.sim_run_id);
async function readCoreSelection(rid) {
  assert.equal(rid,run.run_id);
  const result=await request(18141,'/api/noc/runs/'+rid+'/storage-selection');
  assert.equal(result.classification,'V3_NATIVE_STORAGE_CORE_SELECTION_LAB_ONLY');
  assert.equal(result.production_authorized,false);
  assert.equal(result.action_authorized,false);
  assert.deepEqual(result.selection,{...binding,run_id:rid,incident_id:incident.incident_id,version:1,mode:'DEMO',status:'CREATED',synthetic:true});
  return result.selection;
}
const selection=await readCoreSelection(run.run_id);
x.evidence_request.observed_at=new Date().toISOString();
const result=await publishStorageEvidence(x,run.run_id,{readCoreSelection,
  appendEvidence:doc=>request(18142,'/api/evidence',doc),
  readEvidence:id=>request(18142,'/api/evidence/'+id)});
assert.equal(result.deduplicated,false);
assert.equal(result.model_observations.signals.target_within_rpo,false);
assert.equal(result.model_observations.signals.replication_lag_seconds,1800);
process.stdout.write(JSON.stringify({selection,ref:result.evidence_ref})+'\n');
