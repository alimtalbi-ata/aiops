import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
const dir=process.env.SIM_SECRET_DIRECTORY ?? '/run/secrets';
const key=readFileSync(dir+'/mock_api_reader','utf8').trim();
const root='http://127.0.0.1:'+(process.env.MOCK_PORT??8081)+'/mock/v1/';
const paths=['powermax','powerstore','flasharray','ontap'].map((profile,i)=>
  profile+'/runs/RUN-1A3000000000000'+(i+1)+'/');
const mirror='ontap/runs/RUN-1A30000000000005/';
async function get(path, status=200, method='GET') {
  const r=await fetch(root+path,{method,signal:AbortSignal.timeout(3000),headers:{authorization:'Bearer '+key}});
  assert.equal(r.status,status,method+' '+path+' returned '+r.status);
  return r.json();
}
const reports=await Promise.all(paths.map(p=>get(p+'vendorcapacity')));
for (const [i,v] of reports.entries()) {
  const n=await get(paths[i]+'bundle');
  assert.equal(v.resource,'vendorcapacity');
  assert.equal(v.fixture,'synthetic-parser-sample/v1');
  assert.equal(v.simulator_instance,n.simulator_instance);
  assert.equal(v.revision,n.revision);
  assert.equal(v.run_id,n.run_id);
  assert.equal(v.simulated,true);
  assert.equal(v.vendor_api_compatible,false);
  assert.equal(v.production_authorized,false);
  const a=v.data, c=n.data.capacity;
  if (v.profile === 'powermax') {
    assert.equal(a.srpId,'SRP_LAB');
    assert.equal(Math.round(a.total_usable_cap_gb * 1e9),c.usable_bytes);
    assert.equal(Math.round(a.total_used_cap_gb * 1e9),c.used_bytes);
  } else if (v.profile === 'powerstore') {
    assert.ok(Array.isArray(a));
    assert.equal(a[0].size,c.usable_bytes);
    assert.equal(Object.hasOwn(a[0],'used'),false);
    assert.equal(c.below_threshold,true);
  } else if (v.profile === 'flasharray') {
    assert.equal(a.total_item_count,1);
    assert.equal(a.items[0].capacity,c.usable_bytes);
    assert.equal(a.items[0].space.total_physical,c.used_bytes);
  } else {
    assert.equal(a.num_records,1);
    assert.equal(a.records[0].space.available,c.free_bytes);
    assert.equal(a.records[0].space.used,c.used_bytes);
  }
  await get(paths[i]+'vendorcapacity?revision='+n.revision+'&instance='+n.simulator_instance);
}
await get(paths[0]+'vendorreplication',404);
await get(paths[0]+'vendorcapacity',405,'POST');
await get(paths[0].replace('powermax','flasharray')+'vendorcapacity',404);
const r=await get(mirror+'vendorreplication');
const n=await get(mirror+'replication');
assert.equal(r.data.records[0].lag_time,'PT1200S');
assert.equal(r.data.records[0].healthy,false);
assert.equal(n.data.volume_link_up,true);
assert.equal(n.data.target_within_rpo,false);
assert.equal(r.revision,n.revision);
const previous=process.env.MOCK_PAST_INSTANCE;
if(previous) {
  assert.notEqual(previous,r.simulator_instance);
  await get(mirror+'vendorreplication?revision='+r.revision+'&instance='+previous,409);
}
console.log(JSON.stringify({result:previous?'STORAGE_VENDOR_RESTART_PASS':'STORAGE_VENDOR_CONTRACT_PASS',
  profiles:4, samples:5, simulator_instance:r.simulator_instance, vendor_api_compatible:false,
  production_authorized:false}));
