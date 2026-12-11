// File-service model only. No NFS/SMB listener, credentials or physical I/O.
export const NAS_PROFILES = Object.freeze(['ontap-nas','flashblade','powerscale']);
export const NAS_CASES = Object.freeze([
  'nfs-unavailable','smb-unavailable','quota-exhaustion','snapshot-failure','replication-link','replication-lag',
]);
export const NAS_CLI = Object.freeze({
  protocols:'lab-nas protocols show', quota:'lab-nas quota show',
  snapshots:'lab-nas snapshot show', replication:'lab-nas replication show',
});
const GIB = 1024**3;
export const NAS_CANONICAL = Object.freeze({
  'nfs-unavailable':'NAS_PROTOCOL_UNAVAILABLE',
  'smb-unavailable':'NAS_PROTOCOL_UNAVAILABLE',
  'quota-exhaustion':'NAS_QUOTA_EXHAUSTION',
  'snapshot-failure':'NAS_SNAPSHOT_FAILURE',
  'replication-link':null,
  'replication-lag':null,
});
export function nasBaseline() {
  return {
    share:'lab-nas-share-01', nfs_available:true, smb_available:true,
    quota_limit_bytes:100*GIB, quota_used_bytes:65*GIB,
    snapshot_status:'READY', snapshot_last_success_age_seconds:90,
    replication_link_up:true, replication_state:'SYNCED', replication_lag_seconds:30,
    replication_rpo_seconds:300,
  };
}
export function nasView(n) {
  return { ...n, quota_free_bytes:n.quota_limit_bytes-n.quota_used_bytes,
    replication_within_rpo:n.replication_link_up && n.replication_state==='SYNCED' &&
      n.replication_lag_seconds<=n.replication_rpo_seconds };
}
export function nasTransition(n,scenario,operation) {
  const x={...n};
  const fault=operation==='fault';
  if(scenario==='replication-link' || scenario==='replication-lag') {
    if (fault) {
      x.replication_link_up=scenario==='replication-lag';
      x.replication_state=x.replication_link_up?'LAGGING':'PAUSED';
      x.replication_lag_seconds=1800;
      return {data:x,phase:'DEGRADED',event:'NAS_FAULT'};
    }
    if (operation==='restore') {
      x.replication_link_up=true;
      x.replication_state='CATCHING_UP';
      return {data:x,phase:'CATCHING_UP',event:'NAS_REPLICATION_RESUMED'};
    }
    if (operation==='converge') {
      x.replication_state='SYNCED';
      x.replication_lag_seconds=45;
      return {data:x,phase:'RESTORED',event:'NAS_REPLICATION_WITHIN_RPO'};
    }
  }
  if (!fault && operation!=='restore') throw Error('invalid NAS transition');
  switch(scenario) {
    case 'nfs-unavailable': x.nfs_available=!fault; break;
    case 'smb-unavailable': x.smb_available=!fault; break;
    case 'quota-exhaustion': x.quota_used_bytes=(fault?100:75)*GIB; break;
    case 'snapshot-failure':
      x.snapshot_status=fault?'FAILED':'READY';
      x.snapshot_last_success_age_seconds=fault?1800:0;
      break;
    default: throw Error('unknown NAS scenario');
  }
  return {data:x,phase:fault?'DEGRADED':'RESTORED',event:fault?'NAS_FAULT':'NAS_RESTORED'};
}
export function nasCli(n,probe) {
  const t=nasView(n);
  const fields={
    protocols:['share','nfs_available','smb_available'],
    quota:['quota_limit_bytes','quota_used_bytes','quota_free_bytes'],
    snapshots:['snapshot_status','snapshot_last_success_age_seconds'],
    replication:['replication_link_up','replication_state','replication_lag_seconds','replication_rpo_seconds','replication_within_rpo'],
  };
  return fields[probe].map(k=>k+': '+t[k]).join('\n')+'\n';
}
