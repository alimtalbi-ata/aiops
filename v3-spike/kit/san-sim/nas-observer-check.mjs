import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { createHash } from 'node:crypto';
const [a,b,c]=process.argv.slice(2).map(p=>JSON.parse(readFileSync(p,'utf8')));
for(const response of [a,b,c]) {
  assert.equal(response.result,'STORAGE_EVIDENCE_DRAFT_ONLY');
  assert.equal(response.physical_io_verified,false);
  assert.equal(response.submitted,false);
  assert.equal(response.evidence_written,false);
  assert.equal(response.core_written,false);
  const x=response.evidence_request;
  const bytes=Buffer.from(x.payload.source_packet_base64,'base64');
  const raw=JSON.parse(bytes.toString('utf8'));
  assert.equal(createHash('sha256').update(bytes).digest('hex'),x.provenance.input_sha256);
  assert.equal(raw.run_id,x.payload.sim_run_id);
  assert.equal(raw.revision,x.payload.revision);
  assert.equal(raw.simulator_instance,x.payload.simulator_instance);
  assert.equal(raw.target,'lab-nas-share-01');
  assert.equal(x.payload.target,'lab-nas-share-01');
  assert.equal(Object.hasOwn(x.provenance,'run_id'),false);
  assert.equal(Object.hasOwn(x.payload.signals,'active_paths'),false);
}
assert.equal(a.evidence_request.payload.candidate_incident_type,'NAS_SNAPSHOT_FAILURE');
assert.equal(a.evidence_request.payload.signals.snapshot_job_state,'FAILED');
assert.equal(b.evidence_request.payload.candidate_incident_type,null);
assert.equal(b.evidence_request.payload.signals.replication_link_up,true);
assert.equal(b.evidence_request.payload.signals.replication_within_rpo,false);
assert.ok(b.evidence_request.payload.signals.replication_lag_seconds>b.evidence_request.payload.signals.replication_rpo_seconds);
assert.equal(c.evidence_request.payload.candidate_incident_type,'NAS_QUOTA_EXHAUSTION');
assert.equal(c.evidence_request.payload.signals.quota_free_bytes,0);
console.log(JSON.stringify({result:'STORAGE_NAS_EVIDENCE_DRAFT_PASS',drafts:3,profiles:3,
  nas_has_no_fc_paths:true,raw_sha256_verified:true,submitted:false,physical_io_verified:false}));
