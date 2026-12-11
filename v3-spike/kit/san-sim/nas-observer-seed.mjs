import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
const dir=process.env.SIM_SECRET_DIRECTORY??'/run/secrets';
const key=readFileSync(dir+'/sim_controller','utf8').trim();
const root='http://127.0.0.1:'+(process.env.SIM_PORT??8080)+'/v1/runs/';
async function write(run,tail,method,body,code) {
  const r=await fetch(root+run+tail,{method,signal:AbortSignal.timeout(2500),
   headers:{authorization:'Bearer '+key,'content-type':'application/json'},body:JSON.stringify(body)});
  assert.equal(r.status,code);
  return r.json();
}
const profileCases=[
 ['RUN-1A60000000000001','ontap-nas','snapshot-failure'],
 ['RUN-1A60000000000002','flashblade','replication-link'],
 ['RUN-1A60000000000003','powerscale','quota-exhaustion'],
];
let instance;
for(const [run,profile,scenario] of profileCases) {
  const a=await write(run,'','PUT',{profile,scenario},201);
  instance=a.simulator_instance;
  await write(run,'/fault','POST',{revision:1},200);
  if(scenario==='replication-link') await write(run,'/restore','POST',{revision:2},200);
}
console.log(JSON.stringify({simulator_instance:instance}));
