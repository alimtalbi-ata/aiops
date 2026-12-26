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

// Keep numeric comparisons independent of the localized metric strings.
function indicator(block, key, state) {
  const x = block ? arraySignals(state) : nasView(state);
  const age = block ? x.snapshot_age_seconds : x.snapshot_last_success_age_seconds;
  const lag = (seconds, target) => ({
    label: 'Retard', value: seconds, display: seconds + ' s',
    limit: target, detail: 'Objectif RPO · ' + target + ' s'
  });
  switch (key) {
    case 'capacity':
      return {label:'Espace libre', value:x.pool_free_bytes, display:gib(x.pool_free_bytes),
              limit:x.pool_min_free_bytes, detail:'Seuil minimum · ' + gib(x.pool_min_free_bytes)};
    case 'quota-exhaustion':
      return {label:'Quota libre', value:x.quota_free_bytes, display:gib(x.quota_free_bytes),
              limit:x.quota_limit_bytes, detail:'Quota total · ' + gib(x.quota_limit_bytes)};
    case 'path-loss':
      return {label:'Chemins actifs', value:x.active_paths, display:x.active_paths + ' / 2', limit:2,
              detail:Object.entries(state.paths).map(([id,up])=>id + (up?' actif':' coupé')).join(' · ')};
    case 'nfs-unavailable':
    case 'smb-unavailable': {
      const nfs = key === 'nfs-unavailable', up = nfs ? x.nfs_available : x.smb_available;
      return {label:nfs?'Accès NFS':'Accès SMB', value:Number(up), display:available(up), limit:1,
              detail:(nfs?'SMB':'NFS') + ' · ' + available(nfs ? x.smb_available : x.nfs_available)};
    }
    case 'snapshot-failure':
      return {label:'Âge du dernier succès', value:age, display:seconds(age), limit:0,
              detail:'Instantané · ' + ((block ? x.snapshot_ok : x.snapshot_status === 'READY')?'Prêt':'Échec')};
    case 'snapshot-copy-lag':
      return lag(x.snapshot_copy_lag_seconds, state.copy.rpo_seconds);
    case 'replication-link':
    case 'replication-lag':
      return lag(x.replication_lag_seconds, x.replication_rpo_seconds);
    default: throw Error('Indicateur absent');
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
  const capture = phase => ({phase, metrics: measurements(block, key, state), indicator: indicator(block, key, state)});
  const frames = [capture('BASELINE')];
  function step(operation) {
    const next = transition(state, key, operation);
    state = next.data;
    frames.push(capture(next.phase));
    return next.phase;
  }
  if (step('fault') !== 'DEGRADED') throw Error('Dégradation absente');
  if (step('restore') === 'CATCHING_UP') step('converge');
  if (frames.at(-1).phase !== 'RESTORED') throw Error('Reprise incomplète');
  return frames;
}
