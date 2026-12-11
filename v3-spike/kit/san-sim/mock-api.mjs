import { createServer } from 'node:http';
import { timingSafeEqual } from 'node:crypto';
import { readFileSync } from 'node:fs';
import { projection, PROFILES, RUN, INSTANCE, supportsResource, supportsVendor } from './mock-projections.mjs';

import { vendorFixture } from './vendor-fixtures.mjs';

const HEX = /^[0-9a-f]{64}$/;
const LIMIT = 65536;
const secretDir = process.env.SIM_SECRET_DIRECTORY ?? '/run/secrets';
const secret = (key) => readFileSync(secretDir + '/' + key, 'utf8').trim();
const readKey = secret('mock_api_reader');
const backendKey = secret('sim_observer');
if (![readKey, backendKey].every(x => HEX.test(x)) || readKey === backendKey) throw Error('distinct read keys required');
const backendOrigin = process.env.MOCK_BACKEND_ORIGIN ?? 'http://san-sim:8080';
if (!/^http:\/\/(?:san-sim:8080|127\.0\.0\.1:[1-9][0-9]{3,4})$/.test(backendOrigin)) throw Error('fixed LAB backend required');
const port = Number(process.env.MOCK_PORT ?? 8081);
if (!Number.isSafeInteger(port) || port < 1024 || port > 65535) throw Error('invalid listener port');
function authorized(req) {
  const a = req.headers.authorization;
  return typeof a === 'string' && /^Bearer [0-9a-f]{64}$/.test(a) &&
    timingSafeEqual(Buffer.from(a.slice(7)), Buffer.from(readKey));
}
async function boundedJSON(r) {
  if (!r.body || Number(r.headers.get('content-length')) > LIMIT) throw Error('size');
  const blocks = [];
  let size = 0;
  for await (const block of r.body) {
    size += block.length;
    if (size > LIMIT) throw Error('size');
    blocks.push(block);
  }
  return JSON.parse(Buffer.concat(blocks).toString('utf8'));
}
const server = createServer(async (req, res) => {
  res.setHeader('Cache-Control', 'no-store');
  res.setHeader('X-Content-Type-Options', 'nosniff');
  function send(code, value) {
    res.writeHead(code, {'Content-Type':'application/json'});
    res.end(JSON.stringify(value) + '\n');
  }
  if (req.method !== 'GET') return send(405, {error:'read_only'});
  if (req.url === '/healthz') return send(200, {status:'ok', simulated:true});
  if (!authorized(req)) return send(401, {error:'unauthorized'});
  const m = /^\/mock\/v1\/([a-z-]+)\/runs\/([^/?]+)\/([a-z]+)(?:\?revision=([1-9][0-9]{0,14})&instance=([0-9a-f-]+))?$/.exec(req.url);
  if (!m || !PROFILES.includes(m[1]) || !RUN.test(m[2])
      || (m[5] && !INSTANCE.test(m[5]))) return send(404, {error:'unknown_resource'});
  const [, profile, runId, resource, revision, instance] = m;
  const isVendor = supportsVendor(profile) &&
    (resource === 'vendorcapacity' || (resource === 'vendorreplication' && profile === 'ontap'));
  if (!isVendor && !supportsResource(profile,resource)) return send(404, {error:'unknown_resource'});
  try {
    const upstream = await fetch(backendOrigin + '/v1/runs/' + runId, {
      method:'GET', redirect:'error', signal:AbortSignal.timeout(2500),
      headers:{authorization:'Bearer '+backendKey, accept:'application/json'},
    });
    if (upstream.status === 404) { await upstream.body?.cancel(); return send(404, {error:'unknown_run'}); }
    if (!upstream.ok || !(upstream.headers.get('content-type') ?? '').startsWith('application/json')) {
      await upstream.body?.cancel();
      return send(502, {error:'invalid_simulator_response'});
    }
    const raw = await boundedJSON(upstream);
    if (raw.run_id === runId && raw.profile !== profile) return send(404, {error:'unknown_run'});
    const snapshot = projection(raw, profile, runId, isVendor ? 'bundle' : resource);
    if (revision && (snapshot.revision !== Number(revision) || snapshot.simulator_instance !== instance)) {
      return send(409, {error:'stale_simulation'});
    }
    return send(200, isVendor ? vendorFixture(snapshot, resource) : snapshot);
  } catch {
    return send(502, {error:'simulator_unavailable_or_invalid'});
  }
});
server.requestTimeout = 5000;
server.headersTimeout = 5000;
server.setTimeout(5000, socket => socket.destroy());
server.listen(port, '0.0.0.0');
process.once('SIGTERM', () => server.close());
