# AIOps V3 Enterprise GAMMA — audit, performances et plan de démonstration LAB

**28 décembre 2026 · [PR #1194](https://github.com/alimtalbi-ata/aiops/pull/1194) · révision examinée `8e29ffe0884706dd0800c9eda6c1e87edd948616`**

**Décision proposée** — Conserver le socle Enterprise et rendre la démonstration reproductible en deux parcours. Le premier explique une cascade sur une topologie modélisée. Le second présente une dégradation observable dans NovaShop et sa vérification indépendante. Priorité au contrat de découverte et à la corrélation avant toute extension du sélecteur GAMMA.

**LAB uniquement · PROD DENY · L4 HOLD · CENTRAL inchangée · aucun merge ni déploiement.** Le présent document planifie les travaux. Aucune nouvelle capacité d'exécution ou autorisation n'en découle.

## 1. Périmètre et état des preuves

Inventaire et recherche transversale dans les 930 fichiers de la branche, dont 598 sous `v3-spike/`, 81 sous `app/`, 83 sous `docs/` et 73 workflows. Comparaison par empreintes avec l'arbre main `af660332c6e5909ab178efed67da65dc06989623` (914 fichiers communs, 25 de contenu différent et 16 supplémentaires sur la branche). Lecture ciblée des contrats, générateurs, consommateurs, tests et campagnes. Les branches historiques, services externes et matériels constructeurs ne sont pas qualifiés par cette revue.

| Vérification | Résultat et portée |
|---|---|
| GitHub Actions au SHA examiné | 11 exécutions réussies dont [persistance Datacenter](https://github.com/alimtalbi-ata/aiops/actions/runs/52299830413), [contrat OCI](https://github.com/alimtalbi-ata/aiops/actions/runs/52299830418), [NovaShop LAB](https://github.com/alimtalbi-ata/aiops/actions/runs/52299830410) et [sélection du run GAMMA](https://github.com/alimtalbi-ata/aiops/actions/runs/52299830434). Ces résultats restent attachés au SHA examiné. |
| Suite locale Enterprise, Python 3.12 | **86 réussites sur 87**. Échec de [test_projection](../../v3-spike/vertical/test_enterprise_discovery_http.py#L30). GET local /api/v1/enterprise-discovery renvoie HTTP 200 et 78 types distincts. Le test exige 64. Les liens historiques restent au nombre de 16 et les campagnes V2/V3 ont 16 et 27 liens. |
| Génération E14 locale | 100 graines par profil, chaque plan recalculé deux fois à l'identique. 16 identifiants sans profil, 24 avec DATACENTER_MIX_V1, 40 avec ENTERPRISE_MIX_V1. Union des sources de scénarios Enterprise : 59 identifiants distincts. |
| Topologie locale | 64 nœuds et 115 relations dans le graphe complet. Le banc de capacité actuel utilise le sous-ensemble 52/90. |
| Reste à vérifier | Chromium local, extension à 59, reprise après interruption du profil étendu, performances bout en bout, qualité du diagnostic IA, connecteurs constructeurs et scénarios physiques. Aucun de ces résultats ne se déduit des tests de génération. |

Le [workflow DNS isolé](../../.github/workflows/v3-dns-adapter-isolated-qa.yml) référence le test HTTP mais filtre ses branches. Les onze exécutions vertes de cette PR ne couvrent donc pas l'ensemble de la suite locale. Le [registre historique des capacités](../../v3-spike/qa/runs/2026-11-30-consolidated-capability-gates.csv) reste utile pour les lacunes par étape. Il faut le rapprocher des preuves datées par SHA avant de promouvoir un statut.

## 2. Composants à reprendre

Le [README racine](../../README.md) décrit le kit ACME 2.0. Pour GAMMA, partir du [contrat Enterprise / DEMO](../../v3-spike/kit/release-lab/DEMO-ADDON.md). Conserver le parcours ACME comme témoin de non-régression. Relier les deux par des identifiants de run et des contrats de lecture explicites.

| Fonction | Sources à réutiliser | Décision et contrôle |
|---|---|---|
| Inventaire CMDB et Twin | [enterprise_seed](../../v3-spike/vertical/enterprise_seed.py), [Graph](../../v3-spike/vertical/enterprise_context.py), [publication CMDB](../../v3-spike/kit/poc-expanded-cmdb-smoke.py) | Versionner le graphe avec le run. Réutiliser les index avant/arrière. Comparer les résultats à un balayage des arêtes. Exclure les chemins intersites sans relation explicite. |
| Erreurs, logs, événements, bruit | [E10](../../v3-spike/vertical/enterprise_scenarios.py), [activité](../../v3-spike/vertical/enterprise_activity.py), [horloge](../../v3-spike/vertical/enterprise_clock.py), [plan E14](../../v3-spike/vertical/enterprise_parametric.py) | Garder les signaux guidés de référence et le flux nominal. Séparer le plan privé des observations publiques. Tester doublon, retard, absence de mesure et chevauchement de deux pannes. |
| Ingestion et persistance | [ingestion_store](../../v3-spike/vertical/ingestion_store.py), [Core](../../app/core/main.py), [idempotence](../../db/migrations/008_event_idempotency.sql), [Evidence](../../app/evidence/main.py) | La publication synthétique peut être partielle. Rejouer après coupure entre deux écritures et relire chaque empreinte. Refuser un second incident pour le même événement. |
| Corrélation et RCA | [observations](../../v3-spike/vertical/enterprise_observation_correlation.py), [correspondances](../../v3-spike/vertical/enterprise_scenario_crosswalk.py), [sondes HTTP](../../v3-spike/vertical/measured_rca.py) | Distinguer symptôme, racine candidate et confirmation indépendante. Ne jamais donner au diagnostic le scénario attendu, la graine ou le rétablissement prévu. |
| IA et connaissance | [recherche hybride](../../v3-spike/vertical/enterprise_hybrid.py), [journal IA](../../v3-spike/vertical/ai_invocation_ledger.py), [télémétrie GAMMA](../../v3-spike/vertical/gamma_ai_telemetry.py) | Comparer diagnostic déterministe seul et enrichi, sur les mêmes observations. Filtrer les documents par périmètre et date. Mesurer abstentions, réponses sans preuve et coût. Conserver la lecture sans IA en cas de délai dépassé. |
| Décision et vérification | [Policy](../../app/policy/lab_authority.py), [Worker](../../app/worker/v3_boundary.py), [vérification](../../v3-spike/vertical/recovery_verify.py) | Aucune action depuis une simulation. Exiger une mesure indépendante récente et de même périmètre pour toute affirmation de retour au nominal. Une réception Worker seule ne clôture rien. |
| Expérience opérateur | [GAMMA](../../v3-spike/vertical/operator.html), [contrôle Chromium](../../v3-spike/vertical/check_operator_browser.cjs), [portail historique](../../app/portal/acme_impact_read_model.py) | Garder un seul calcul d'impact côté graphe. Relier signal, relation typée, preuve et chronologie. Effacer l'état précédent à chaque changement de run. |
| Distribution | [modules OCI](../../v3-spike/kit/release-lab/demo_addon.py), [runtime LAB](../../v3-spike/kit/release-lab/demo_addon_runtime.py) | Socle persistant dans Enterprise. DEMO contient scénarios, configurations, seeds et références versionnées aux images standard ou paquets APT. Conserver les contrôles d'intégrité et le transport hors ligne existants. |

## 3. Pourquoi les 59 scénarios ne passent pas tous dans E14

Les **78 types de découverte**, les **59 scénarios Enterprise** et les **10 définitions NovaShop** ont des unités de comptage différentes. Ne pas les additionner. E14 V1 assemble 16 E10, 8 Datacenter historiques et 16 V2. Les 19 entrées suivantes existent dans le [catalogue Datacenter](../../v3-spike/vertical/enterprise_datacenter_scenarios.py), hors tirage V1. Pour chacune, la racine figure dans OBSERVATION_ROOTS mais le nom de métrique manque dans METRICS. Les valeurs sont des exemples synthétiques du catalogue, jamais des seuils de production.

| Scénario guidé | Ressource | Métrique manquante | Nominal → dégradé |
|---|---|---|---|
| UPS_BATTERY_DEGRADED | UPS-PAR | battery_health | 100 → 25 percent |
| UPS_ON_BATTERY | UPS-PAR | input_power_available | 1 → 0 binary |
| PDU_OUTLET_FAILURE | PDU-PAR | outlet_power_watts | 310 → 0 watts |
| PSU_REDUNDANCY_LOSS | PSU-PAR | healthy_power_supplies | 2 → 1 count |
| SITE_POWER_LOSS | SITEPOWER-PAR | site_power_available | 1 → 0 binary |
| COOLING_FAILURE | COOLING-PAR | rack_temperature_celsius | 24 → 39 celsius |
| SAN_LATENCY | SANVOL-PAR | io_latency_ms | 2 → 125 ms |
| SAN_CAPACITY | SANVOL-PAR | free_bytes | 2147483648 → 0 bytes |
| SAN_CONTROLLER_DOWN | SANCTRL-PAR | health_status | 1 → 0 binary |
| SAN_REPLICATION_LAG | SANVOL-PAR | replication_lag_seconds | 10 → 900 seconds |
| SAN_FABRIC_FAULT | SANFABRIC-PAR | fc_link_errors | 0 → 128 count |
| NAS_PROTOCOL_UNAVAILABLE | NAS-LYO | client_probe_ok | 1 → 0 binary |
| NAS_NODE_FAILURE | NASNODE-LYO | node_health | 1 → 0 binary |
| NAS_LATENCY | NAS-LYO | protocol_latency_ms | 4 → 250 ms |
| NAS_SNAPSHOT_FAILURE | NASVOL-LYO | snapshot_job_state | 1 → 0 binary |
| OBJECT_API_ERRORS | OBJENDPOINT-LYO | http_5xx_rate | 0 → 30 percent |
| OBJECT_REDUNDANCY_LOSS | OBJPOOL-LYO | replica_health | 1 → 0 binary |
| OBJECT_REPLICATION_LAG | OBJBUCKET-LYO | replication_lag_seconds | 5 → 600 seconds |
| OBJECT_AUTH_FAILURE | OBJENDPOINT-LYO | http_403_rate | 0 → 80 percent |

**Point de conception** — 19 scénarios pour 18 noms. Autoriser explicitement `replication_lag_seconds` pour `san_volume` et `object_bucket` en secondes. Refuser les autres types. Éviter la confusion avec `replication_lag_s` déjà associée à la base de données. Distinguer perte de redondance et arrêt total, réserve batterie et alimentation effective, erreur 403 et indisponibilité 5xx.

## 4. Mesures et protocole de performance

Une passe locale par taille du [banc de corrélation](../../v3-spike/vertical/poc_partition_capacity.py), pendant la suite Enterprise. Exécution séquentielle en mémoire, avec 24 séries par partition. Le débit inclut les doublons reçus. Le p95 porte sur les durées des partitions. Le jeu de dix partitions donne un p95 égal au maximum.

| Profil | Partitions | Reçues / uniques | Observations reçues/s | p95 par partition |
|---|---:|---:|---:|---:|
| ENTERPRISE | 10 | 540 / 300 | 2 762 | 26,16 ms |
| LARGE | 50 | 2 700 / 1 500 | 3 031 | 22,68 ms |
| GLOBAL | 200 | 10 800 / 6 000 | 3 143 | 25,49 ms |

Ces mesures excluent l'ingestion Core persistée, le réseau, l'inférence, le rendu et l'isolation réelle des clients. Elles servent à dimensionner le prochain essai. Aucune conclusion de capacité de production.

### Reproduire sur la révision examinée

Depuis la racine d'une copie LAB, exécuter la suite puis les deux mesures séparément. Le premier bloc reproduit l'échec connu.

```bash
cd v3-spike/vertical
python3 -m unittest discover -p 'test_enterprise*.py'
```

```bash
python3 - <<'PY'
from enterprise_parametric import plan
from enterprise_scenarios import CATALOG
from enterprise_catalog_v2 import SCENARIOS as v2
from enterprise_datacenter_scenarios import SCENARIOS as dc
from poc_partition_capacity import run
from hashlib import sha256
import json
ids = {r[0] for r in [*CATALOG, *v2, *dc]}
for profile in (None, "DATACENTER_MIX_V1", "ENTERPRISE_MIX_V1"):
    seen, h = set(), sha256()
    for seed in range(100):
        cfg = dict(seed=seed, horizon=120, frequency_pct=100,
                   min_duration=1, max_duration=5, max_users=5)
        if profile:
            cfg["catalog_profile"] = profile
        rows = plan(cfg)
        assert rows == plan(cfg)
        h.update(json.dumps(rows, sort_keys=True).encode())
        seen.update(r["scenario_id"] for r in rows)
    print(profile, len(seen), h.hexdigest(), sorted(ids - seen))
for profile in ("ENTERPRISE", "LARGE", "GLOBAL"):
    report = run(profile)
    print(profile, report["performance"], report["totals"])
PY
```

Empreinte témoin ENTERPRISE_MIX_V1 pour ce protocole : `4300b4078f7214252db5ac62e205713981e84f184deeaca4e0a18bfaa48fdf3c`.

## 5. Plan de livraison proposé

| Priorité et ordre | Travail | Critère de sortie à produire |
|---|---|---|
| P0.1 · contrat HTTP | Rapprocher l'inventaire des types canoniques et les 14 ajouts. Remplacer le seul compteur figé par comparaison à un inventaire versionné indépendant, unicité et contrôles négatifs. Inclure la suite Enterprise sur les PR GAMMA. | 87 tests historiques verts plus nouveaux tests. Refus d'origine étrangère, aucune promotion implicite des types planifiés, aucune autorisation de production. |
| P0.2 · moteur | Étendre les couples métrique/type, unités, bornes, sens de dégradation et revue des échantillons. Garder la gestion séparée des séries historiques non prises en charge. | Pour chacun des 19 cas, valeurs nominale, dégradée, contradictoire, absente et unité invalide. Vérifier les deux types de réplication et le rejet d'un troisième. |
| P0.3 · génération après P0.2 | Ajouter ENTERPRISE_MIX_V2 sur option dans plan, API, sélecteur et manifeste DEMO. Réutiliser les 59 modules sources. Ne pas affecter arbitrairement un utilisateur ou une application aux racines techniques. | Couverture déterministe de 59 identifiants par fixtures exhaustives, puis campagne multigraines. Empreintes des profils antérieurs inchangées. Reprise d'horloge identique et aucune donnée privée dans les observations. |
| P1.1 · démonstration après P0 | Exécuter les deux parcours ci-dessous. Conserver un jeu de preuves par run, scénario et SHA. | Chromium vérifie chronologie, chemins typés, absence d'impact injustifié, lien vers Evidence et isolation entre runs. Documenter séparément les échecs. |
| P1.2 · capacité | Conserver le banc 52/90 et créer une variante 64/115. Mesurer séparément génération, ingestion, persistance, corrélation, IA et rendu sous charge nominale puis rafale. | Machine et limites fixes, une chauffe et dix répétitions par profil. Archiver p50/p95/p99, débit unique, CPU, RSS, retards de file et erreurs. Objectifs proposés à confirmer : zéro perte après rejeu, aucun double incident et alerte si p95 augmente de plus de 10 % à charge égale. |
| P1.3 · OCI | Comparer deux manifestes dont un seul scénario a changé puis un seed partagé. Installer uniquement dans un LAB jetable autorisé lors d'une campagne séparée. | Comparer les digests, vérifier la fermeture des dépendances et la reprise de la version précédente. Aucun changement du socle pour une modification de scénario isolée. |
| P2 · qualité IA | Évaluer les mêmes cas en aveugle avec et sans enrichissement, en séparant données d'apprentissage et d'évaluation. | Publier précision top-1 et top-3, faux positifs sur activité nominale, abstentions, références valides et latence par classe. Maintenir le refus en cas de preuve insuffisante. |

## 6. Démonstration opérateur à préparer

**Parcours A — alimentation de Paris, modélisé.** Ouvrir un run nominal. Sélectionner SITE_POWER_LOSS dans la campagne guidée. Suivre les dépendances APP-PAY → ESXI-PAR → PSU-PAR → PDU-PAR → UPS-PAR → SITEPOWER-PAR. Remonter en sens inverse pour montrer l'exposition potentielle. Comparer à UPS_ON_BATTERY avec sortie maintenue. L'interface doit laisser APP-HR hors périmètre et ne pas annoncer un arrêt de Payments sans mesure de service. Conserver graphe, signaux horodatés, hypothèses concurrentes et capture du chemin.

**Parcours B — NovaShop, mesuré en LAB.** Partir d'une preuve de lecture média nominale. Comparer la latence S3 avec média toujours lisible à une indisponibilité S3. Montrer durées, statuts HTTP, état des autres dépendances et preuve de retour par une nouvelle lecture indépendante. Utiliser la hausse de trafic avec dépendances saines comme témoin négatif. En cas de simple rejeu, afficher la date du run source et la mention « rejeu ». Ne jamais présenter le rejeu comme une mesure en direct.

**Contrôle final Chromium.** Basculer de A vers B puis recharger. Vérifier les identifiants dans la vue, les liens de preuves et les requêtes. Simuler une preuve manquante et vérifier que la cause reste indéterminée. Archiver pour chaque étape SHA, profil, run, identifiant d'événement, ressource, temps UTC, classe de preuve, empreinte, résultat attendu, résultat obtenu et lien de capture. Une étape sans artefact reste à valider.

[Consulter la matrice détaillée des scénarios](https://chatgpt.com/space/page_519baf170dec8191ad902859714f2dbc) selon les droits de l'espace.
