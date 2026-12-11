// Repository-owned synthetic contracts. These are not vendor wire formats.
import { NAS_PROFILES, NAS_CASES, NAS_CANONICAL } from './nas-model.mjs';
export const PROFILES = Object.freeze(['powermax', 'powerstore', 'flasharray', 'ontap', ...NAS_PROFILES]);
const NAS_RESOURCES = Object.freeze(['bundle','protocols','quota','snapshots','replication']);
export function supportsResource(profile, resource) {
  return (NAS_PROFILES.includes(profile)?NAS_RESOURCES:RESOURCES).includes(resource);
}
export function supportsVendor(profile) { return !NAS_PROFILES.includes(profile); }
export const RESOURCES = Object.freeze(['bundle', 'capacity', 'paths', 'replication', 'snapshots', 'copies']);
export const RUN = /^RUN-[A-F0-9]{16}$/;
export const INSTANCE = /^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/;
const isInt = (n) => Number.isSafeInteger(n) && n >= 0;
const isBool = (x) => typeof x === 'boolean';
function require(ok) { if (!ok) throw Error('inconsistent simulation response'); }

function nasProjection(s,profile,runId,resource) {
  const n=s.nas;
  require(n && s.target==='lab-nas-share-01' && n.share===s.target &&
     NAS_CASES.includes(s.scenario) && s.scenario_type===NAS_CANONICAL[s.scenario]);
  require([n.nfs_available,n.smb_available,n.replication_link_up,n.replication_within_rpo].every(isBool));
  require([n.quota_limit_bytes,n.quota_used_bytes,n.quota_free_bytes,n.snapshot_last_success_age_seconds,
    n.replication_lag_seconds,n.replication_rpo_seconds].every(isInt));
  require(['READY','FAILED'].includes(n.snapshot_status) &&
    ['SYNCED','PAUSED','LAGGING','CATCHING_UP'].includes(n.replication_state));
  require(n.quota_free_bytes===n.quota_limit_bytes-n.quota_used_bytes &&
    n.replication_within_rpo===(n.replication_link_up && n.replication_state==='SYNCED' &&
      n.replication_lag_seconds<=n.replication_rpo_seconds));
  const views={
    protocols:{nfs_available:n.nfs_available,smb_available:n.smb_available},
    quota:{limit_bytes:n.quota_limit_bytes,used_bytes:n.quota_used_bytes,free_bytes:n.quota_free_bytes},
    snapshots:{local_state:n.snapshot_status,last_success_age_seconds:n.snapshot_last_success_age_seconds},
    replication:{link_up:n.replication_link_up,state:n.replication_state,
       lag_seconds:n.replication_lag_seconds,rpo_seconds:n.replication_rpo_seconds,within_rpo:n.replication_within_rpo},
  };
  return {
    api_version:'aiops-storage-mock/v1', profile, run_id:runId,
    simulator_instance:s.simulator_instance, revision:s.revision,target:s.target,
    simulated:true,vendor_api_compatible:false,production_authorized:false,physical_io_verified:false,
    scenario:s.scenario,scenario_type:s.scenario_type,resource,data:resource==='bundle'?views:views[resource],
  };
}

export function projection(s, profile, runId, resource) {
  require(s && typeof s === 'object' && s.source === 'SAN_SIMULATOR_LAB'
    && s.simulated === true && s.physical_io_verified === false && s.production_authorized === false
    && s.profile === profile && PROFILES.includes(profile)
    && s.run_id === runId && RUN.test(runId) && INSTANCE.test(s.simulator_instance)
    && isInt(s.revision) && s.revision > 0 && supportsResource(profile,resource));
  if(NAS_PROFILES.includes(profile)) return nasProjection(s,profile,runId,resource);
  require(s.target==='lab-array-01');
  const a = s.array;
  require(a && a.pool && a.paths && a.replication && a.snapshot && a.copy);
  const { pool, paths, replication, snapshot, copy } = a;
  require([pool.usable_bytes, pool.used_bytes, s.pool_free_bytes, s.pool_min_free_bytes,
    replication.lag_seconds, replication.rpo_seconds, snapshot.last_success_age_seconds,
    copy.lag_seconds, copy.rpo_seconds].every(isInt));
  require([paths.A, paths.B, replication.link_up, s.snapshot_ok, s.snapshot_copy_ok,
    s.target_within_rpo].every(isBool));
  require(['SYNCED', 'PAUSED', 'LAGGING', 'CATCHING_UP'].includes(replication.state)
    && ['READY', 'FAILED'].includes(snapshot.state)
    && ['SYNCED', 'BLOCKED', 'LAGGING', 'CATCHING_UP'].includes(copy.state));
  const free = pool.usable_bytes - pool.used_bytes;
  const active = Number(paths.A) + Number(paths.B);
  const caughtUp = replication.link_up && replication.state === 'SYNCED' &&
    replication.lag_seconds <= replication.rpo_seconds &&
    copy.state === 'SYNCED' && copy.lag_seconds <= copy.rpo_seconds;
  require(free >= 0 && free === s.pool_free_bytes && active === s.active_paths &&
    s.replication_link_up === replication.link_up && s.target_within_rpo === caughtUp &&
    s.replication_lag_seconds === replication.lag_seconds &&
    s.snapshot_ok === (snapshot.state === 'READY') &&
    s.snapshot_copy_ok === (copy.state === 'SYNCED') &&
    s.snapshot_copy_lag_seconds === copy.lag_seconds);
  const views = {
    capacity: { usable_bytes: pool.usable_bytes, used_bytes: pool.used_bytes, free_bytes: free,
                min_free_bytes: s.pool_min_free_bytes, below_threshold: free < s.pool_min_free_bytes },
    paths: { active_paths: active, path_a_available: paths.A, path_b_available: paths.B },
    replication: { volume_link_up: replication.link_up, volume_state: replication.state,
                   volume_lag_seconds: replication.lag_seconds,
                   volume_rpo_seconds: replication.rpo_seconds, target_within_rpo: caughtUp },
    snapshots: { local_state: snapshot.state, last_success_age_seconds: snapshot.last_success_age_seconds },
    copies: { remote_state: copy.state, lag_seconds: copy.lag_seconds, rpo_seconds: copy.rpo_seconds },
  };
  return {
    api_version: 'aiops-storage-mock/v1', profile, run_id: runId,
    simulator_instance: s.simulator_instance, revision: s.revision, target: s.target,
    simulated: true, vendor_api_compatible: false, production_authorized: false,
    physical_io_verified: false, resource, scenario: s.scenario, scenario_type: s.scenario_type,
    data: resource === 'bundle' ? views : views[resource],
  };
}
