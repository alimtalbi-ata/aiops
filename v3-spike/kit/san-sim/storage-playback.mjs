// The same pure transitions as san-sim. No network, simulator session or persisted runs.
import {ARRAY_PROFILES, ARRAY_CASES, arrayBaseline, arraySignals, arrayTransition} from './array-model.mjs';
import {NAS_PROFILES, NAS_CASES, nasBaseline, nasView, nasTransition} from './nas-model.mjs';

const seconds = n => n + ' s';
const gib = n => (n / 1024 ** 3) + ' Gio';
const available = ok => ok ? 'Disponible' : 'Indisponible';

function measurements(block, scenario, state) {
  const x = block ? arraySignals(state) : nasView(state);
  switch (scenario) {
    case 'capacity':
      return {'Espace libre': gib(x.pool_free_bytes), 'Seuil minimum': gib(x.pool_min_free_bytes)};
    case 'path-loss':
      return {'Chemins actifs': x.active_paths + ' / ' + Object.keys(state.paths).length,
              'Redondance': x.active_paths > 1 ? 'Maintenue' : 'Perdue'};
    case 'quota-exhaustion':
      return {'Quota libre': gib(x.quota_free_bytes), 'Quota total': gib(x.quota_limit_bytes)};
    case 'nfs-unavailable':
    case 'smb-unavailable':
      return {'Accès NFS': available(x.nfs_available), 'Accès SMB': available(x.smb_available)};
    case 'snapshot-failure':
      return {'Instantané': (block ? x.snapshot_ok : x.snapshot_status === 'READY') ? 'Prêt' : 'Échec',
              'Dernier succès': seconds(block ? x.snapshot_age_seconds : x.snapshot_last_success_age_seconds)};
    case 'snapshot-copy-lag':
      return {'Retard de copie': seconds(x.snapshot_copy_lag_seconds), 'Objectif RPO': seconds(state.copy.rpo_seconds),
              'Copie synchronisée': x.snapshot_copy_ok ? 'Oui' : 'Non'};
    case 'replication-link':
    case 'replication-lag': {
      const result = {'Lien': x.replication_link_up ? 'Actif' : 'Coupé',
                      'Retard': seconds(x.replication_lag_seconds), 'Objectif RPO': seconds(x.replication_rpo_seconds),
                      'Objectif respecté': (block ? x.target_within_rpo : x.replication_within_rpo) ? 'Oui' : 'Non'};
      if (block && scenario === 'replication-link') result['Retard de copie'] = seconds(x.snapshot_copy_lag_seconds);
      return result;
    }
    default: throw Error('Mesure absente');
  }
}

export function simulate(row) {
  const {family, profile, scenario, simulator_scenario: key} = row;
  const block = family === 'block';
  const engineKey = family === 'nas' && scenario === 'quota-saturated' ? 'quota-exhaustion' : scenario;
  if ((!block && family !== 'nas') || !(block ? ARRAY_PROFILES : NAS_PROFILES).includes(profile)
      || !(block ? ARRAY_CASES : NAS_CASES).includes(key) || key !== engineKey
      || row.id !== ['storage', family, profile, scenario].join('.')) {
    throw Error('Scénario incompatible');
  }
  const transition = block ? arrayTransition : nasTransition;
  let state = block ? arrayBaseline() : nasBaseline();
  const frames = [{phase: 'BASELINE', metrics: measurements(block, key, state)}];
  function step(operation) {
    const next = transition(state, key, operation);
    state = next.data;
    frames.push({phase: next.phase, metrics: measurements(block, key, state)});
    return next.phase;
  }
  if (step('fault') !== 'DEGRADED') throw Error('Dégradation absente');
  if (step('restore') === 'CATCHING_UP') step('converge');
  if (frames.at(-1).phase !== 'RESTORED') throw Error('Reprise incomplète');
  return frames;
}
