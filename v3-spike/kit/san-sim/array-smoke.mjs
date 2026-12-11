import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const origin = 'http://127.0.0.1:' + (process.env.SIM_PORT ?? '8080');
const secretDir = process.env.SIM_SECRET_DIRECTORY ?? '/run/secrets';
const tokens = Object.fromEntries(['observer','controller'].map(role =>
  [role, readFileSync(secretDir + '/sim_' + role, 'utf8').trim()]));
async function req(path, status, method='GET', body, role=method==='GET'?'observer':'controller') {
  const headers = {authorization: 'Bearer '+tokens[role]};
  if (body !== undefined) headers['content-type'] = 'application/json';
  const r = await fetch(origin+path, {method, headers, body: body === undefined ? undefined : JSON.stringify(body),
    signal: AbortSignal.timeout(3000)});
  assert.equal(r.status,status,method+' '+path+' returned '+r.status);
  return path==='/metrics' ? r.text() : r.json();
}
const intro = await req('/v1/catalog',200);
assert.deepEqual(intro.arrays.profiles,['powermax','powerstore','flasharray','ontap']);
assert.equal(intro.arrays.scenarios.length,6);
const cases = {
  capacity: ['powerstore', 'SAN_CAPACITY'],
  'path-loss': ['flasharray', 'SAN_MULTIPATH_DEGRADED'],
  'replication-link': ['powermax', 'SAN_REPLICATION_LAG'],
  'replication-lag': ['powermax', 'SAN_REPLICATION_LAG'],
  'snapshot-failure': ['ontap', 'NAS_SNAPSHOT_FAILURE'],
  'snapshot-copy-lag': ['flasharray', null],
};
const paths = {};
for (const [i, [scenario,[profile,type]]] of Object.entries(cases).entries()) {
  const run = '/v1/runs/RUN-1A2000000000000'+(i+1);
  paths[scenario]=run;
  const start = await req(run,201,'PUT',{profile,scenario});
  assert.equal(start.scenario_type,type);
  assert.equal(start.phase,'BASELINE');
  assert.equal(start.target_within_rpo,true);
  assert.equal(start.active_paths,2);
  const degraded = await req(run+'/fault',200,'POST',{revision:start.revision});
  assert.equal(degraded.revision,2);
  assert.equal(degraded.phase,'DEGRADED');
  assert.equal(degraded.physical_io_verified,false);
  assert.equal(degraded.production_authorized,false);
  const log = await req(run+'/events',200);
  assert.equal(log.events.at(-1).revision,degraded.revision);
  assert.match(log.events.at(-1).line,/ARRAY_FAULT/);
  if (scenario==='capacity') {
    assert.ok(degraded.pool_free_bytes<degraded.pool_min_free_bytes);
    const cli=await req(run+'/cli/lab-array-01/capacity',200);
    assert.match(cli.stdout, new RegExp('free_bytes: '+degraded.pool_free_bytes));
    assert.equal(cli.dialect,'simulator-neutral');
  }
  if (scenario==='path-loss') {
    assert.equal(degraded.active_paths,1);
    assert.match((await req(run+'/cli/lab-array-01/paths',200)).stdout,/active_paths: 1/);
  }
  if (scenario==='replication-link') assert.equal(degraded.replication_link_up,false);
  if (scenario==='replication-lag') {
    assert.equal(degraded.replication_link_up,true);
    assert.ok(degraded.replication_lag_seconds>degraded.replication_rpo_seconds);
  }
  if (scenario==='snapshot-failure') {
    assert.equal(degraded.snapshot_ok,false);
    assert.equal(degraded.snapshot_copy_ok,true);
    assert.match((await req(run+'/cli/lab-array-01/snapshots',200)).stdout,/state: FAILED/);
  }
  if (scenario==='snapshot-copy-lag') {
    assert.equal(degraded.snapshot_ok,true);
    assert.equal(degraded.snapshot_copy_ok,false);
    assert.equal(degraded.array.replication.state,'SYNCED');
    assert.match((await req(run+'/cli/lab-array-01/copies',200)).stdout,/state: LAGGING/);
  }
}
await req(paths.capacity,409,'PUT',{profile:'powerstore',scenario:'path-loss'});
await req(paths.capacity+'/restore',401,'POST',{revision:2},'observer');
assert.equal((await req(paths.capacity,200)).revision,2);
let metrics = await req('/metrics',200);
assert.match(metrics,/aiops_san_sim_replication_link_up\{run_id="RUN-1A20000000000003",profile="powermax"\} 0/);
assert.match(metrics,/aiops_san_sim_snapshot_copy_lag_seconds\{run_id="RUN-1A20000000000006",profile="flasharray"\} 1800/);
assert.match(metrics,/aiops_san_sim_snapshot_ok\{run_id="RUN-1A20000000000005",profile="ontap"\} 0/);
for (const scenario of Object.keys(cases)) {
  const run=paths[scenario];
  const before=await req(run,200);
  const repair=await req(run+'/restore',200,'POST',{revision:before.revision});
  if (['replication-link','replication-lag','snapshot-copy-lag'].includes(scenario)) {
    assert.equal(repair.phase,'CATCHING_UP');
    assert.equal(repair.replication_link_up,true);
    assert.equal(repair.target_within_rpo,false);
    assert.equal(repair.replication_lag_seconds,before.replication_lag_seconds);
    assert.equal(repair.snapshot_copy_lag_seconds,before.snapshot_copy_lag_seconds);
    await req(run+'/converge',409,'POST',{revision:2});
    const converged=await req(run+'/converge',200,'POST',{revision:3});
    assert.equal(converged.phase,'RESTORED');
    assert.equal(converged.target_within_rpo,true);
  } else {
    assert.equal(repair.phase,'RESTORED');
    assert.ok(repair.pool_free_bytes>=repair.pool_min_free_bytes);
    assert.equal(repair.active_paths,2);
    assert.equal(repair.snapshot_ok,true);
  }
}
console.log(JSON.stringify({result:'ARRAY_SIM_HTTP_PASS',scenarios:Object.keys(cases),
  link_up_without_rpo:true, local_snapshot_can_succeed_without_remote_copy:true,
  physical_io_verified:false, production_authorized:false}));
