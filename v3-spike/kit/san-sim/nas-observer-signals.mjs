// File-service observation codec; never treats NAS probes as FC paths.
import { NAS_CANONICAL } from './nas-model.mjs';

export function validatedNasSignals(packet) {
  function require(ok, reason='invalid_signals') { if (!ok) throw Error(reason); }
  require(Object.hasOwn(NAS_CANONICAL,packet.scenario),'unknown_scenario');
  const mapped=NAS_CANONICAL[packet.scenario];
  require(packet.scenario_type===mapped,'foreign_catalog_mapping');
  const {protocols:p,quota:q,snapshots:s,replication:r}=packet.data;
  require(p && q && s && r);
  require([p.nfs_available,p.smb_available,r.link_up,r.within_rpo].every(v=>typeof v==='boolean'));
  require([q.limit_bytes,q.used_bytes,q.free_bytes,s.last_success_age_seconds,
           r.lag_seconds,r.rpo_seconds].every(v=>Number.isSafeInteger(v)&&v>=0));
  require(q.limit_bytes>0 && r.rpo_seconds>0 && q.limit_bytes-q.used_bytes===q.free_bytes,'inconsistent_signals');
  require(['READY','FAILED'].includes(s.local_state) &&
          ['SYNCED','PAUSED','LAGGING','CATCHING_UP'].includes(r.state));
  const within=r.link_up && r.state==='SYNCED' && r.lag_seconds<=r.rpo_seconds;
  require(r.within_rpo===within,'inconsistent_signals');
  return {
    mapped, signals:{
      nfs_available:p.nfs_available, smb_available:p.smb_available,
      quota_limit_bytes:q.limit_bytes, quota_used_bytes:q.used_bytes, quota_free_bytes:q.free_bytes,
      snapshot_job_state:s.local_state,snapshot_last_success_age_seconds:s.last_success_age_seconds,
      replication_link_up:r.link_up,replication_state:r.state,replication_lag_seconds:r.lag_seconds,
      replication_rpo_seconds:r.rpo_seconds,replication_within_rpo:within,
    },
  };
}
