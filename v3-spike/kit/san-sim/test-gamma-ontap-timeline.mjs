// Minimal static guard for the private GAMMA E17 timeline extension.
// The existing Chromium E17 suite covers authenticated DOM behavior separately.
import assert from 'node:assert/strict';
import fs from 'node:fs';
const source = fs.readFileSync(new URL('./gamma_observed_e17.js', import.meta.url), 'utf8');
for (const phrase of [
  'Chronologie des observations Evidence',
  'Vérifier le Run Core',
  '3 copies Evidence relues pour le Run Core',
  'Leur rattachement natif au Core et la provenance ONTAP complète restent non qualifiés',
  'readCoreMapping(run)',
  'coreButton.disabled = true',
  'requestId !== coreRequest',
  'coreButton.disabled = false',
  'mapping.published_core_status',
  'mapping.source_e17_run_id !== run',
  'mapping.source_e17_incident_id !== incident',
  'id === evidence?.[i]',
  'loadedEvidence = rows.map(r => r.evidence)',
  'mapping.source_to_core_provenance_verified !== false',
  'mapping.source_evidence_attached_to_core !== false',
  'Correspondance Core indisponible ou non vérifiée',
  'État initial',
  'Perte de redondance',
  'Retour à la redondance',
  'Incident Core non confirmé ici',
  'Diagnostic IA non exécuté',
  'Aucune remédiation exécutée',
  'new Set(rows.map(r => r.evidence)).size !== 3',
  'data.replaceChildren(grid, timeline,',
  'event.evidence_id !== r.evidence',
  'readGammaOntapEnterpriseEvidence(runId)',
  'credentials: "same-origin"',
  'redirect: "error"',
  'cache: "no-store"',
  'encodeURIComponent(runId)',
  'result.core_admitted !== false',
  'result.diagnosis_status !== "NOT_EXECUTED"'
]) assert.ok(source.includes(phrase), 'Missing read-only timeline invariant: ' + phrase);
assert.doesNotThrow(() => new Function(source));
console.log('GAMMA_ONTAP_E17_TIMELINE_STATIC_PASS');
