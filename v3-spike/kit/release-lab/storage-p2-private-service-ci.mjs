// Disposable CI only: one fresh Core Run and two identical Evidence submissions.
import { randomBytes } from 'node:crypto';
import { readFileSync } from 'node:fs';
import { spawnSync } from 'node:child_process';
import { fixture } from './storage-p2b-case.mjs';
import { publishStorageEvidence } from './storage-p2-publish.mjs';
import assert from 'node:assert/strict';
assert.equal(process.env.GITHUB_ACTIONS,'true');
assert.equal(process.env.RUNNER_ENVIRONMENT,'github-hosted');
assert.equal(process.env.GITHUB_REPOSITORY,'alimtalbi-ata/aiops');
assert.equal(process.env.GITHUB_REF_NAME,'archive/v3-oci-common-storage-dedup-20261212');
assert.equal(process.env.GITHUB_RUN_ATTEMPT,'1');
const token=readFileSync(0,'utf8');
const [image,net,clientPath]=process.argv.slice(2);
assert.match(image,/^127\.0\.0\.1:15080\/aiops-v3\/enterprise-owner@sha256:[a-f0-9]{64}$/);
assert.equal(net,'v3-lab-storage-internal_backend');
const client=readFileSync(clientPath,'utf8');
assert.ok(Buffer.byteLength(client)<65536);
assert.match(token,/^[a-f0-9]{64}$/);
async function request(port,path,doc) {
  const result=spawnSync('docker',['run','--rm','-i','--name','v3-lab-storage-internal-publish',
    '--network',net,'--pull','never','--user','1000:1000','--read-only','--cap-drop','ALL',
    '--security-opt','no-new-privileges','--entrypoint','python',image,'-I','-B','-c',client],
    {input:JSON.stringify({port,path,doc:doc??null,token}),encoding:'utf8',timeout:12000,maxBuffer:131072});
  if(result.status!==0 || result.error || !result.stdout || Buffer.byteLength(result.stdout)>65536)
    throw Error('private_storage_publication_unverified');
  return JSON.parse(result.stdout);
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
const documents=[];
const ports={readCoreSelection,
  appendEvidence:doc=>{
    assert.ok(documents.length<2);
    const raw=JSON.stringify(doc);
    if(documents.length) assert.ok(raw===documents[0],"second Evidence request differs");
    documents.push(raw);
    return request(18142,'/api/evidence',doc);
  },
  readEvidence:id=>request(18142,'/api/evidence/'+id)};
const first=await publishStorageEvidence(x,run.run_id,ports);
assert.equal(first.submitted,true);
assert.equal(first.deduplicated,false);
assert.equal(first.model_observations.signals.target_within_rpo,false);
assert.equal(first.model_observations.signals.replication_lag_seconds,1800);
const second=await publishStorageEvidence(x,run.run_id,ports);
assert.equal(second.submitted,true);
assert.equal(second.deduplicated,true);
assert.deepEqual(second.evidence_ref,first.evidence_ref);
assert.equal(first.evidence_ref.run_id,run.run_id);
assert.equal(documents.length,2);
process.stdout.write(JSON.stringify({selection,ref:first.evidence_ref,
  deduplication:{append_requests:documents.length,first_deduplicated:first.deduplicated,
    second_deduplicated:second.deduplicated,identical_request:documents[0]===documents[1]}})+'\n');
