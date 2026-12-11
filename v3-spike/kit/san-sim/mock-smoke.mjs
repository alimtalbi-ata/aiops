import assert from 'node:assert/strict';
import { readFileSync, existsSync } from 'node:fs';
const dir=process.env.SIM_SECRET_DIRECTORY ?? '/run/secrets';
const key=readFileSync(dir+'/mock_api_reader','utf8').trim();
const base='http://127.0.0.1:'+(process.env.MOCK_PORT??8081);
if (process.env.MOCK_ISOLATION_IN_CONTAINER==='1') assert.equal(existsSync(dir+'/sim_controller'),false);
const routes=['powermax','powerstore','flasharray','ontap'].map((profile,i)=>
  '/mock/v1/'+profile+'/runs/RUN-1A3000000000000'+(i+1)+'/');
async function req(path, status, {auth=key,method='GET'}={}) {
  const r=await fetch(base+path,{method,signal:AbortSignal.timeout(3000),
    headers:auth?{authorization:'Bearer '+auth}:{}});
  assert.equal(r.status,status,method+' '+path+' returned '+r.status);
  return r.json();
}
await req('/healthz',200,{auth:''});
await req(routes[0]+'bundle',401,{auth:''});
await req(routes[0]+'bundle',401,{auth:readFileSync(dir+'/sim_observer','utf8').trim()});
await req(routes[0]+'bundle',405,{method:'POST'});
await req(routes[0]+'replication',405,{method:'PUT'});
await req(routes[0]+'restore',404);
await req(routes[0].replace('powermax','flasharray')+'bundle',404);
await req(routes[0].replace('0001/','0009/')+'bundle',404);
const [a,b,c,d]=await Promise.all(routes.map(x=>req(x+'bundle',200)));
for(const x of [a,b,c,d]) {
  assert.equal(x.api_version,'aiops-storage-mock/v1');
  assert.match(x.simulator_instance,/^[0-9a-f-]{36}$/);
  assert.equal(x.vendor_api_compatible,false);
  assert.equal(x.physical_io_verified,false);
  assert.equal(x.production_authorized,false);
}
assert.equal(a.data.replication.volume_link_up,true);
assert.equal(a.data.replication.target_within_rpo,false);
assert.ok(a.data.replication.volume_lag_seconds>a.data.replication.volume_rpo_seconds);
assert.equal(b.data.capacity.below_threshold,true);
assert.equal(c.data.snapshots.local_state,'READY');
assert.equal(c.data.copies.remote_state,'LAGGING');
assert.equal(d.data.snapshots.local_state,'FAILED');
const bound='?revision='+a.revision+'&instance='+a.simulator_instance;
const view=await req(routes[0]+'replication'+bound,200);
assert.deepEqual(view.data,a.data.replication);
await req(routes[0]+'replication?revision=1&instance='+a.simulator_instance,409);
await req(routes[0]+'replication?revision='+a.revision+'&instance=aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa',409);
await req(routes[0]+'replication?revision='+a.revision,404);
assert.equal((await req(routes[0]+'bundle',200)).revision,a.revision);
console.log(JSON.stringify({result:'STORAGE_MOCK_HTTP_PASS',profiles:4,read_only:true,
  stale_revision_rejected:true, foreign_instance_rejected:true, vendor_api_compatible:false,
  production_authorized:false}));
