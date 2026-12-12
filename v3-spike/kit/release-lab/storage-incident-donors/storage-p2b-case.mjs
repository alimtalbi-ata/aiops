import { createHash } from 'node:crypto';
import { arrayBaseline,arraySignals,arrayTransition,arrayCase } from './array-model.mjs';
import { projection } from './mock-projections.mjs';
import { validatedBlockSignals } from './storage-block-observer-signals.mjs';
import { draftEvidence } from './storage-evidence-draft.mjs';

export const SIM='RUN-1111111111111111', CORE='RUN-2222222222222222';
const INSTANCE='11111111-2222-4444-8888-111111111111';
export const CLOCK=Date.parse('2026-12-11T21:23:00.000Z');
export function fixture(scenario,op) {
  const clean=arrayBaseline();
  const fault=arrayTransition(clean,scenario,'fault').data;
  const catchingUp=op==='converge'?arrayTransition(fault,scenario,'restore').data:fault;
  const a=op==='fault'?fault:arrayTransition(catchingUp,scenario,op).data;
  const profile='powermax', target='lab-array-01', revision=op==='fault'?1:op==='restore'?2:3;
  const state={source:'SAN_SIMULATOR_LAB',simulated:true,physical_io_verified:false,production_authorized:false,
    profile,target,revision,run_id:SIM,simulator_instance:INSTANCE,scenario,scenario_type:arrayCase(profile,scenario),
    array:a,...arraySignals(a)};
  const packet=projection(state,profile,SIM,'bundle');
  const raw=Buffer.from(JSON.stringify(packet));
  const {mapped,signals}=validatedBlockSignals(packet,profile);
  const x=draftEvidence({classification:'SYNTHETIC_LAB_COLLECTOR_RECEIPT',
    input_sha256:createHash('sha256').update(raw).digest('hex'), observed_at:new Date(CLOCK).toISOString(),
    profile,target,revision,run_id:SIM,simulator_instance:INSTANCE,scenario,candidate_incident_type:mapped,signals,
    core_written:false,evidence_written:false,action_authorized:false,physical_io_verified:false,production_authorized:false},raw);
  const core={mode:'DEMO',synthetic:true,status:'CREATED',run_id:CORE,incident_id:'INC-REPLICA-01',
    scenario_id:mapped,target,simulator_instance:INSTANCE,revision,sim_run_id:SIM,
    profile,input_sha256:x.evidence_request.payload.input_sha256};
  return {x,core};
}
