import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { createHash } from 'node:crypto';
const hash=x=>createHash('sha256').update(x).digest('hex');
const [profile,run,instance,protocol,phase,receiptFile,nfsFile,smbFile,nfsCode,smbCode]=process.argv.slice(2);
const phases={baseline:[1,true,true],fault:[2,false,false],still_down:[3,true,false],recovered:[3,true,true]};
assert.ok(Object.hasOwn(phases,phase));
assert.ok(['nfs','smb'].includes(protocol));
const [revision, modeled, reachable]=phases[phase];
const receiptBytes=readFileSync(receiptFile);
const r=JSON.parse(receiptBytes);
assert.equal(r.schema,'aiops-lab-storage-observation/v1');
assert.equal(r.classification,'SYNTHETIC_LAB_COLLECTOR_RECEIPT');
assert.equal(r.run_id,run);
assert.equal(r.simulator_instance,instance);
assert.equal(r.target,'lab-nas-share-01');
assert.equal(r.profile,profile);
assert.equal(r.scenario,protocol+'-unavailable');
assert.equal(r.candidate_incident_type,'NAS_PROTOCOL_UNAVAILABLE');
assert.equal(r.revision,revision);
assert.match(r.input_sha256,/^[a-f0-9]{64}$/);
for (const k of ['core_written','evidence_written','action_authorized','physical_io_verified','production_authorized']) assert.equal(r[k],false);
const age=Date.now()-Date.parse(r.observed_at);
assert.ok(age>=0 && age<=75_000,'stale observation');
const expected=readFileSync(new URL('fixture.txt',import.meta.url));
const wire = {};
for (const [p,file,code] of [['nfs',nfsFile,nfsCode],['smb',smbFile,smbCode]]) {
  const available=p===protocol?reachable:true;
  const bytes=readFileSync(file);
  assert.equal(r.signals[p+'_available'],p===protocol?modeled:true,'wrong synthetic signal '+p);
  if(available) {
    assert.equal(code,'0','client failed to read '+p);
    assert.deepEqual(bytes,expected,'unexpected bytes for '+p);
  } else {
    assert.equal(code,'40','not a controlled client read failure');
    assert.equal(bytes.length,0);
  }
  wire[p]={available,file_sha256:available?hash(bytes):null};
}
const verdict=phase==='still_down'?'NOT_RECOVERED':phase==='recovered'?'RECOVERED':'OBSERVED';
console.log(JSON.stringify({schema:'aiops-nas-wire-lab/v1',sim_run_id:run,simulator_instance:instance,profile,
  revision,phase,target:r.target,protocol,verdict,observed_at:r.observed_at,
  simulated_input_sha256:r.input_sha256,simulated_receipt_sha256:hash(receiptBytes),wire,
  core_written:false,evidence_written:false,canonical_verify_written:false,
  vendor_appliance_qualified:false,production_authorized:false}));
