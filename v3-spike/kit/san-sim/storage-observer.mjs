// Optional LAB reader; it emits a receipt only. No Evidence/Core/Worker writes.
import { readFileSync } from 'node:fs';
import { createHash } from 'node:crypto';
import { performance } from 'node:perf_hooks';
import { draftEvidence } from './storage-evidence-draft.mjs';
import { NAS_PROFILES } from './nas-model.mjs';
import { validatedBlockSignals } from './storage-block-observer-signals.mjs';
import { validatedNasSignals } from './nas-observer-signals.mjs';
const allowed = new Set(['powermax','powerstore','flasharray','ontap',...NAS_PROFILES]);
const runShape = /^RUN-[A-F0-9]{16}$/;
const uuidShape = /^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/;
const hex = /^[0-9a-f]{64}$/;
function demand(ok, reason) { if (!ok) throw Error(reason); }
const decimal = (n) => /^[1-9][0-9]{0,14}$/.test(n);
async function read(profile, runId, instance, revisionText, prepare) {
  demand(allowed.has(profile) && runShape.test(runId) && uuidShape.test(instance) &&
         decimal(revisionText), 'invalid_selection');
  const revision = Number(revisionText);
  const local = process.env.COLLECTOR_API_ORIGIN ?? 'http://storage-mock-api:8081';
  demand(/^http:\/\/(?:storage-mock-api:8081|127\.0\.0\.1:[1-9][0-9]{3,4})$/.test(local), 'wrong_origin');
  const dir = process.env.SIM_SECRET_DIRECTORY ?? '/run/secrets';
  const key = readFileSync(dir+'/mock_api_reader','utf8').trim();
  demand(hex.test(key), 'invalid_reader_token');
  const start = performance.now();
  const response = await fetch(local+'/mock/v1/'+profile+'/runs/'+runId+'/bundle?revision='+revisionText+'&instance='+instance,
    { method:'GET', redirect:'error', signal:AbortSignal.timeout(2500),
      headers:{ authorization:'Bearer '+key, accept:'application/json' } });
  if (!response.ok) {
    await response.body?.cancel();
    throw Error(response.status===409?'stale_simulation':'read_rejected');
  }
  demand(response.body && (response.headers.get('content-type') ?? '').startsWith('application/json')
    && !(Number(response.headers.get('content-length')) > 65536), 'invalid_payload');
  const chunks = [];
  let size=0;
  for await (const chunk of response.body) {
    size += chunk.length;
    demand(size <= 65536, 'oversize_payload');
    chunks.push(chunk);
  }
  demand(performance.now()-start <= 2500, 'elapsed_read');
  const raw=Buffer.concat(chunks);
  const d=JSON.parse(raw.toString('utf8'));
  demand(d?.api_version==='aiops-storage-mock/v1' && d.resource==='bundle' && d.profile===profile &&
         d.run_id===runId && d.simulator_instance===instance && d.revision===revision &&
         d.target===(NAS_PROFILES.includes(profile)?'lab-nas-share-01':'lab-array-01') &&
         d.simulated===true && d.vendor_api_compatible===false && d.physical_io_verified===false &&
         d.production_authorized===false, 'foreign_observation');
  const {mapped,signals}=NAS_PROFILES.includes(profile)?validatedNasSignals(d):validatedBlockSignals(d,profile);
  const receipt = {
    schema:'aiops-lab-storage-observation/v1', classification:'SYNTHETIC_LAB_COLLECTOR_RECEIPT',
    observed_at:new Date().toISOString(), profile, run_id:runId, simulator_instance:instance, revision,
    target:d.target, scenario:d.scenario, candidate_incident_type:mapped,
    input_sha256:createHash('sha256').update(raw).digest('hex'),
    signals,
    core_written:false, evidence_written:false, action_authorized:false,
    physical_io_verified:false, production_authorized:false,
  };
  return prepare ? draftEvidence(receipt, raw) : receipt;
}
const args=process.argv.slice(2);
const prepare=args.at(-1)==='--prepare-evidence';
if(prepare) args.pop();
if (args.length!==4) {
  console.error('usage: node storage-observer.mjs PROFILE RUN INSTANCE REVISION [--prepare-evidence]');
  process.exitCode=2;
} else {
  try { console.log(JSON.stringify(await read(...args,prepare))); }
  catch(e) {
    const known=['invalid_selection','wrong_origin','invalid_reader_token','stale_simulation','read_rejected',
      'invalid_payload','oversize_payload','elapsed_read','foreign_observation','unknown_scenario',
      'foreign_catalog_mapping','invalid_signals','inconsistent_signals','invalid_evidence_input'];
    console.error('STORAGE_OBSERVATION_REJECTED: '+(known.includes(e.message)?e.message:'unavailable_or_invalid'));
    process.exitCode=1;
  }
}
