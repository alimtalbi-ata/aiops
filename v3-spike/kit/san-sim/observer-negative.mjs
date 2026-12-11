// Deliberately bad simulator responses, on a private loopback. No external traffic.
import assert from 'node:assert/strict';
import { once } from 'node:events';
import { createServer } from 'node:http';
import { spawn } from 'node:child_process';
const instance='7d4be444-177b-4ee2-80a6-b83255427dce';
const run='RUN-1A4E000000000001';
let mode='nominal', redirects=0;
const nominal={
  api_version:'aiops-storage-mock/v1', resource:'bundle', profile:'powermax', run_id:run,
  simulator_instance:instance,revision:3,target:'lab-array-01',simulated:true,
  vendor_api_compatible:false,physical_io_verified:false,production_authorized:false,
  scenario:'replication-link',scenario_type:'SAN_REPLICATION_LAG',
  data:{capacity:{usable_bytes:100,used_bytes:80,free_bytes:20,min_free_bytes:15,below_threshold:false},
    paths:{active_paths:2,path_a_available:true,path_b_available:true},
    replication:{volume_link_up:true,volume_state:'CATCHING_UP',volume_lag_seconds:1200,
                 volume_rpo_seconds:300,target_within_rpo:false},
    snapshots:{local_state:'READY',last_success_age_seconds:90},
    copies:{remote_state:'CATCHING_UP',lag_seconds:1800,rpo_seconds:300}},
};
const s=createServer((req,res)=>{
  if(req.url==='/not-followed') { redirects++; return res.end('unexpected'); }
  res.setHeader('content-type','application/json');
  if(mode==='redirect') {res.writeHead(302,{Location:'/not-followed'}); return res.end();}
  if(mode==='unavailable') {res.writeHead(503); return res.end('{}');}
  if(mode==='invalid_json') return res.end('{malformed');
  if(mode==='oversize') {res.write(' '.repeat(40000)); return res.end(' '.repeat(40000));}
  const out=structuredClone(nominal);
  if(mode==='wrong_run') out.run_id='RUN-1A4E000000000002';
  if(mode==='wrong_instance') out.simulator_instance='aa000000-0000-0000-0000-000000000000';
  if(mode==='wrong_revision') out.revision=2;
  if(mode==='wrong_mapping') out.scenario_type='SAN_CAPACITY';
  if(mode==='wrong_mode') out.production_authorized=true;
  if(mode==='bad_rpo') out.data.replication.target_within_rpo=true;
  if(mode==='bad_capacity') out.data.capacity.free_bytes=21;
  if(mode==='bad_paths') out.data.paths.active_paths=1;
  return res.end(JSON.stringify(out));
});
s.listen(0,'127.0.0.1');
await once(s,'listening');
const origin='http://127.0.0.1:'+s.address().port;
function runReader() {
  const env={...process.env,COLLECTOR_API_ORIGIN:origin};
  const child=spawn(process.execPath,['storage-observer.mjs','powermax',run,instance,'3'],{env,stdio:['ignore','pipe','pipe']});
  let stdout='',stderr='';
  child.stdout.on('data',x=>stdout+=x);
  child.stderr.on('data',x=>stderr+=x);
  return new Promise((resolve,reject)=>{
    child.once('error',reject);
    child.once('close',code=>resolve({code,stdout,stderr}));
  });
}
try {
  assert.equal((await runReader()).code,0);
  let refused=0;
  for (const test of ['redirect','unavailable','invalid_json','oversize','wrong_run','wrong_instance','wrong_revision',
                      'wrong_mapping','wrong_mode','bad_rpo','bad_capacity','bad_paths']) {
    mode=test;
    const c=await runReader();
    assert.equal(c.code,1,test);
    assert.equal(c.stdout,'',test);
    assert.match(c.stderr,/^STORAGE_OBSERVATION_REJECTED:/,test);
    refused++;
  }
  assert.equal(redirects,0);
  console.log(JSON.stringify({result:'STORAGE_OBSERVER_NEGATIVE_PASS',refused,redirects_followed:redirects,emitted_receipts:0}));
} finally { await new Promise(resolve=>s.close(resolve)); }
