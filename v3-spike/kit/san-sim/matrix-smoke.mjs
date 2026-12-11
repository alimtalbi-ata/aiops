// Matrix recipe. Use a disposable engine preseeded only by mock-seed.mjs (5 runs).
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const origin='http://127.0.0.1:'+(process.env.SIM_PORT??8080);
const dir=process.env.SIM_SECRET_DIRECTORY??'/run/secrets';
const tokens=Object.fromEntries(['observer','controller'].map(role=>[role,readFileSync(dir+'/sim_'+role,'utf8').trim()]));
async function req(path, status, method='GET', value, role=method==='GET'?'observer':'controller') {
  const headers={authorization:'Bearer '+tokens[role]};
  if(value!==undefined) headers['content-type']='application/json';
  const r=await fetch(origin+path,{method,headers,body:value===undefined?undefined:JSON.stringify(value),
    signal:AbortSignal.timeout(3000)});
  assert.equal(r.status,status,method+' '+path+' returned '+r.status);
  return r.json();
}
const profiles=['powermax','powerstore','flasharray','ontap'];
const scenarios=['capacity','path-loss','replication-link','replication-lag','snapshot-failure','snapshot-copy-lag'];
const catchUp=new Set(['replication-link','replication-lag','snapshot-copy-lag']);
const type={capacity:'SAN_CAPACITY','path-loss':'SAN_MULTIPATH_DEGRADED','replication-link':'SAN_REPLICATION_LAG','replication-lag':'SAN_REPLICATION_LAG'};
const id=(n)=>'/v1/runs/RUN-1A4'+n.toString(16).toUpperCase().padStart(13,'0');
const jobs=profiles.flatMap(profile=>scenarios.map(scenario=>[profile,scenario]));
async function scenarioTest([profile,scenario], i) {
  const run=id(i+1);
  const a=await req(run,201,'PUT',{profile,scenario});
  assert.equal(a.active_paths,2);
  assert.equal(a.scenario_type,profile==='ontap'?(scenario==='snapshot-failure'?'NAS_SNAPSHOT_FAILURE':null):(type[scenario]??null));
  const b=await req(run+'/fault',200,'POST',{revision:1});
  assert.equal(a.simulator_instance,b.simulator_instance);
  assert.equal(b.profile,profile);
  assert.equal(b.phase,'DEGRADED');
  assert.equal(b.revision,2);
  switch(scenario) {
    case 'capacity': assert.ok(b.pool_free_bytes<b.pool_min_free_bytes); break;
    case 'path-loss': assert.equal(b.active_paths,1); break;
    case 'replication-link':
      assert.equal(b.replication_link_up,false);
      assert.equal(b.array.copy.state,'BLOCKED');
      break;
    case 'replication-lag':
      assert.equal(b.replication_link_up,true);
      assert.ok(b.replication_lag_seconds>b.replication_rpo_seconds);
      break;
    case 'snapshot-failure': assert.equal(b.snapshot_ok,false); assert.equal(b.snapshot_copy_ok,true); break;
    case 'snapshot-copy-lag': assert.equal(b.snapshot_ok,true); assert.equal(b.snapshot_copy_ok,false); break;
  }
  await req(run+'/restore',401,'POST',{revision:2},'observer');
  await req(run+'/converge',409,'POST',{revision:2});
  const retained=await req(run,200);
  assert.equal(retained.revision,2);
  assert.deepEqual(retained.array,b.array);
  let current=await req(run+'/restore',200,'POST',{revision:2});
  if(catchUp.has(scenario)) {
    assert.equal(current.phase,'CATCHING_UP');
    assert.equal(current.replication_link_up,true);
    assert.equal(current.target_within_rpo,false);
    assert.equal(current.replication_lag_seconds,b.replication_lag_seconds);
    assert.equal(current.snapshot_copy_lag_seconds,b.snapshot_copy_lag_seconds);
    current=await req(run+'/converge',200,'POST',{revision:3});
    assert.equal(current.target_within_rpo,true);
  }
  assert.equal(current.phase,'RESTORED');
  assert.ok(current.pool_free_bytes>=current.pool_min_free_bytes);
  assert.equal(current.active_paths,2);
  assert.equal(current.snapshot_ok,true);
  const log=(await req(run+'/events',200)).events;
  assert.equal(log.length,catchUp.has(scenario)?4:3);
  assert.ok(log.every(e=>e.run_id===a.run_id && e.simulator_instance===a.simulator_instance));
  assert.deepEqual(log.map(e=>e.revision),Array.from({length:log.length},(_,n)=>n+1));
  assert.equal(log.at(-1).revision,current.revision);
  assert.equal(log.at(-1).physical_io_verified,false);
}
await Promise.all(jobs.map(scenarioTest));
const race=id(25);
await req(race,201,'PUT',{profile:'powermax',scenario:'capacity'});
const outcomes=await Promise.all(Array.from({length:4},()=>fetch(origin+race+'/fault',{
  method:'POST',headers:{authorization:'Bearer '+tokens.controller,'content-type':'application/json'},
  body:JSON.stringify({revision:1}),signal:AbortSignal.timeout(3000)})));
assert.deepEqual(outcomes.map(x=>x.status).sort(),[200,409,409,409]);
await Promise.all(outcomes.map(x=>x.json()));
assert.equal((await req(race+'/events',200)).events.length,2);
await req(id(26),201,'PUT',{profile:'powerstore',scenario:'capacity'});
await req(id(27),201,'PUT',{profile:'powerstore',scenario:'capacity'});
await req(id(28),409,'PUT',{profile:'powerstore',scenario:'capacity'});
assert.equal((await req(id(27),200)).revision,1);
assert.equal((await req(race,200)).revision,2);
console.log(JSON.stringify({result:'STORAGE_TEST_MATRIX_PASS',profiles:4,scenarios:6,cases:jobs.length,
                            denied_mutations_no_effect:true,parallel_duplicate_attempts:4,accepted:1,
                            run_limit:32,run_overflow_rejected:true,physical_io_verified:false}));
