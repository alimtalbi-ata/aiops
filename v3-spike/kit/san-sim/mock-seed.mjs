import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
const dir=process.env.SIM_SECRET_DIRECTORY ?? '/run/secrets';
const key=readFileSync(dir+'/sim_controller','utf8').trim();
const root='http://127.0.0.1:'+(process.env.SIM_PORT??8080)+'/v1/runs/';
async function write(id, path, status, method, body) {
  const r=await fetch(root+'RUN-1A3000000000000'+id+path,
    {method, signal:AbortSignal.timeout(2500), headers:{authorization:'Bearer '+key,'content-type':'application/json'},
      body:JSON.stringify(body)});
  assert.equal(r.status,status);
  return r.json();
}
for (const [i,profile,scenario] of [[1,'powermax','replication-link'],[2,'powerstore','capacity'],
     [3,'flasharray','snapshot-copy-lag'],[4,'ontap','snapshot-failure'],[5,'ontap','replication-lag']]) {
  const initial=await write(i,'',201,'PUT',{profile,scenario});
  const failed=await write(i,'/fault',200,'POST',{revision:initial.revision});
  if (i===1) await write(i,'/restore',200,'POST',{revision:failed.revision});
}
