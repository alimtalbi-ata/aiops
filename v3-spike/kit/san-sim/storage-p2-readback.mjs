// Read-only handoff from persisted P2 Evidence to a trusted LAB diagnosis coordinator.
// Never call with user-supplied ports, never treat a simulated target as a Twin asset.
import { createHash } from 'node:crypto';
import { isDeepStrictEqual } from 'node:util';
import { projectStorageForExistingRun } from './storage-p2-evidence.mjs';

const RUN=/^RUN-[A-F0-9]{16}$/;
const EVD=/^EVD-[A-F0-9]{16}$/;
const HEX=/^[a-f0-9]{64}$/;
const tuple=['sim_run_id','simulator_instance','revision','profile','target','input_sha256','run_id','incident_id'];
const scopeKeys=['run_id','incident_id','mode','synthetic','status','scenario_id','target',
  'simulator_instance','revision','sim_run_id','profile','input_sha256','version'];
const pick=(v,ks)=>Object.fromEntries(ks.map(k=>[k,v[k]]));
function need(ok,reason) { if(!ok) throw Error(reason); }
function fields(v,keys) {
  return v && Object.getPrototypeOf(v)===Object.prototype &&
    isDeepStrictEqual(Object.keys(v).sort(),[...keys].sort());
}
// Evidence uses Python json.dumps(sort_keys=True,separators=(',',':')).
// The P2 payload contract is ASCII strings, booleans and safe integers only.
function canonical(v) {
  if(typeof v==='string') {
    need(/^[\x20-\x7e]*$/.test(v),'storage_noncanonical_payload');
    return JSON.stringify(v);
  }
  if(typeof v==='boolean' || v===null) return JSON.stringify(v);
  if(Number.isSafeInteger(v) && !Object.is(v,-0)) return String(v);
  need(v && Object.getPrototypeOf(v)===Object.prototype,'storage_noncanonical_payload');
  return '{'+Object.keys(v).sort().map(k=>canonical(k)+':'+canonical(v[k])).join(',')+'}';
}

export async function readStorageForDiagnosis(runId,ref,ports,now=Date.now) {
  need(typeof runId==='string' && RUN.test(runId) && fields(ref,['run_id','evidence_id','payload_hash']) &&
    ref.run_id===runId && typeof ref.evidence_id==='string' && EVD.test(ref.evidence_id) &&
    typeof ref.payload_hash==='string' && HEX.test(ref.payload_hash) &&
    typeof ports?.readCoreSelection==='function' && typeof ports?.readEvidence==='function' &&
    typeof now==='function','storage_invalid_readback_boundary');
  const pin=structuredClone(ref);
  const initial=await ports.readCoreSelection(runId);
  need(initial?.run_id===runId && Number.isSafeInteger(initial.version) && initial.version>0,
    'storage_core_selection_missing');
  const core=structuredClone(pick(initial,scopeKeys));
  const row=await ports.readEvidence(pin.evidence_id);
  need(row?.evidence_id===pin.evidence_id && row.payload_hash===pin.payload_hash &&
    row.source==='aiops-storage-sim-lab/v1' &&
    row.claim==='Synthetic storage simulator observation; not a diagnosis or physical verification' &&
    row.confidence===1,'storage_foreign_evidence');
  const p=row.payload, q=row.provenance;
  need(fields(p,['schema',...tuple,'scenario','candidate_incident_type','signals',
    'source_packet_base64','physical_io_verified','production_authorized']) &&
    fields(q,['synthetic','scope','source_contract',...tuple]) &&
    p.run_id===runId && p.incident_id===core.incident_id &&
    tuple.every(k=>p[k]===q[k] && p[k]===core[k]),
    'storage_foreign_evidence_binding');
  const canonicalPayload=canonical(p);
  need(canonicalPayload.length<=65536 &&
    createHash('sha256').update(canonicalPayload).digest('hex')===pin.payload_hash,
    'storage_evidence_hash_mismatch');
  // PostgreSQL/FastAPI can serialize the same UTC instant with +00:00 or Z.
  need(typeof row.observed_at==='string' &&
    /^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,3}0{0,3})?(?:Z|\+00:00)$/.test(row.observed_at) &&
    Number.isFinite(Date.parse(row.observed_at)),'storage_invalid_observation_time');
  const observed_at=new Date(row.observed_at).toISOString();
  const draft={result:'STORAGE_EVIDENCE_DRAFT_ONLY',submitted:false,core_written:false,
    evidence_written:false,action_authorized:false,physical_io_verified:false,production_authorized:false,
    evidence_request:{...pick(row,['source','external_id','claim','confidence']),
      observed_at,provenance:structuredClone(q),payload:structuredClone(p)}};
  const latest=await ports.readCoreSelection(runId);
  need(latest && isDeepStrictEqual(pick(latest,scopeKeys),core),'storage_core_selection_changed');
  const projection=projectStorageForExistingRun(draft,core,now());
  need(projection.classification==='V3_STORAGE_EVIDENCE_BOUND_DRAFT_ONLY' &&
    isDeepStrictEqual(projection.evidence_request.payload,p) &&
    isDeepStrictEqual(projection.evidence_request.provenance,q),'storage_readback_projection_mismatch');
  return {classification:'V3_STORAGE_DIAGNOSIS_INPUT_READBACK_ONLY',
    evidence_ref:pin, storage_binding:core, model_observations:projection.model_observations,
    twin_asset_binding_verified:false, model_inference_performed:false,
    root_cause:'UNKNOWN', action_authorized:false,physical_io_verified:false,production_authorized:false};
}
