# Cahier de recette AIOPS V3 — Enterprise LAB

**Responsable : QA D (qualification indépendante), CENTRAL (acceptation), A/B/C (preuves de leurs lots).** Périmètre : POC L4, données synthétiques, aucune autorisation de production. Dernier état vérifié : 29 novembre 2026, source produit `1c5bf3a8a2d70c2d2c76a2c2eb36c7b8c8aae490`. Le SHA de la documentation n'est pas le SHA testé.

## Navigation

- [Campagne réelle de référence — 2026-11-29-1c5bf3a8](runs/2026-11-29-1c5bf3a8.md)
- [KPI par épisode — CSV](runs/2026-11-29-1c5bf3a8-kpi.csv)
- [Matrice des 32 scénarios métier — CSV](scenario-matrix.csv)
- [Preuves CI immuables par SHA](https://github.com/alimtalbi-ata/aiops/actions/runs/46295499545/artifacts/15323898082)
- [Registre projet #845](https://github.com/alimtalbi-ata/aiops/issues/845)

## Règles d'acceptation et de saisie

- Identifiant stable de test et version, objectif, préconditions, assets/CI et relations, criticité attendue, données et méthode d'injection, étapes, résultat attendu, résultat observé, statut PASS/FAIL/BLOCKED/NOT_RUN/SKIPPED, classe de preuve, SHA testé, CI/job/artifact, Run/incident/Evidence, diagnostic/plan/Policy/Worker/Verify/Learn, dates UTC, défaut et propriétaire.
- Un scénario négatif est PASS si son refus, abstention ou NOT_RECOVERED est conforme. Ne jamais agréger succès de recette et succès de remédiation sans dénominateur.
- MODEL_GENERATED = modèle, MEASURED_LAB = requêtes sur cible jetable réelle, MEASURED_LAB_HITL = parcours avec décisions humaines simulées par la recette. Une fixture ne démontre ni l'impact réel en production ni un RCA causal.
- N/M = non mesuré ou non vérifié; N/A = non applicable. Aucune valeur estimée présentée comme résultat. Pas d'assertion de 100 % de précision IA, d'indépendance des modèles ou de SLA production.
- Ne pas remplacer les anciens résultats : nouveau fichier runs/<date>-<sha8>.md et CSV (ou JSON) pour chaque campagne. Référencer les échecs et les nouvelles exécutions. Ne pas promouvoir sans SHA exact et preuves indépendantes.
- D vérifie l'archive et le lien de provenance; A joint captures Playwright desktop 1440×1000 et 1920×1080; B documente diagnostic, RAG, modèle et métriques; C fournit runtime, images digest-pinned, restauration et logs. CENTRAL valide couverture et risques.

## Catalogue KPI (obligatoire par campagne; N/M explicite)

| Domaine | KPI / unité | Définition / critère |
|---|---|---|
| Collecte | requêtes, signaux reçus/uniques, taux doublons, pertes, débit signaux/s, délai ingestion p50/p95/p99 | received-unique = doublons; pertes sur source attestée; mesurer timestamps d'émission et persistance; pas déduire d'un compteur isolé |
| Détection | fenêtres, taille échantillon, nominal/dégradé, MTTD s, précision/rappel, faux positifs/négatifs | MTTD = détection - début de panne instrumenté; proxy premier échantillon dégradé → détection identifié séparément; confusion sur cas étiquetés positifs/négatifs |
| Corrélation | groupes, incidents créés, doublons, liens justifiés, précision/rappel de regroupement | comparer à vérité de référence, non à hypothèse IA |
| CMDB | nœuds, types, liens, couverture CI, fraîcheur, relations invalides/orphelines, impacts potentiels | contrôler graphe canonique et scope; exposition ≠ panne observée |
| IA | modèles/digests, prompt version, invocations, latence p50/p95/p99, TTFT, tokens entrée/sortie/total, retry, coût, verdicts analyst/critic, abstention, désaccord, références RAG, couverture Evidence | valeurs fournisseur identifiées; exactitude et grounding sur corpus annoté; absence de confiance ≠ 0; aucune cause confirmée sans preuve |
| Policy | propositions, admissions, refus, HITL, temps décision, TTL, replay/rejet, changement scope | exécution autorisée dans LAB préautorisé seulement; DENY production, contrôles négatifs |
| Worker | soumissions, activités, succès/échec, retries, temps queue/exécution, workflows dupliqués | une seule tentative pour E17; receipt/historique exact; simulation locale distincte de production |
| Verify | nominal/incident/après (ms ou unité du scénario), amélioration %, tolérance, RECOVERED/NOT_RECOVERED, délai de récupération | latence médiane de 5 requêtes; E17 recovery <= 1.5× baseline; taux de récupération = RECOVERED / tentatives mesurées; distinguer test négatif |
| MTTR | s et distribution | temps récupération observée - onset instrumenté; si onset non publié, mesurer proxy depuis détection, jamais présenter comme MTTR global |
| Learn | cas admissibles/persistés, références, relecture, réutilisation RAG, idempotence | cas mesuré distinct des Evidence; aucune autorisation; tests de rappel/retrieval séparés |
| GAMMA | parcours, commandes, captures, erreurs JS, latence UI p95, couverture desktop | screenshots liés à SHA/Run, zéro POST en lecture seule; pas de capture mobile obligatoire |
| Runtime | disponibilité service, CPU/RAM/disque, débit, saturation, temps démarrage, versions/digests, CVE | mesures observées et environnement; images GA compatibles verrouillées; pas de benchmark implicite |
| Résilience | redémarrage, intégrité, RPO/RTO, restauration isolée, atomicité multistore | documenter limites et preuves par store; pas d'atomicité revendiquée sans test |
| Sécurité | refus auth, replay, scope, contrôle token, accès tenant, exécution hôte, autorisation prod | refus attendus, zéro action hôte/production; ACL non qualifiée si absente |
| Qualité | workflows, jobs, tests unitaires/intégrés, PASS/FAIL/SKIPPED, couverture code, défauts ouverts | dénominateurs explicites; ne pas assimiler jobs ignorés à PASS |
| Métier | disponibilité/SLO, utilisateurs/services impactés, MTTD/MTTR, taux remédiation auto, taux escalade, coût d'incident | données production non disponibles en LAB; exposition topologique uniquement |

## Matrice et plan de qualification

La matrice contient 16 scénarios E10 modélisés dont la suite de test est verte, et 16 scénarios V2 de préparation non exécutés. Le parcours E17 HTTP mesuré est traité séparément. 32 scénarios ne signifient pas 32 remédiations disponibles. Pour toute nouvelle résolution : injecter panne sur fixture isolée, mesurer avant/pendant, prouver le scope via CMDB, obtenir plan et décision Policy, exécuter au plus une fois, mesurer après sur probe indépendant, vérifier redémarrage/replay et Learn, produire screenshots et KPI.

| Priorité | Test à ajouter | Attendu |
|---|---|---|
| P0 | AUTO-NEG-01 : absence/contradiction Evidence | ESCALATED, zéro admission et Worker |
| P0 | AUTO-NEG-02 : modèle indisponible | abstention, zéro Worker |
| P0 | AUTO-NEG-03 : admission expirée/foreign/replay | refus, zéro nouvelle action |
| P0 | AUTO-NEG-04 : échec après action autonome | NOT_RECOVERED, escalade, aucune seconde tentative |
| P0 | AUTO-CONT-01 : service permanent multi-épisodes | incidents détectés sans relance manuelle du moteur; état durable |
| P0 | GAMMA-AUTO-01 : parcours Chromium autonome | 16 PNG, 2 Run, 2 résolutions, zéro POST; lecture après action distinguée du live |
| P1 | DNS, cache, broker, DB, stockage, conteneur | actions LAB implémentées et Verify mesuré, pas seulement catalogue |
| P1 | CMDB-V2 | seed réel, persistance, types/relations, scopes et rejet de liens incompatibles |
| P1 | PERF-01 : montée en charge | publier latences p50/p95/p99, débit, CPU/RAM, erreurs, seuils à convenir |
| P1 | RAG-LEARN-01 | cas antérieur correctement récupéré, ne devient pas Evidence |
| P1 | RESTORE-01 / SEC-01 | RTO/RPO mesurés, restauration et isolation, tests négatifs indépendants |

Aucun objectif chiffré de SLA production n'est approuvé. Les cibles de capacité doivent être fixées puis mesurées avant qualification. Le cahier ne remplace pas le registre des défauts ni les artefacts d'origine.

## Vérification automatique du cahier

Télécharger l'archive CI d'origine puis exécuter depuis la racine du dépôt :

```sh
python3 v3-spike/qa/verify_campaign.py archive.zip v3-spike/qa/runs/2026-11-29-1c5bf3a8-kpi.csv --sha256 ca3b96ec3631579b7772825e63aa9d7b4c9046599ee097fa3a52882ce25471d3 --source-sha 1c5bf3a8a2d70c2d2c76a2c2eb36c7b8c8aae490
```

Le contrôle ne lance aucun service, ne modifie aucun fichier et compare les quatre épisodes, métriques, identités, états et reçus avec les JSON d'origine. Une incohérence provoque un code de sortie non nul. Il vérifie la cohérence documentaire, pas une nouvelle exécution ni l'acceptation QA indépendante. Le script ne télécharge pas d'archive et ne publie aucun secret.

## CMDB-V2 : recette réelle en préparation

Critères (pas encore résultats) : 46 CI, 78 relations, 16 Runs et 64 Evidence distinctes, catalogue HTTP validé, publication et relecture après recréation des services, latence de publication/relecture par scénario, aucune action Worker. Archive `expanded-cmdb` avec `publish.json` et `readback.json`. Conserver les statuts NOT_RUN jusqu'à CI exacte; les valeurs du scénario sont modélisées, pas des mesures de panne ou de récupération.

- [Recette DNS composant mesurée — 69ada0bf](runs/2026-11-29-69ada0bf-dns.md) : résultats positifs et négatifs, distincts des scénarios modélisés et des futures résolutions autonomes.

- [Recette CMDB Enterprise V2 — résultats mesurés](runs/2026-11-29-69ada0bf-cmdb.md) et [CSV 16 scénarios](runs/2026-11-29-69ada0bf-cmdb-kpi.csv) : persistance et relecture réelle PASS, pas remédiation. Le SHA de checkout est le merge de test GitHub, documenté avec head/base. Cette campagne remplace le statut NOT_RUN V2 dans la matrice, sans effacer l'historique.

## Parcours GAMMA desktop

Le test de navigation rapide utilise le vrai HTML GAMMA avec un dossier synthétique côté navigateur, sans service ni action :
`python3 v3-spike/qa/test_capacity_learn_navigation_browser.py -v` après installation de Playwright et Chromium.

La recette complète continue de vérifier les reçus sur GAMMA démarré, côté source ou OCI. Les étapes doivent être atteintes via les commandes visibles du parcours ; aucun clic forcé. Un PASS de navigation à 1920×1080 ne qualifie ni l’import OCI, ni le démarrage Enterprise, ni le rejeu NovaShop. Pour chacun, consigner le SHA exact, le run GitHub Actions et le périmètre réellement exécuté.
