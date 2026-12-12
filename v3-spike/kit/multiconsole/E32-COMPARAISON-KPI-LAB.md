# E32 : même kit, deux issues opposées

Deux exécutions isolées sur le kit signé `d482ff8405a3acca208f6e854a6483528a4c061a`. Elles ne partagent ni Run ni récepteur. Ce comparatif ne valide pas une installation intégrée.

| Mesure ou verdict | Reprise vérifiée | Service toujours indisponible |
|---|---|---|
| Run | `RUN-10FC10153DBCABAA` | `RUN-94158055D713B6A4` |
| Sondes réussies / tentées : avant · panne · après | **5/5 · 0/5 · 5/5** | **5/5 · 0/5 · 0/5** |
| Temporal | Completed · 1 tentative · 11 événements | Completed · 1 tentative · 11 événements |
| Verify / état Core et PostgreSQL | RECOVERED / RESOLVED v4 | NOT_RECOVERED / BLOCKED v4 |
| Présentation des mesures | Trois phases sans fenêtres exposées dans l’archive | Trois fenêtres horodatées et non superposées ; pas de série continue |
| Original CI et capture native du même Run | [48998267466 · 16627571111](https://github.com/alimtalbi-ata/aiops/actions/runs/48998267466/artifacts/16627571111) | [49002041790 · 16628408685](https://github.com/alimtalbi-ata/aiops/actions/runs/49002041790/artifacts/16628408685) |

## Performance IA mesurée sur le cas bloqué

| Rôle | Temps par appel LAB | Tokens entrée + sortie | Appels / nouvelles tentatives |
|---|---:|---:|---:|
| Analyste · Qwen 2.5 0.5B Instruct | 2,907 s | 226 + 40 = 266 | 1 / 0 |
| Critique · Qwen 2.5 7B Instruct | 44,462 s | 286 + 39 = 325 | 1 / 0 |

Mesures d’une seule exécution, déclarées par le fournisseur ; identité du fournisseur non attestée. Ces temps ne sont ni des percentiles, ni une durée de reprise. Le type `CACHE_CONNECTION_FAILURE` caractérise l’incident ; les reçus de présentation ne détaillent pas le volume par code d’erreur. Afficher « codes détaillés non disponibles » plutôt que déduire un code des cinq sondes échouées. Le résultat `OBSERVATION_SUPPORTED` n’établit pas à lui seul une cause racine.

### Consigne de présentation

Afficher d’abord les deux lignes de sondes avec le dénominateur, puis l’état métier. Montrer les deux captures natives avec le même badge **Completed** et les identifiants visibles. L’intérêt est le contraste avec le verdict Verify : la fin du workflow ne ferme pas la panne. La capture n’est ni la preuve d’une transaction de paiement, ni une courbe d’incident Grafana.

Contre-contrôle de l’original négatif : 284749 octets, SHA-256 `94a078b6beb4ab0e5d37950aa25b21da3f3d2952de5eec947462d5014c15e93b`, 20 CRC ; mêmes Run, candidat, historique et empreinte PNG dans les reçus, PostgreSQL lu en lecture seule. Pas de nouvelle exécution pour ce document.
