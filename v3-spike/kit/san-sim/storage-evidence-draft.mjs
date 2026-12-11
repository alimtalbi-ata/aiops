// Called only after the existing observer validates a fresh, pinned bundle.
import { createHash } from 'node:crypto';

export function draftEvidence(validatedReceipt, raw) {
  const x = validatedReceipt;
  const digest = createHash('sha256').update(raw).digest('hex');
  if (x.input_sha256 !== digest || x.classification !== 'SYNTHETIC_LAB_COLLECTOR_RECEIPT' ||
      x.action_authorized !== false || x.core_written !== false || x.evidence_written !== false ||
      x.physical_io_verified !== false || x.production_authorized !== false) {
    throw Error('invalid_evidence_input');
  }
  const tuple = {
    sim_run_id: x.run_id, simulator_instance: x.simulator_instance, revision: x.revision,
    profile: x.profile, target: x.target,
  };
  return {
    result:'STORAGE_EVIDENCE_DRAFT_ONLY', submitted:false, core_written:false, evidence_written:false,
    action_authorized:false, physical_io_verified:false, production_authorized:false,
    evidence_request:{
      source:'aiops-storage-sim-lab/v1',
      external_id:[x.run_id,x.simulator_instance,String(x.revision)].join(':'),
      observed_at:x.observed_at,
      claim:'Synthetic storage simulator observation; not a diagnosis or physical verification',
      confidence:1,
      provenance:{
        synthetic:true, scope:'LAB', source_contract:'aiops-storage-mock/v1',
        ...tuple, input_sha256:digest,
      },
      payload:{
        schema:'aiops-storage-evidence-draft/v1', ...tuple,
        scenario:x.scenario, candidate_incident_type:x.candidate_incident_type,
        signals:x.signals, source_packet_base64:raw.toString('base64'), input_sha256:digest,
        physical_io_verified:false, production_authorized:false,
      },
    },
  };
}
