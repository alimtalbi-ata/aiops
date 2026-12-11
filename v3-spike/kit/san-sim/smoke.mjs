import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const addr = 'http://127.0.0.1:' + (process.env.SIM_PORT ?? '8080');
const secretDir = process.env.SIM_SECRET_DIRECTORY ?? '/run/secrets';
const observer = readFileSync(secretDir + '/sim_observer', 'utf8').trim();
const controller = readFileSync(secretDir + '/sim_controller', 'utf8').trim();
const FC = '/v1/runs/RUN-1A10000000000001';
const ISCSI = '/v1/runs/RUN-1A10000000000002';

async function call(path, status, { role = 'observer', method = 'GET', body } = {}) {
  const headers = {};
  if (role) headers.authorization = 'Bearer ' + (role === 'observer' ? observer : controller);
  if (body !== undefined) headers['content-type'] = 'application/json';
  const r = await fetch(addr + path, { method, headers, body: body === undefined ? undefined : JSON.stringify(body),
                                      signal: AbortSignal.timeout(3000) });
  assert.equal(r.status, status, method + ' ' + path + ' expected ' + status);
  return path === '/metrics' ? r.text() : r.json();
}
const write = (path, status, method, body) => call(path, status, { role: 'controller', method, body });

for (let i = 0; ; ++i) {
  try { await call('/healthz', 200, { role: null }); break; }
  catch (e) { if (i === 30) throw e; await new Promise(r => setTimeout(r, 200)); }
}
await call('/v1/catalog', 401, { role: null });
await call(FC, 404);
await write('/v1/runs/RUN-0000000000000000', 400, 'PUT', { profile: 'powermax' });
await call(FC, 401, { method: 'PUT', body: { profile: 'fc' } });
assert.equal((await write(FC, 201, 'PUT', { profile: 'fc' })).active_paths, 2);
assert.equal((await write(ISCSI, 201, 'PUT', { profile: 'iscsi' })).active_paths, 2);
await write(FC, 409, 'PUT', { profile: 'iscsi' });
await call(FC, 401, { role: 'controller' });
assert.match((await call(FC + '/cli/brocade-a1/ports', 200)).stdout, /^ *0 Online/m);
assert.match((await call(FC + '/cli/cisco-a2/ports', 200)).stdout, /fc1\/1\s+up/);
assert.equal((await write(FC + '/fault', 200, 'POST', { revision: 1 })).active_paths, 1);
assert.equal((await call(ISCSI, 200)).active_paths, 2);
assert.match((await call(FC + '/cli/brocade-a1/ports', 200)).stdout, /^ *0 Disabled/m);
assert.match((await call(FC + '/cli/cisco-a2/ports', 200)).stdout, /fc1\/1\s+down/);
assert.match((await call(FC + '/cli/cisco-a2/logging', 200)).stdout, /PATH_LOST.*paths=1/);
assert.match(await call('/metrics', 200), /aiops_san_sim_active_paths\{run_id="RUN-1A10000000000001",profile="fc"\} 1/);
assert.equal((await write(FC, 200, 'PUT', { profile: 'fc' })).revision, 2);
await call(FC + '/cli/brocade-a1/restore', 404);
await call(FC + '/cli/iscsi-gw1/paths', 404);
await call(FC + '/restore', 401, { method: 'POST', body: { revision: 2 } });
await write(FC + '/restore', 409, 'POST', { revision: 1 });
await write(FC + '/restore', 400, 'POST', { revision: 2, command: 'not accepted' });
assert.equal((await call(FC, 200)).active_paths, 1); // Failed/denied requests cannot imply recovery.
const res = await write(FC + '/restore', 200, 'POST', { revision: 2 });
assert.equal(res.active_paths, 2);
assert.equal(res.physical_io_verified, false);
assert.equal(res.production_authorized, false);
await write(FC + '/restore', 409, 'POST', { revision: 2 });
assert.match((await call(FC + '/cli/brocade-a1/ports', 200)).stdout, /^ *0 Online/m);
const events = (await call(FC + '/events', 200)).events;
assert.deepEqual(events.map(x => [x.code, x.revision, x.active_paths]),
                 [['BASELINE', 1, 2], ['PATH_LOST', 2, 1], ['PATH_RESTORED', 3, 2]]);
assert.equal((await write(ISCSI + '/fault', 200, 'POST', { revision: 1 })).active_paths, 1);
assert.match((await call(ISCSI + '/cli/iscsi-gw1/paths', 200)).stdout, /198\.51\.100\.21:3260 failed/);
assert.equal((await write(ISCSI + '/restore', 200, 'POST', { revision: 2 })).active_paths, 2);
assert.match((await call(ISCSI + '/cli/iscsi-gw1/paths', 200)).stdout, /198\.51\.100\.21:3260 active/);
console.log(JSON.stringify({ result: 'SAN_SIM_HTTP_PASS', profiles: ['brocade-fos-style', 'cisco-mds-style', 'iscsi-model'],
                             fc_paths: [2,1,2], iscsi_paths: [2,1,2], negative_paths: [2,1,1],
                             arbitrary_cli: false, cross_run_mutation: false, production_authorized: false }));
