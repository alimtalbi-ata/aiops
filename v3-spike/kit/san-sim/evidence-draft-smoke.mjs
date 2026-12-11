import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { createHash } from 'node:crypto';

const [q,s,repeat]=process.argv.slice(2).map(p=>JSON.parse(readFileSync(p,'utf8')));
for(const draft of [q,s,repeat]) {
  assert.equal(draft.result,'STORAGE_EVIDENCE_DRAFT_ONLY');
  for(const k of ['submitted','core_written','evidence_written','action_authorized','physical_io_verified','production_authorized']) {
    assert.equal(draft[k],false);
  }
  const x=draft.evidence_request;
  assert.deepEqual(Object.keys(x).sort(),['claim','confidence','external_id','observed_at','payload','provenance','source']);
  assert.equal(x.provenance.synthetic,true);
  assert.equal(x.provenance.scope,'LAB');
  assert.equal(Object.hasOwn(x.provenance,'run_id'),false);
  const bytes=Buffer.from(x.payload.source_packet_base64,'base64');
  const hash=createHash('sha256').update(bytes).digest('hex');
  assert.equal(hash,x.provenance.input_sha256);
  assert.equal(hash,x.payload.input_sha256);
  const source=JSON.parse(bytes.toString('utf8'));
  for(const k of ['simulator_instance','revision','target','profile']) assert.equal(source[k],x.payload[k]);
  assert.equal(source.run_id,x.payload.sim_run_id);
  assert.equal(source.scenario_type,x.payload.candidate_incident_type);
}
assert.equal(q.evidence_request.payload.candidate_incident_type,'SAN_REPLICATION_LAG');
assert.equal(q.evidence_request.payload.signals.target_within_rpo,false);
assert.equal(s.evidence_request.payload.candidate_incident_type,null);
assert.equal(s.evidence_request.payload.signals.snapshot_job_state,'READY');
assert.equal(s.evidence_request.payload.signals.snapshot_copy_state,'LAGGING');
assert.equal(q.evidence_request.external_id,repeat.evidence_request.external_id);
assert.deepEqual(q.evidence_request.payload,repeat.evidence_request.payload);
console.log(JSON.stringify({result:'STORAGE_EVIDENCE_DRAFT_PASS',drafts:2,repeat_payload_stable:true,
  raw_sha256_verified:true,submitted:false,core_run_linked:false}));
