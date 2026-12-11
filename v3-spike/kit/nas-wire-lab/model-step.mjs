import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
const { NAS_LAB_RUN: run, NAS_LAB_STEP: step, NAS_LAB_PROFILE: profile, NAS_LAB_PROTOCOL: protocol } = process.env;
const operations = {
  baseline: ['PUT', '', {profile, scenario: protocol+'-unavailable'}, 201, 1],
  fault: ['POST', '/fault', {revision:1}, 200, 2],
  restore: ['POST', '/restore', {revision:2}, 200, 3],
};
assert.match(run, /^RUN-[A-F0-9]{16}$/);
assert.ok(['ontap-nas','flashblade','powerscale'].includes(profile));
assert.ok(['nfs','smb'].includes(protocol));
assert.ok(Object.hasOwn(operations,step));
const [method, suffix, body, code, revision] = operations[step];
const key=readFileSync('/run/secrets/sim_controller','utf8').trim();
const response=await fetch('http://127.0.0.1:8080/v1/runs/'+run+suffix,{
  method, redirect:'error', signal:AbortSignal.timeout(2500),
  headers:{authorization:'Bearer '+key,'content-type':'application/json'},
  body:JSON.stringify(body),
});
assert.equal(response.status,code);
const data=await response.json();
assert.equal(data.run_id,run);
assert.equal(data.profile,profile);
assert.equal(data.revision,revision);
assert.match(data.simulator_instance,/^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/);
console.log(data.simulator_instance);
