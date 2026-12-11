import { createServer } from 'node:http';
import { randomUUID, timingSafeEqual } from 'node:crypto';
import { readFileSync } from 'node:fs';
import { createOperationsWorkspace, ACADEMY_DEVICES } from './vendor/storagecraft/academy-operations.js';
import { executeAcademyCommand, loadAcademyScenario } from './vendor/storagecraft/network-academy-engine.js';
import { setFabricState, topologyHealth } from './vendor/storagecraft/academy-topology.js';

import { ARRAY_PROFILES, ARRAY_CASES, ARRAY_CLI, arrayCase, arrayBaseline,
         arraySignals, arrayTransition, arrayCli } from './array-model.mjs';

import { NAS_PROFILES, NAS_CASES, NAS_CLI, NAS_CANONICAL,
         nasBaseline, nasView, nasTransition, nasCli } from './nas-model.mjs';

const SIMULATOR_INSTANCE = randomUUID();
const RUN = /^RUN-[A-F0-9]{16}$/;
const HEX = /^[0-9a-f]{64}$/;
const MAX_RUNS = 32;
const MAX_BODY = 1024;
const PORTAL = '198.51.100.21:3260'; // RFC 5737; a value in the model, never a socket.
const CLI = Object.freeze({
  brocade: Object.freeze({ ports: 'switchshow', errors: 'porterrshow', port: 'portshow 0' }),
  cisco: Object.freeze({ ports: 'show interface brief', errors: 'show interface counters errors',
                         logins: 'show flogi database', logging: 'show logging last 20' }),
  iscsi: Object.freeze({ paths: 'multipath show', sessions: 'sessions', targets: 'show targets' }),
});

class Rejected extends Error {
  constructor(status, code) { super(code); this.status = status; }
}
const deny = (status, code) => { throw new Rejected(status, code); };
function exactly(body, key) {
  if (!body || Object.getPrototypeOf(body) !== Object.prototype ||
      Object.keys(body).length !== 1 || !Object.hasOwn(body, key)) deny(400, 'invalid_body');
  return body[key];
}
async function jsonBody(req) {
  if (req.headers['content-type'] !== 'application/json') deny(415, 'json_required');
  if (Number(req.headers['content-length']) > MAX_BODY) deny(413, 'body_too_large');
  let size = 0;
  let body = '';
  req.setEncoding('utf8');
  for await (const chunk of req) {
    size += Buffer.byteLength(chunk);
    if (size > MAX_BODY) deny(413, 'body_too_large');
    body += chunk;
  }
  try { return JSON.parse(body); } catch { deny(400, 'invalid_json'); }
}
function tokenMatches(req, token) {
  const x = req.headers.authorization;
  if (typeof x !== 'string' || !/^Bearer [0-9a-f]{64}$/.test(x)) return false;
  return timingSafeEqual(Buffer.from(x.slice(7)), Buffer.from(token));
}

function measure(run) {
  if (run.array) return { ...run.array.paths, active_paths: arraySignals(run.array).active_paths };
  if (run.profile === 'fc') {
    const { A, B } = topologyHealth(run.workspace.topology).paths;
    return { A, B, active_paths: Number(A) + Number(B) };
  }
  const state = run.workspace.sessions['iscsi-gw1'].state;
  const portals = state.initiators.host1.sessions[0].portals;
  const [A, B] = portals.map(portal => !state.failedPaths.includes(portal));
  return { A, B, active_paths: Number(A) + Number(B) };
}
function view(run) {
  if (run.nas) {
    return { source:'SAN_SIMULATOR_LAB', simulated:true, physical_io_verified:false,
             production_authorized:false, run_id:run.id, profile:run.profile,
             simulator_instance:SIMULATOR_INSTANCE, revision:run.revision, phase:run.phase,
             target:run.nas.share, scenario:run.scenario,
             scenario_type:NAS_CANONICAL[run.scenario], nas:nasView(run.nas) };
  }
  const paths = measure(run);
  return { source: 'SAN_SIMULATOR_LAB', simulated: true, physical_io_verified: false,
           production_authorized: false,
           scenario_type: run.array ? arrayCase(run.profile, run.scenario) : 'SAN_MULTIPATH_DEGRADED',
           ...(run.array ? { scenario: run.scenario, array: run.array, ...arraySignals(run.array) } : {}),
           run_id: run.id, simulator_instance: SIMULATOR_INSTANCE, profile: run.profile, revision: run.revision, phase: run.phase,
           target: run.array ? 'lab-array-01' : run.profile === 'fc' ? 'array-01' : 'iscsi-gw1', ...paths,
           redundant: paths.active_paths === 2 };
}
function record(run, event) {
  const snapshot = view(run);
  const severity = ['DEGRADED', 'CATCHING_UP'].includes(run.phase) ? 'warning' : 'info';
  const actor = run.nas ? 'lab-nas-share-01' : run.array ? 'lab-array-01' : run.profile === 'fc' ? 'fabric-a' : 'iscsi-gw1';
  const time = new Date().toISOString();
  const msg = time + ' SAN_SIM severity=' + severity + ' event=' + event +
      ' run=' + run.id + ' target=' + snapshot.target + ' source=' + actor +
      ' revision=' + snapshot.revision +
      (run.nas ? ' scenario=' + run.scenario + ' nfs=' + snapshot.nas.nfs_available +
       ' smb=' + snapshot.nas.smb_available + ' quota_free=' + snapshot.nas.quota_free_bytes +
       ' snapshot=' + snapshot.nas.snapshot_status + ' replication_lag_s=' +
       snapshot.nas.replication_lag_seconds : ' paths=' + snapshot.active_paths) +
      (run.array ? ' scenario=' + run.scenario + ' free_bytes=' + snapshot.pool_free_bytes +
       ' replication_link_up=' + snapshot.replication_link_up +
       ' replication_lag_s=' + snapshot.replication_lag_seconds +
       ' snapshot_ok=' + snapshot.snapshot_ok + ' snapshot_copy_lag_s=' + snapshot.snapshot_copy_lag_seconds : '');
  run.events.push({ observed_at: time, severity, code: event, line: msg, ...snapshot });
  if (run.profile === 'fc') run.workspace.sessions['cisco-a2'].state.logs.push(msg);
}
function initialRun(id, profile) {
  if (!['fc', 'iscsi'].includes(profile)) deny(400, 'unknown_profile');
  const workspace = createOperationsWorkspace();
  if (profile === 'iscsi') {
    const session = workspace.sessions['iscsi-gw1'];
    loadAcademyScenario(session, 'path-loss');
    const result = executeAcademyCommand(session, 'path restore ' + PORTAL);
    if (!result.ok || !result.changed) throw Error('iSCSI baseline failed');
  }
  const run = { id, profile, workspace, phase: 'BASELINE', revision: 1, events: [] };
  if (measure(run).active_paths !== 2) throw Error('baseline is not redundant');
  record(run, 'BASELINE');
  return run;
}
function newRun(id, body) {
  if (body && Object.hasOwn(body,'profile') && NAS_PROFILES.includes(body.profile)) {
    if (Object.getPrototypeOf(body)!==Object.prototype || Object.keys(body).length!==2 ||
        !Object.hasOwn(body,'scenario') || !NAS_CASES.includes(body.scenario)) deny(400,'invalid_nas_scenario');
    const run={id,profile:body.profile,scenario:body.scenario,nas:nasBaseline(),phase:'BASELINE',revision:1,events:[]};
    record(run,'BASELINE');
    return run;
  }
  if (body && Object.hasOwn(body, 'profile') && ARRAY_PROFILES.includes(body.profile)) {
    if (Object.getPrototypeOf(body) !== Object.prototype || Object.keys(body).length !== 2 ||
        !Object.hasOwn(body, 'scenario') || !ARRAY_CASES.includes(body.scenario)) deny(400, 'invalid_array_scenario');
    const run = { id, profile: body.profile, scenario: body.scenario,
                  array: arrayBaseline(), phase: 'BASELINE', revision: 1, events: [] };
    record(run, 'BASELINE');
    return run;
  }
  return initialRun(id, exactly(body, 'profile'));
}
function transition(run, operation, revision) {
  if (!Number.isSafeInteger(revision) || revision !== run.revision) deny(409, 'stale_revision');
  if (run.array || run.nas) {
    const allowed = { fault: 'BASELINE', restore: 'DEGRADED', converge: 'CATCHING_UP' };
    if (run.phase !== allowed[operation]) deny(409, 'invalid_transition');
    const next = structuredClone(run);
    const outcome = run.nas
      ? nasTransition(next.nas,next.scenario,operation)
      : arrayTransition(next.array,next.scenario,operation);
    if(run.nas) next.nas=outcome.data; else next.array=outcome.data;
    next.phase = outcome.phase;
    next.revision++;
    record(next, outcome.event);
    return next;
  }
  if (operation === 'converge') deny(409, 'invalid_transition');
  const fault = operation === 'fault';
  if (run.phase !== (fault ? 'BASELINE' : 'DEGRADED')) deny(409, 'invalid_transition');
  const next = structuredClone(run);
  if (next.profile === 'fc') {
    next.workspace.topology = setFabricState(next.workspace.topology, 'A', fault ? 'down' : 'up');
    const brocade = next.workspace.sessions['brocade-a1'];
    const mds = next.workspace.sessions['cisco-a2'];
    Object.assign(brocade.state.ports[0], { enabled: !fault, state: fault ? 'Disabled' : 'Online' });
    Object.assign(mds.state.interfaces['fc1/1'], { enabled: !fault, state: fault ? 'down' : 'up' });
  } else {
    const session = next.workspace.sessions['iscsi-gw1'];
    const result = executeAcademyCommand(session, 'path ' + (fault ? 'fail ' : 'restore ') + PORTAL);
    if (!result.ok || !result.changed) throw Error('iSCSI transition failed');
  }
  if (measure(next).active_paths !== (fault ? 1 : 2)) throw Error('inconsistent fixture');
  next.revision++;
  next.phase = fault ? 'DEGRADED' : 'RESTORED';
  record(next, fault ? 'PATH_LOST' : 'PATH_RESTORED');
  return next;
}
function cli(run, target, probe) {
  if (run.nas) {
    if(target!==run.nas.share) deny(404,'unknown_device');
    if(!Object.hasOwn(NAS_CLI,probe)) deny(404,'unknown_read_probe');
    return {...view(run),device:target,dialect:'simulator-neutral',
            command:NAS_CLI[probe],stdout:nasCli(run.nas,probe),stderr:'',exit_code:0};
  }
  if (run.array) {
    if (target !== 'lab-array-01') deny(404, 'unknown_device');
    if (!Object.hasOwn(ARRAY_CLI, probe)) deny(404, 'unknown_read_probe');
    return { ...view(run), device: target, dialect: 'simulator-neutral',
             command: ARRAY_CLI[probe], stdout: arrayCli(run.array, probe), stderr: '', exit_code: 0 };
  }
  if (!Object.hasOwn(ACADEMY_DEVICES, target)) deny(404, 'unknown_device');
  const { profile } = ACADEMY_DEVICES[target];
  if ((run.profile === 'iscsi') !== (profile === 'iscsi')) deny(404, 'unknown_device');
  if (!Object.hasOwn(CLI[profile], probe)) deny(404, 'unknown_read_probe');
  const command = CLI[profile][probe];
  const result = executeAcademyCommand(structuredClone(run.workspace.sessions[target]), command);
  if (!result.ok || result.changed || typeof result.output !== 'string') throw Error('invalid read probe');
  return { ...view(run), device: target, command, stdout: result.output, stderr: '', exit_code: 0 };
}
function prometheus(runs) {
  const lines = [
    '# HELP aiops_san_sim_active_paths Modelled active paths in the disposable LAB.',
    '# TYPE aiops_san_sim_active_paths gauge',
    '# HELP aiops_san_sim_revision Model revision for the same run.',
    '# TYPE aiops_san_sim_revision gauge',
  ];
  const gauges = {
    pool_free_bytes: 'Usable bytes free in the modelled pool.',
    pool_min_free_bytes: 'Minimum healthy free bytes for this fixture.',
    replication_link_up: 'Modelled replication link availability (1 or 0).',
    replication_lag_seconds: 'Modelled replication lag in seconds.',
    replication_rpo_seconds: 'Objective for maximum modelled lag in seconds.',
    snapshot_ok: 'Modelled local snapshot job state (1 or 0).',
    snapshot_age_seconds: 'Age of most recent successful modelled snapshot.',
    snapshot_copy_ok: 'Modelled remote snapshot copy synced (1 or 0).',
    snapshot_copy_lag_seconds: 'Modelled remote snapshot copy lag in seconds.',
    target_within_rpo: 'Target has caught up for volume and snapshot copy (1 or 0).',
  };
  if ([...runs.values()].some(run => run.array)) {
    for (const [k, help] of Object.entries(gauges)) {
      lines.push('# HELP aiops_san_sim_' + k + ' ' + help, '# TYPE aiops_san_sim_' + k + ' gauge');
    }
  }
  const nasGauges = {
    nfs_available:'Modelled NFS availability, not protocol I/O (1 or 0).',
    smb_available:'Modelled SMB availability, not protocol I/O (1 or 0).',
    quota_free_bytes:'Free bytes in the modelled share quota.',
    replication_lag_seconds:'Modelled retention lag in seconds.',
    replication_link_up:'Modelled replication link status (1 or 0).',
    replication_within_rpo:'Modelled replication state within the target objective (1 or 0).',
    snapshot_last_success_age_seconds:'Age of the last successful modelled snapshot.',
    snapshot_ok:'Modelled local NAS snapshot state (1 or 0).',
  };
  if([...runs.values()].some(run=>run.nas)) {
    for(const [k,help] of Object.entries(nasGauges)) {
      lines.push('# HELP aiops_nas_sim_'+k+' '+help,'# TYPE aiops_nas_sim_'+k+' gauge');
    }
  }
  for (const run of runs.values()) {
    const labels = '{run_id="' + run.id + '",profile="' + run.profile + '"}';
    if(run.nas) {
      const n=nasView(run.nas);
      for(const k of Object.keys(nasGauges)) {
        lines.push('aiops_nas_sim_'+k+labels+' '+Number(k==='snapshot_ok'?n.snapshot_status==='READY':n[k]));
      }
      continue;
    }
    lines.push('aiops_san_sim_active_paths' + labels + ' ' + measure(run).active_paths,
               'aiops_san_sim_revision' + labels + ' ' + run.revision);
    if (run.array) {
      const signals = arraySignals(run.array);
      for (const k of Object.keys(gauges)) lines.push('aiops_san_sim_' + k + labels + ' ' + Number(signals[k]));
    }
  }
  return lines.join('\n') + '\n';
}

function serve({ observer, controller }) {
  if (!HEX.test(observer) || !HEX.test(controller) || observer === controller) throw Error('two distinct tokens required');
  const runs = new Map();
  return createServer(async (req, res) => {
    res.setHeader('Cache-Control', 'no-store');
    res.setHeader('X-Content-Type-Options', 'nosniff');
    function send(status, value, type = 'application/json') {
      res.writeHead(status, { 'Content-Type': type });
      res.end(type === 'application/json' ? JSON.stringify(value) + '\n' : value);
    }
    try {
      const path = req.url;
      const read = req.method === 'GET';
      if (read && path === '/healthz') return send(200, { status: 'ok', simulated: true });
      if (!tokenMatches(req, read ? observer : controller)) deny(401, 'unauthorized');
      if (read && path === '/metrics') return send(200, prometheus(runs), 'text/plain; version=0.0.4');
      if (read && path === '/v1/catalog') {
        return send(200, { simulated: true, physical_io_verified: false,
                           profiles: { fc: ['brocade-fos-style', 'cisco-mds-style'], iscsi: ['iscsi-model'] },
                           devices: ACADEMY_DEVICES, read_probes: CLI,
                           arrays: { profiles: ARRAY_PROFILES, scenarios: ARRAY_CASES,
                                     device: 'lab-array-01', read_probes: ARRAY_CLI },
                           nas: { profiles:NAS_PROFILES, scenarios:NAS_CASES,
                                  device:'lab-nas-share-01', read_probes:NAS_CLI } });
      }
      const m = /^\/v1\/runs\/([^/]+)(?:\/(events|fault|restore|converge|cli\/([a-z0-9-]+)\/([a-z]+)))?$/.exec(path);
      if (!m || !RUN.test(m[1])) deny(404, 'unknown_resource');
      const [, id, tail, target, probe] = m;
      if (req.method === 'PUT' && !tail) {
        const requested = newRun(id, await jsonBody(req));
        const prior = runs.get(id);
        if (prior) {
          if (prior.profile !== requested.profile || prior.scenario !== requested.scenario) deny(409, 'profile_conflict');
          return send(200, view(prior)); // idempotent and never resets an existing run
        }
        if (runs.size >= MAX_RUNS) deny(409, 'run_limit');
        runs.set(id, requested);
        return send(201, view(requested));
      }
      if (!runs.has(id)) deny(404, 'unknown_run');
      if (req.method === 'POST' && ['fault', 'restore', 'converge'].includes(tail)) {
        const revision = exactly(await jsonBody(req), 'revision');
        const next = transition(runs.get(id), tail, revision);
        runs.set(id, next);
        return send(200, view(next));
      }
      const run = runs.get(id);
      if (read && !tail) return send(200, view(run));
      if (read && tail === 'events') return send(200, { ...view(run), events: run.events });
      if (read && target) return send(200, cli(run, target, probe));
      deny(405, 'method_not_allowed');
    } catch (error) {
      if (!res.destroyed) send(error instanceof Rejected ? error.status : 500,
                              { error: error instanceof Rejected ? error.message : 'simulator_error' });
    }
  }).setTimeout(5000, socket => socket.destroy());
}
const port = Number(process.env.SIM_PORT ?? 8080);
if (!Number.isSafeInteger(port) || port < 1024 || port > 65535) throw Error('invalid SIM_PORT');
const secret = (name) => readFileSync((process.env.SIM_SECRET_DIRECTORY ?? '/run/secrets') + '/' + name, 'utf8').trim();
const server = serve({
  observer: secret('sim_observer'),
  controller: secret('sim_controller'),
});
server.requestTimeout = 5000;
server.headersTimeout = 5000;
server.listen(port, '0.0.0.0');
process.once('SIGTERM', () => server.close());
