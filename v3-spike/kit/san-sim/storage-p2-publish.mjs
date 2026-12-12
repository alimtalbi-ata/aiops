// Append/readback boundary for an independently selected synthetic LAB Run.
// Called by a trusted coordinator, never by the mock simulator or the model.
import { isDeepStrictEqual } from 'node:util';
import { projectStorageForExistingRun } from './storage-p2-evidence.mjs';

const RUN = /^RUN-[A-F0-9]{16}$/;
const HEX = /^[0-9a-f]{64}$/;
const EVD = /^EVD-[A-F0-9]{16}$/;
const tuple = ['sim_run_id','simulator_instance','revision','profile','target','input_sha256','run_id','incident_id'];
const pick = (obj,keys) => Object.fromEntries(keys.map(k=>[k,obj[k]]));
function require(ok,code) { if (!ok) throw Error(code); }
function scope(value) {
  return pick(value,['run_id','incident_id','mode','synthetic','status','scenario_id','target',
    'simulator_instance','revision','sim_run_id','profile','input_sha256','version']);
}

// Ports are provisioned by the LAB coordinator. readCoreSelection must join the
// authoritative Core record and the pinned simulator mapping; no HTTP body or
// observation may serve as that selection. Evidence transport owns internal routing.
export async function publishStorageEvidence(draft, runId, ports, now = Date.now) {
  require(typeof runId==='string' && RUN.test(runId) && typeof now==='function' &&
    ['readCoreSelection','appendEvidence','readEvidence'].every(k=>typeof ports?.[k]==='function'),
    'invalid_storage_publish_boundary');
  const selected=await ports.readCoreSelection(runId);
  require(selected?.run_id===runId && Number.isSafeInteger(selected.version) && selected.version>0,
    'storage_core_selection_missing');
  const pinned=scope(selected);
  const projected=projectStorageForExistingRun(draft,pinned,now());
  if (!projected.evidence_request) return projected;
  require(projected.evidence_request.payload.input_sha256===pinned.input_sha256 &&
    projected.evidence_request.payload.profile===pinned.profile,'unbound_storage_origin');
  const current=await ports.readCoreSelection(runId);
  require(current && isDeepStrictEqual(scope(current),pinned),'storage_core_selection_changed');
  const fresh=projectStorageForExistingRun(draft,pinned,now());
  require(isDeepStrictEqual(fresh,projected),'storage_draft_changed');
  const x=fresh.evidence_request;
  const doc={
    ...pick(x,['source','external_id','observed_at']),
    claim:'Synthetic storage simulator observation; not a diagnosis or physical verification',
    confidence:1,
    provenance:pick(x.provenance,['synthetic','scope','source_contract',...tuple]),
    payload:pick(x.payload,['schema',...tuple,'scenario','candidate_incident_type','signals',
      'source_packet_base64','physical_io_verified','production_authorized']),
  };
  // No automatic repeat if the append succeeds but the readback fails.
  const ref=await ports.appendEvidence(structuredClone(doc));
  require(typeof ref?.evidence_id==='string' && EVD.test(ref.evidence_id) &&
    typeof ref?.payload_hash==='string' && HEX.test(ref.payload_hash) &&
    (ref.deduplicated===true || ref.synthetic===true),'storage_evidence_append_unverified');
  const row=await ports.readEvidence(ref.evidence_id);
  require(row?.evidence_id===ref.evidence_id && row.payload_hash===ref.payload_hash &&
    row.source===doc.source && row.external_id===doc.external_id &&
    Date.parse(row.observed_at)===Date.parse(doc.observed_at) &&
    row.claim===doc.claim && row.confidence===doc.confidence &&
    isDeepStrictEqual(row.provenance,doc.provenance) && isDeepStrictEqual(row.payload,doc.payload),
    'storage_evidence_readback_mismatch');
  return {
    classification:'V3_STORAGE_EVIDENCE_APPEND_READBACK_LAB_ONLY',
    model_observations:fresh.model_observations,
    evidence_ref:{evidence_id:ref.evidence_id,payload_hash:ref.payload_hash,run_id:pinned.run_id},
    submitted:true, deduplicated:ref.deduplicated===true,
    action_authorized:false, physical_io_verified:false, production_authorized:false,
  };
}
