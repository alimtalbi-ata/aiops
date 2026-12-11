// Neutral management-plane model. No real device, command execution or I/O.
export const ARRAY_PROFILES = Object.freeze(['powermax', 'powerstore', 'flasharray', 'ontap']);
export const ARRAY_CASES = Object.freeze([
  'capacity', 'path-loss', 'replication-link', 'replication-lag',
  'snapshot-failure', 'snapshot-copy-lag',
]);
export const ARRAY_CLI = Object.freeze({
  capacity: 'lab-array capacity show',
  paths: 'lab-array paths show',
  replication: 'lab-array replication show',
  snapshots: 'lab-array snapshot show',
  copies: 'lab-array snapshot-copy show',
});
const GIB = 1024 ** 3;
const UP_TO_DATE = 30;
const RPO = 300;
const FREE_FLOOR = 150 * GIB;

export function arrayCase(profile, scenario) {
  // A related scenario is not automatic authority to ingest under a different type.
  if (scenario === 'capacity' && profile !== 'ontap') return 'SAN_CAPACITY';
  if (scenario === 'path-loss' && profile !== 'ontap') return 'SAN_MULTIPATH_DEGRADED';
  if (['replication-link', 'replication-lag'].includes(scenario) && profile !== 'ontap') {
    return 'SAN_REPLICATION_LAG';
  }
  if (scenario === 'snapshot-failure' && profile === 'ontap') return 'NAS_SNAPSHOT_FAILURE';
  return null;
}

export function arrayBaseline() {
  return {
    pool: { id: 'pool-lab-01', usable_bytes: 1000 * GIB, used_bytes: 650 * GIB },
    paths: { A: true, B: true },
    replication: { id: 'replication-lab-01', link_up: true, state: 'SYNCED',
                   lag_seconds: UP_TO_DATE, rpo_seconds: RPO },
    snapshot: { id: 'snapshot-lab-01', state: 'READY', last_success_age_seconds: 90 },
    copy: { target: 'array-lab-peer', state: 'SYNCED', lag_seconds: 90, rpo_seconds: RPO },
  };
}

export function arraySignals(a) {
  const free = a.pool.usable_bytes - a.pool.used_bytes;
  const active = Number(a.paths.A) + Number(a.paths.B);
  return {
    active_paths: active, pool_free_bytes: free, pool_min_free_bytes: FREE_FLOOR,
    replication_link_up: a.replication.link_up, replication_lag_seconds: a.replication.lag_seconds,
    replication_rpo_seconds: RPO, snapshot_ok: a.snapshot.state === 'READY',
    snapshot_age_seconds: a.snapshot.last_success_age_seconds,
    snapshot_copy_ok: a.copy.state === 'SYNCED', snapshot_copy_lag_seconds: a.copy.lag_seconds,
    target_within_rpo: a.replication.link_up && a.replication.state === 'SYNCED'
       && a.replication.lag_seconds <= RPO && a.copy.state === 'SYNCED' && a.copy.lag_seconds <= RPO,
  };
}

export function arrayTransition(a, scenario, operation) {
  const b = structuredClone(a);
  if (operation === 'fault') {
    switch (scenario) {
      case 'capacity': b.pool.used_bytes = 970 * GIB; break;
      case 'path-loss': b.paths.A = false; break;
      case 'replication-link':
        Object.assign(b.replication, { link_up: false, state: 'PAUSED', lag_seconds: 1800 });
        Object.assign(b.copy, { state: 'BLOCKED', lag_seconds: 2000 });
        break;
      case 'replication-lag':
        Object.assign(b.replication, { state: 'LAGGING', lag_seconds: 1200 }); break;
      case 'snapshot-failure':
        Object.assign(b.snapshot, { state: 'FAILED', last_success_age_seconds: 1800 }); break;
      case 'snapshot-copy-lag':
        Object.assign(b.copy, { state: 'LAGGING', lag_seconds: 1800 }); break;
      default: throw Error('unknown array scenario');
    }
    return { data: b, phase: 'DEGRADED', event: 'ARRAY_FAULT' };
  }
  if (operation === 'restore') {
    switch (scenario) {
      case 'capacity': b.pool.used_bytes = 710 * GIB; break;
      case 'path-loss': b.paths.A = true; break;
      case 'snapshot-failure':
        Object.assign(b.snapshot, { state: 'READY', last_success_age_seconds: 0 }); break;
      case 'replication-link':
      case 'replication-lag':
        Object.assign(b.replication, { link_up: true, state: 'CATCHING_UP' });
        if (scenario === 'replication-link') b.copy.state = 'CATCHING_UP';
        return { data: b, phase: 'CATCHING_UP', event: 'REPLICATION_RESUMED' };
      case 'snapshot-copy-lag':
        b.copy.state = 'CATCHING_UP';
        return { data: b, phase: 'CATCHING_UP', event: 'SNAPSHOT_COPY_RESUMED' };
      default: throw Error('unknown array scenario');
    }
    return { data: b, phase: 'RESTORED', event: 'ARRAY_RESTORED' };
  }
  if (operation === 'converge' && ['replication-link', 'replication-lag', 'snapshot-copy-lag'].includes(scenario)) {
    if (scenario !== 'snapshot-copy-lag') {
      Object.assign(b.replication, { state: 'SYNCED', lag_seconds: UP_TO_DATE });
    }
    if (scenario !== 'replication-lag') {
      Object.assign(b.copy, { state: 'SYNCED', lag_seconds: 90 });
    }
    return { data: b, phase: 'RESTORED', event: 'REPLICATION_WITHIN_RPO' };
  }
  throw Error('invalid model transition');
}

export function arrayCli(a, probe) {
  const signals = arraySignals(a);
  const rows = {
    capacity: { ...a.pool, free_bytes: signals.pool_free_bytes, min_free_bytes: signals.pool_min_free_bytes },
    paths: { ...a.paths, active_paths: signals.active_paths },
    replication: a.replication,
    snapshots: a.snapshot,
    copies: a.copy,
  };
  return Object.entries(rows[probe]).map(([k, v]) => k + ': ' + v).join('\n') + '\n';
}
