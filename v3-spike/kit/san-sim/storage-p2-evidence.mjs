// Pure LAB bridge; never publishes Evidence, creates a Core Run or grants action.
import { createHash } from 'node:crypto';
import { isDeepStrictEqual } from 'node:util';
import { PROFILES, RUN, INSTANCE } from './mock-projections.mjs';
import { NAS_PROFILES } from './nas-model.mjs';
import { validatedBlockSignals } from './storage-block-observer-signals.mjs';
import { validatedNasSignals } from './nas-observer-signals.mjs';

const LABELS = ['submitted','core_written','evidence_written','action_authorized','physical_io_verified','production_authorized'];
const FRESH_MS = 60_000;
const HEX = /^[0-9a-f]{64}$/;
function expect(ok, reason) { if (!ok) throw Error(reason); }
const digest = data => createHash('sha256').update(data).digest('hex');

export function projectStorageForExistingRun(draft, core, nowMs) {
  expect(Number.isSafeInteger(nowMs), 'invalid_observation_clock');
  expect(draft?.result==='STORAGE_EVIDENCE_DRAFT_ONLY' && LABELS.every(k=>draft[k]===false), 'invalid_lab_draft');
  const x = draft.evidence_request;
  const p = x?.payload;
  const provenance = x?.provenance;
  expect(x?.source==='aiops-storage-sim-lab/v1' && p?.schema==='aiops-storage-evidence-draft/v1' &&
    provenance?.source_contract==='aiops-storage-mock/v1' && provenance.synthetic===true && provenance.scope==='LAB' &&
    p.production_authorized===false && p.physical_io_verified===false &&
    typeof p.source_packet_base64==='string' && p.source_packet_base64.length>0 && p.source_packet_base64.length<=87384 &&
    typeof p.input_sha256==='string' && HEX.test(p.input_sha256), 'foreign_lab_source');
  expect(typeof x.observed_at==='string' && /^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z$/.test(x.observed_at), 'invalid_observation_time');
  const time=Date.parse(x.observed_at);
  expect(Number.isFinite(time) && new Date(time).toISOString()===x.observed_at && nowMs>=time && nowMs-time<=FRESH_MS,
    'stale_or_future_observation');
  const raw=Buffer.from(p.source_packet_base64,'base64');
  expect(raw.length>0 && raw.length<=65536 && raw.toString('base64')===p.source_packet_base64 &&
    digest(raw)===p.input_sha256 && provenance.input_sha256===p.input_sha256,'changed_origin_bytes');
  const packet=JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(raw));
  const nas=NAS_PROFILES.includes(packet.profile);
  expect(packet.resource==='bundle' && packet.api_version==='aiops-storage-mock/v1' &&
    packet.simulated===true && packet.vendor_api_compatible===false && packet.physical_io_verified===false &&
    packet.production_authorized===false && PROFILES.includes(packet.profile) && RUN.test(packet.run_id) &&
    INSTANCE.test(packet.simulator_instance) && Number.isSafeInteger(packet.revision) && packet.revision>0 &&
    packet.target===(nas?'lab-nas-share-01':'lab-array-01'), 'foreign_origin_scope');
  for(const key of ['profile','simulator_instance','revision','target']) {
    expect(packet[key]===p[key] && packet[key]===provenance[key],'foreign_origin_tuple');
  }
  expect(p.sim_run_id===packet.run_id && provenance.sim_run_id===packet.run_id &&
    x.external_id===[packet.run_id,packet.simulator_instance,String(packet.revision)].join(':') &&
    p.scenario===packet.scenario,'foreign_origin_run');
  const {mapped,signals}=nas?validatedNasSignals(packet):validatedBlockSignals(packet,packet.profile);
  expect(p.candidate_incident_type===mapped && isDeepStrictEqual(p.signals,signals),'inconsistent_draft_signals');
  // Unmapped observations remain evidence-only; never infer or relabel an incident.
  if(mapped===null) return {classification:'V3_STORAGE_OBSERVATION_WITHOUT_CATALOGUE_LINK',
    model_observations:{source:'SYNTHETIC_LAB_STORAGE',observed_at:x.observed_at,target:packet.target,signals},
    evidence_request:null,submitted:false,production_authorized:false,action_authorized:false};
  // This shape is an explicit trusted Core selection, not something read from the model or the mock.
  expect(core?.mode==='DEMO' && core?.synthetic===true && core?.status==='CREATED' &&
    typeof core.run_id==='string' && RUN.test(core.run_id) && core.run_id!==packet.run_id &&
    typeof core.incident_id==='string' && /^INC-[A-Za-z0-9-]{1,90}$/.test(core.incident_id) &&
    core.scenario_id===mapped && core.target===packet.target &&
    core.simulator_instance===packet.simulator_instance && core.revision===packet.revision &&
    core.sim_run_id===packet.run_id,'foreign_or_ineligible_core_run');
  const binding={run_id:core.run_id,incident_id:core.incident_id};
  // Only this projection goes to diagnosis. Raw bytes, fault label, scenario and expected answer stay in Evidence.
  const model_observations={source:'SYNTHETIC_LAB_STORAGE',...binding,observed_at:x.observed_at,target:packet.target,signals};
  return {classification:'V3_STORAGE_EVIDENCE_BOUND_DRAFT_ONLY',model_observations,
    evidence_request:{...x,provenance:{...provenance,...binding},payload:{...p,...binding}},
    submitted:false,action_authorized:false,physical_io_verified:false,production_authorized:false};
}
