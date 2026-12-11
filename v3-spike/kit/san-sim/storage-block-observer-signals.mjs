// Shared parser for the current LAB block-storage observation contract.
const bytes = (x) => Number.isSafeInteger(x) && x >= 0;
function demand(ok, reason) { if (!ok) throw Error(reason); }
const expectedMap = {
  capacity:'SAN_CAPACITY',
  'path-loss':'SAN_MULTIPATH_DEGRADED',
  'replication-link':'SAN_REPLICATION_LAG',
  'replication-lag':'SAN_REPLICATION_LAG',
  'snapshot-failure':null,
  'snapshot-copy-lag':null,
};

export function validatedBlockSignals(d,profile) {
  demand(Object.hasOwn(expectedMap,d.scenario), 'unknown_scenario');
  const mapped = profile==='ontap' ? (d.scenario==='snapshot-failure'?'NAS_SNAPSHOT_FAILURE':null) : expectedMap[d.scenario];
  demand(d.scenario_type===mapped, 'foreign_catalog_mapping');
  const {capacity:c,paths:p,replication:r,snapshots:s,copies:x}=d.data;
  demand(c && p && r && s && x && [c.usable_bytes,c.used_bytes,c.free_bytes,c.min_free_bytes,
     p.active_paths,r.volume_lag_seconds,r.volume_rpo_seconds,s.last_success_age_seconds,
     x.lag_seconds,x.rpo_seconds].every(bytes), 'invalid_signals');
  demand([p.path_a_available,p.path_b_available,c.below_threshold,r.volume_link_up,r.target_within_rpo]
     .every(v=>typeof v==='boolean') &&
     ['SYNCED','PAUSED','LAGGING','CATCHING_UP'].includes(r.volume_state) &&
     ['READY','FAILED'].includes(s.local_state) &&
     ['SYNCED','BLOCKED','LAGGING','CATCHING_UP'].includes(x.remote_state), 'invalid_signals');
  const targetGood=r.volume_link_up && r.volume_state==='SYNCED' && r.volume_lag_seconds<=r.volume_rpo_seconds &&
                   x.remote_state==='SYNCED' && x.lag_seconds<=x.rpo_seconds;
  demand(c.usable_bytes-c.used_bytes===c.free_bytes && c.below_threshold===(c.free_bytes<c.min_free_bytes) &&
     p.active_paths===Number(p.path_a_available)+Number(p.path_b_available) && r.target_within_rpo===targetGood,
     'inconsistent_signals');
  return { mapped, signals:{
      pool_free_bytes:c.free_bytes, pool_min_free_bytes:c.min_free_bytes, active_paths:p.active_paths,
      replication_link_up:r.volume_link_up, replication_lag_seconds:r.volume_lag_seconds,
      replication_rpo_seconds:r.volume_rpo_seconds, snapshot_job_state:s.local_state,
      snapshot_last_success_age_seconds:s.last_success_age_seconds, snapshot_copy_state:x.remote_state,
      snapshot_copy_lag_seconds:x.lag_seconds, snapshot_copy_rpo_seconds:x.rpo_seconds,
      target_within_rpo:targetGood,
  }};
}
