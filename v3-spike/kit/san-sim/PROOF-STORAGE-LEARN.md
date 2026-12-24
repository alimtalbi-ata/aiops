# Preuves — Storage Learn (boucle Worker -> Learn)

## Contexte
Mission B-001 : premier maillon fonctionnel manquant dans la boucle
`Analyst → Critic → Policy → Temporal Worker → Verify → Learn` pour les
scénarios de stockage. Le maillon **Learn** (persistance d'un enregistrement
d'apprentissage après chaque `play()`) a été ajouté à `storage_play.py` via
`persist_learn()` et validé par `test_storage_loop.py`.

## Fichiers modifiés / créés

| Fichier | Action | Rôle |
|---|---|---|
| `v3-spike/kit/san-sim/storage_play.py` | modifié | `play()` accepte `learn_store` et appelle `persist_learn()` (succès + interruption) |
| `v3-spike/kit/san-sim/test_storage_loop.py` | créé | Tests de la boucle Learn : 42 RUN IDs, TemporaryDirectory, coexistence, scénario inconnu, panne de persistance |
| `v3-spike/kit/san-sim/storage_learn.py` | déja commit (a2d984953a) | `learn_from_play()`, `read_learn()`, `LEARN_DIR` |

## Corrections apportées aux helpers de test

1. `INSTANCE` : `"...55555555"` (10 hex) → `"...5555555555"` (12 hex) pour correspondre au regex UUID de `view_identity()`. Sans cette correction, les 42 scénarios échouent avec `ValueError: controller identity mismatch` à l'étape `create`.
2. `response_for()` accepte désormais `run_id` pour que `view_identity(doc.get("run_id") == run)` passe.
3. `signals()` inclut `replication_within_rpo` (requis par `check_symptom` pour les scénarios NAS `CATCHUP` : `replication-link`, `replication-lag`).

## Résultat des tests

```
Ran 37 tests (test_storage_loop, test_storage_learn, test_storage_play,
             test_storage_image_identity, test_multivendor_catalog,
             test_serve_storage_catalog, test_storage_ingestion_adapter,
             test_gamma_storage_catalog)
OK
```

Les 4 tests de `test_storage_loop` passent :
- `test_all_42_scenarios_persist_distinct_learn_records` : 42 RUN IDs distincts, 42 records Learn persistés et lus directement depuis le magasin de `play()` (pas de second appel à `learn_from_play()`), coexistence vérifiée (42 fichiers `.json` simultanés).
- `test_loop_persists_interrupted_play_without_retry` : `CalledProcessError` → `complete=false`, cause renseignée, 1 seul appel runner (pas de retry).
- `test_unknown_scenario_refused_by_play` : `play()` refuse le scénario inconnu avec `ValueError` avant toute persistance.
- `test_learn_persistence_failure_preserves_receipt_and_cause` : panne de persistance Learn (`OSError`) propagée, cause initiale (`CalledProcessError` sur `create`) non masquée.

## Test de mutation (suppression de persist_learn)

`persist_learn()` rendue temporairement no-op dans `storage_play.py` :
- `test_all_42_scenarios_persist_distinct_learn_records` échoue : `0 != 42` records coexistants, `read_learn()` lève `ValueError: no learning record for run`.
- `test_loop_persists_interrupted_play_without_retry` échoue : `read_learn()` lève `ValueError: no learning record for run`.

Code restauré après la démonstration. Tous les tests repassent en vert.

## Périmètre
Demo/LAB uniquement. Aucune ingestion Enterprise, aucune admission d'incident canonique, aucun `production_authorized`, aucun retry, aucune fuite de stderr/arguments/secret.

## SHA de référence
Working tree sur branche `fix/pr-1158-storage-loop-learn`, commit local en attente (pas de push).
