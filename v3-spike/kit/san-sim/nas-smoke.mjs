import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
const frontend=process.env.NAS_TEST_FRONTEND==='1';
const dir=process.env.SIM_SECRET_DIRECTORY??'/run/secrets';
const origin='http://127.0.0.1:'+(frontend ? (process.env.MOCK_PORT??8081) : (process.env.SIM_PORT??8080));
const secret=(name)=>readFileSync(dir+'/'+name,'utf8').trim();
const read=secret(frontend?'mock_api_reader':'sim_observer');
const control=frontend?null:secret('sim_controller');
const profiles=['ontap-nas','flashblade','powerscale'];
const cases=['nfs-unavailable','smb-unavailable','quota-exhaustion','snapshot-failure','replication-link','replication-lag'];
const id=(n)=>'RUN-1A5'+n.toString(16).toUpperCase().padStart(13,'0');
async function req(path,status,method='GET',body) {
  const headers={authorization:'Bearer '+(method==='GET'?read:control)};
  if(body!==undefined)headers['content-type']='application/json';
  const r=await fetch(origin+path,{method,headers,body:body===undefined?undefined:JSON.stringify(body),
    signal:AbortSignal.timeout(3000)});
  assert.equal(r.status,status,method+' '+path+' returned '+r.status);
  return path==='/metrics'?r.text():r.json();
}
const expected={'nfs-unavailable':'NAS_PROTOCOL_UNAVAILABLE','smb-unavailable':'NAS_PROTOCOL_UNAVAILABLE',
  'quota-exhaustion':'NAS_QUOTA_EXHAUSTION','snapshot-failure':'NAS_SNAPSHOT_FAILURE'};
if(frontend) {
  for(const [i,p] of profiles.entries()) {
    const route='/mock/v1/'+p+'/runs/'+id(20+i)+'/';
    const b=await req(route+'bundle',200);
    assert.equal(b.profile,p);
    assert.equal(b.physical_io_verified,false);
    assert.equal(b.production_authorized,false);
    assert.equal(b.vendor_api_compatible,false);
    assert.equal(b.target,'lab-nas-share-01');
    assert.equal(b.scenario_type,'NAS_PROTOCOL_UNAVAILABLE');
    const t=await req(route+'protocols?revision='+b.revision+'&instance='+b.simulator_instance,200);
    assert.deepEqual(t.data,{nfs_available:false,smb_available:true});
    await req(route+'protocols?revision=1&instance='+b.simulator_instance,409);
    await req(route+'paths',404);
    await req(route+'vendorcapacity',404);
  }
  console.log(JSON.stringify({result:'STORAGE_NAS_MOCK_PASS',profiles:3,stale_rejected:true,vendor_api_compatible:false}));
} else {
  const pairs=profiles.flatMap(p=>cases.map(c=>[p,c]));
  for(const [i,[p,c]] of pairs.entries()) {
    const route='/v1/runs/'+id(i+1);
    const start=await req(route,201,'PUT',{profile:p,scenario:c});
    assert.equal(start.scenario_type,expected[c]??null);
    assert.equal(start.nas.nfs_available,true);
    assert.equal(start.nas.smb_available,true);
    assert.equal(start.nas.replication_within_rpo,true);
    assert.equal(Object.hasOwn(start,'active_paths'),false);
    const bad=await req(route+'/fault',200,'POST',{revision:1});
    switch(c) {
      case 'nfs-unavailable':
        assert.equal(bad.nas.nfs_available,false);
        assert.equal(bad.nas.smb_available,true);
        assert.match((await req(route+'/cli/lab-nas-share-01/protocols',200)).stdout,/nfs_available: false/);
        break;
      case 'smb-unavailable': assert.equal(bad.nas.nfs_available,true); assert.equal(bad.nas.smb_available,false); break;
      case 'quota-exhaustion': assert.equal(bad.nas.quota_free_bytes,0); break;
      case 'snapshot-failure': assert.equal(bad.nas.snapshot_status,'FAILED'); break;
      case 'replication-link': assert.equal(bad.nas.replication_link_up,false); break;
      case 'replication-lag':
        assert.equal(bad.nas.replication_link_up,true);
        assert.ok(bad.nas.replication_lag_seconds>bad.nas.replication_rpo_seconds);
        break;
    }
    const restored=await req(route+'/restore',200,'POST',{revision:2});
    if(c.startsWith('replication')) {
      assert.equal(restored.nas.replication_link_up,true);
      assert.equal(restored.phase,'CATCHING_UP');
      assert.equal(restored.nas.replication_within_rpo,false);
      assert.equal(restored.nas.replication_lag_seconds,bad.nas.replication_lag_seconds);
      await req(route+'/converge',409,'POST',{revision:2});
      const final=await req(route+'/converge',200,'POST',{revision:3});
      assert.equal(final.nas.replication_within_rpo,true);
      assert.equal(final.phase,'RESTORED');
    } else {
      assert.equal(restored.nas.nfs_available,true); assert.equal(restored.nas.smb_available,true);
      assert.ok(restored.nas.quota_free_bytes>0); assert.equal(restored.nas.snapshot_status,'READY');
    }
    assert.equal((await req(route+'/events',200)).events.at(-1).run_id,start.run_id);
  }
  for(const [i,p] of profiles.entries()) {
    const route='/v1/runs/'+id(20+i);
    await req(route,201,'PUT',{profile:p,scenario:'nfs-unavailable'});
    await req(route+'/fault',200,'POST',{revision:1});
  }
  const metrics=await req('/metrics',200);
  assert.match(metrics,/aiops_nas_sim_nfs_available\{run_id="RUN-1A5[0-9A-F]+",profile="ontap-nas"\} 0/);
  assert.doesNotMatch(metrics,/aiops_san_sim_active_paths\{.*profile="ontap-nas"/);
  console.log(JSON.stringify({result:'STORAGE_NAS_MODEL_PASS',profiles:3,scenarios:6,cases:18,
    file_protocol_behavior:'MODEL_ONLY',production_authorized:false}));
}
