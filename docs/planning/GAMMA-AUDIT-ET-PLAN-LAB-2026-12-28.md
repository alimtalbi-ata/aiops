# AIOps V3 Enterprise GAMMA — audit, justesse des diagnostics et plan de démonstration LAB

**28 décembre 2026 · [PR #1194](https://github.com/alimtalbi-ata/aiops/pull/1194) · révision examinée `8e29ffe0884706dd0800c9eda6c1e87edd948616`**

**Priorité P0 — produire la réponse la plus juste à partir des informations disponibles au moment de l’incident.** Le diagnostic doit expliquer les logs, isoler la ressource et le mécanisme de panne, distinguer les conséquences et proposer la vérification qui départage les hypothèses. Les résultats des tests logiciels et le nombre de scénarios ne mesurent pas cette justesse.

**LAB uniquement · PROD DENY · L4 HOLD · CENTRAL inchangée · aucun merge ni déploiement.** Le présent document planifie les travaux. Aucune nouvelle capacité d'exécution ou autorisation n'en découle.

## Convergence Enterprise du 29 décembre 2026

Point de départ de la PR #1194 à `e995bab22f5d`. La pile UI passe par #1193 vers main. Les autres PR visent des branches d’intégration distinctes. Avant chaque reprise, comparer les fichiers et les tests au candidat, consigner le SHA de chaque source et reprendre uniquement les écarts utiles. Rejouer les validations sur le même candidat après chaque changement.

| Ordre | Travail sur l’existant | Preuve requise pour passer à la suite |
|---|---|---|
| 1 · Infrastructure LAB | Figer le BOM, les digests et les prérequis. Exécuter les trois installations propres du kit, puis relancer la configuration et redémarrer les services. | Trois journaux de succès, état persistant, services sains, aucune dérive au second passage. En cas d’échec, restaurer le dernier état vérifié et rejouer. |
| 2 · Enterprise | Comparer la maintenance granulaire #1187 et le transport delta #1192. Vérifier la reconstruction des 24 rôles et le refus d’une base obsolète. | Comparaison des empreintes avec l’installation complète, liste des seuls modules modifiés et retour arrière vérifié. |
| 3 · IA et SRE | Résoudre sur base commune le conflit de #1196 avant de retenir le secours Qwen. Rapprocher les conseils Kubernetes de #1170 du diagnostic GAMMA en lecture seule. | Simuler DGX disponible puis indisponible. Tracer modèle, preuves, conseil, abstention et refus d’action. Comparer les erreurs par domaine aux résultats de référence de la section 4. |
| 4 · UI GAMMA | Rejouer #1193 puis #1194 sous Chromium selon la section 6 avec réponse tardive, preuve absente et incident contradictoire. | Aucun mélange entre runs, dépendances traçables et aucun diagnostic affirmatif sans preuve. |
| 5 · OCI DEMO | Installer sur Enterprise validée, activer un module puis le remplacer et revenir au digest initial. Garder les applications dans les paquets ou images externes. | Enterprise inchangée, digest actif et SHA concordants dans le rapport, NovaShop vérifié de bout en bout, historique de rejeu distinct du direct. |

**Décision LAB.** Conserver ensemble SHA testé, digests Enterprise et DEMO, liens CI, captures Chromium et rapports par campagne. Les 203 + 60 + 150 cas hors ligne vérifient le câblage. Pour la qualification réelle, publier couverture, justesse conditionnelle, erreurs critiques et abstentions par campagne. Toute campagne incomplète ou régression critique reste bloquante. Aucun passage automatique en production.

## Mise à jour — Enterprise Mix V2

Dans le sélecteur Catalogue de GAMMA, choisir « Enterprise Mix V2 (59 scénarios) » sur un LAB avec graphe Datacenter complet. Le profil reste optionnel. Les constats V1 et les lacunes décrites dans l’audit initial ci-dessous correspondent au SHA historique.

* E14 peut tirer les 59 identifiants distincts des sources E10, Expanded et Datacenter. Les 19 ajouts sont techniques, sans population utilisateur ou application inventée. La couverture est cumulée sur dix graines de 0 à 9, horizon 120 et fréquence 100 %. Une seule campagne ne garantit pas les 59 cas.
* 18 nouvelles métriques couvrent ces 19 cas. Le retard de réplication en secondes est admis pour volume SAN et bucket objet. Les seuils de revue LAB restent illustratifs. Les 19 observations dégradées produisent des alertes non corroborées, les 19 nominales aucune, et leurs combinaisons au même tick 19 conflits. Les limitations des observations historiques E10 restent distinctes.
* Reproduction depuis v3-spike/vertical avec `python -m unittest discover -p 'test_enterprise*.py'`. 100 tests locaux réussis avec vérification des empreintes V1, réouverture de la première observation V2, rejet des unités et types incompatibles et contrôle du catalogue HTTP de 78 types. Test du budget HTML réussi. Vérification du sélecteur ajoutée au parcours Chromium.
* Le résultat concerne la génération et le contrôle de signaux synthétiques. La précision des causes racines, la qualification physique, les modèles IA réels et une installation OCI du nouveau profil restent à vérifier.

[Validation Chromium des pistes concurrentes sur 1a62e68a](https://github.com/alimtalbi-ata/aiops/actions/runs/52347249192).

## Évaluation à identité masquée — 59 séries Enterprise

[Résultats détaillés par scénario](../benchmarks/GAMMA-59-LAB.csv) · [Programme de rejeu](../../v3-spike/vertical/blind_enterprise_lab.py) · moteur de référence `6513d437721ae690dede7b58d7e80f08a7f50e5c`

Le moteur reçoit uniquement les observations publiques et le graphe. Le corrigé reste dans le programme de notation. Chaque scénario a un couple ressource/métrique distinct. Les valeurs sont celles des fixtures connues, ce qui facilite la tâche. Cette expérience vérifie la détection sur ces fixtures. Aucune conclusion sur la précision d’une cause racine ou la généralisation à des incidents réels.

| Épreuve | Résultat local |
|---|---|
| Anomalie isolée | 59/59 alertes sur le bon couple, dont 53 canoniques et 6 issues de la revue historique séparée sans attribution utilisateur |
| Témoin nominal | 0 alerte sur 59 |
| Bruit | 59/59 cibles retrouvées sans alerte supplémentaire avec cinq séries nominales et un doublon de la cible |
| Mesure actuelle absente | 59/59 anciennes anomalies classées sans mesure courante |
| Valeurs contradictoires | 59/59 conflits identifiés sans alerte affirmative |
| Deux anomalies au même instant | 1 711/1 711 paires non ordonnées avec exactement les deux séries attendues. Chaque ligne du CSV participe à 58 paires. Aucun lien causal attendu entre ces valeurs superposées. |
| Cause racine | Aucune établie. La vérité causale indépendante manque pour noter la RCA. |

**Sensibilité exploratoire.** À mi-chemin entre référence et panne, 32 séries sur 49 déclenchent encore une alerte, 17 restent dans la plage admise. Pour les 10 autres, le point intermédiaire arrondi coïncide avec une extrémité. Par exemple, deux chemins SAN actifs ou une baie à 31,5 °C ne déclenchent pas ces règles. Aucun de ces points intermédiaires ne possède de corrigé opérationnel. Ne pas les compter comme erreurs. Priorité suivante proposée : faire qualifier ces zones par des observations indépendantes de service, puis tester des causes distinctes partageant les mêmes symptômes.

**Reproduction** depuis v3-spike/vertical :

```bash
python3 blind_enterprise_lab.py > /tmp/gamma-59.csv
cmp /tmp/gamma-59.csv ../../docs/benchmarks/GAMMA-59-LAB.csv
python3 -m unittest discover -p 'test_enterprise*.py'
```

Deux sorties CSV locales identiques et 103 tests réussis, y compris le rejet d’étiquettes privées et d’une référence de preuve altérée. Tests hors ligne sans IA, Chromium, écriture Core ni exécution Worker.

[Validation Chromium du sélecteur V2 sur 6513d437](https://github.com/alimtalbi-ata/aiops/actions/runs/52349920901).

## Diagnostic différentiel — symptômes identiques

[32 variantes et empreintes des symptômes](../benchmarks/GAMMA-DIFFERENTIAL-LAB.csv) · [Test reproductible](../../v3-spike/vertical/test_enterprise_differential.py)

Trois symptômes fixes, sept mécanismes simulés. Le test modifie ou retire les indices de contexte. Les cas HTTP incluent un rejeu en ordre inverse. Les données ESXi proviennent du catalogue guidé, avec métadonnées de scénario nécessaires à la validation. Ce test de régression ne mesure pas l’exactitude d’une IA ni la fréquence des pannes réelles.

| Symptôme invariant | Pistes à départager | Variantes conformes après correction |
|---|---|---|
| Délai SQL | Verrous ou E/S du stockage lié par la CMDB | 12/12 |
| Médiane HTTP de 11 à 114 ms | Traitement, attente de ressource ou refus répétés de connexion | 12/12 |
| Santé ESXi dégradée | Perte de secteur ou hausse de température antérieure sur un chemin requis | 8/8 |

Sur `12b4673a`, 30/32 réponses attendues. Deux erreurs SQL provenaient de la perte des contre-indices simultanés. Un signal opposé horodaté à la seconde du délai suspend désormais la décision. Les identifiants sont disponibles dans simultaneous_counter_ids. Une observation simultanée ne remplace jamais un contrôle antérieur manquant.

Après correction, 12 orientations attendues et 20 abstentions attendues. Les orientations sont des hypothèses ou des liens candidats, sans preuve de causalité. Les 32 variantes réutilisent des fixtures et ne constituent pas 32 incidents indépendants. Exécution locale depuis v3-spike/vertical avec `python3 test_enterprise_differential.py` puis `python3 -m unittest discover -p 'test_enterprise*.py'` (105 réussites).

## Délai applicatif — six domaines à départager

[36 variantes et empreinte du symptôme](../benchmarks/GAMMA-SERVICE-DIFFERENTIAL.csv) · [Programme de rejeu](../../v3-spike/vertical/test_enterprise_service_differential.py)

Le même taux synthétique de délais dépassés (41 %) est observé sur un service partagé par Payments et CRM. La réponse de GET `/api/v1/enterprise-parametric/legacy-review?through_tick=2&lookback_ticks=4` contient désormais differential_checks. Utiliser un tick déjà matérialisé. Chaque piste regroupe la ressource, la métrique, les références des signaux, les chemins CMDB possibles et la prochaine vérification. La présence d’un chemin ne suffit pas à identifier l’application touchée.

| Signal associé au même tick | Contrôle indépendant proposé |
|---|---|
| Pertes WAN | Comparer deux chemins réseau |
| Échecs DNS | Interroger un second résolveur |
| Validité TLS restante faible | Vérifier le certificat effectivement présenté et sa chaîne. Une expiration proche ne démontre pas un échec TLS |
| Latence SAN | Comparer les files de baie et les délais hôte |
| Échecs d’authentification | Comparer avec les accès témoins du service d’identité |
| Échecs de connexion au cache | Tester la dépendance depuis le service |

12 orientations conformes (6 simples et 6 avec doublon et bruit hors périmètre), 24 abstentions attendues (absence, valeur nominale, contradiction ou échantillon ancien). Un test distinct conserve les six pistes simultanées sans inventer de cause. La campagne utilise les fonctions de revue sur des observations synthétiques. Elle ne mesure pas la justesse causale sur incidents réels. Aucun changement de l’interface Chromium pour ce lot.

Depuis v3-spike/vertical, exécuter `python3 test_enterprise_service_differential.py` puis `python3 -m unittest discover -p 'test_enterprise*.py'`. 107 tests locaux réussis.

## 1. Périmètre et état des preuves

Inventaire et recherche transversale dans les 930 fichiers de la branche, dont 598 sous `v3-spike/`, 81 sous `app/`, 83 sous `docs/` et 73 workflows. Comparaison par empreintes avec l'arbre main `af660332c6e5909ab178efed67da65dc06989623` (914 fichiers communs, 25 de contenu différent et 16 supplémentaires sur la branche). Lecture ciblée des contrats, générateurs, consommateurs, tests et campagnes. Les branches historiques, services externes et matériels constructeurs ne sont pas qualifiés par cette revue.

| Vérification | Résultat et portée |
|---|---|
| GitHub Actions au SHA examiné | 11 exécutions réussies dont [persistance Datacenter](https://github.com/alimtalbi-ata/aiops/actions/runs/52299830413), [contrat OCI](https://github.com/alimtalbi-ata/aiops/actions/runs/52299830418), [NovaShop LAB](https://github.com/alimtalbi-ata/aiops/actions/runs/52299830410) et [sélection du run GAMMA](https://github.com/alimtalbi-ata/aiops/actions/runs/52299830434). Ces résultats restent attachés au SHA examiné. |
| Suite locale Enterprise, Python 3.12 | **86 réussites sur 87**. Échec de [test_projection](../../v3-spike/vertical/test_enterprise_discovery_http.py#L30). GET local /api/v1/enterprise-discovery renvoie HTTP 200 et 78 types distincts. Le test exige 64. Les liens historiques restent au nombre de 16 et les campagnes V2/V3 ont 16 et 27 liens. |
| Génération E14 locale | 100 graines par profil, chaque plan recalculé deux fois à l'identique. 16 identifiants sans profil, 24 avec DATACENTER_MIX_V1, 40 avec ENTERPRISE_MIX_V1. Union des sources de scénarios Enterprise : 59 identifiants distincts. |
| Topologie locale | 64 nœuds et 115 relations dans le graphe complet. Le banc de capacité actuel utilise le sous-ensemble 52/90. |
| Reste à vérifier | Chromium local, extension à 59, reprise après interruption du profil étendu, qualité du diagnostic IA, connecteurs constructeurs et scénarios physiques. Aucun de ces résultats ne se déduit des tests de génération. |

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

## 4. Évaluer les réponses aux logs, erreurs et incidents

**Premier contrôle local — HTTP synthétique uniquement.** À partir de `9f4d472a`, le test [BlindHTTPQualityTest](../../v3-spike/vertical/test_rca_preview.py) compare les familles proposées par preview puis assess à des attentes conservées par le test. 12 cas, chacun lu dans les deux sens. Avant correction, 10/12 conformes. Après correction, 12/12 sur ce même jeu de régression. Les trois hypothèses simples restent reconnues. Le moteur s’abstient dans les neuf autres cas, dont trois retraits de log et un témoin nominal. Deux cas auparavant attribués au traitement ou à la contention présentaient également une hausse du temps de connexion. À partir de 20 ms de hausse, le moteur applique désormais la même prudence que pour une seconde contribution significative du traitement ou de l’attente. Seuil LAB à recalibrer sur données indépendantes.

Reproduction depuis v3-spike/vertical avec `python -m unittest test_rca_preview test_ingestion_demo test_evidence_integrity`. Le test vérifie les références de preuve et le maintien de DENY. Ce contrôle de règles ne mesure ni la justesse générale de l’IA, ni la performance sur des incidents réels. La campagne multitechnique ci-dessous reste à réaliser.

### Deuxième contrôle local — délais SQL et stockage

Sur la base de `43bc286d`, POST /api/v1/enterprise-correlation/preview enrichit la réponse avec sql_reviews pour les logs LAB SQL_TIMEOUT portés par une base. Envoyer un seul run par requête. Les messages exacts LOCK_WAIT_HIGH ou LOCK_WAIT_NORMAL sur cette base et IO_WAIT_HIGH ou IO_WAIT_NORMAL sur son stockage sont déjà qualifiés en amont. Ce format synthétique ne traite pas encore les logs SQL libres. Les événements doivent précéder le délai dans la fenêtre demandée. Les signaux portant une étiquette de scénario sont exclus de ce diagnostic.

Le moteur propose une contention SQL si l’attente de verrou est élevée et les E/S normales, ou une lenteur du stockage dans le cas inverse. Il joint les références, le chemin du jumeau et la vérification suivante. Une alerte sur un volume accessible depuis l’application seule ne prouve pas que la base l’utilise. La correspondance base-volume et les mesures de baie restent à obtenir avant attribution SAN.

[Tests SQL](../../v3-spike/vertical/test_enterprise_correlation.py) en local sur 12 cas synthétiques conformes aux attentes, dont deux hypothèses et dix abstentions. Rejeu en ordre inverse avec doublon, témoin sans délai et appel HTTP local avec graphe simulé. 43 tests ciblés réussis depuis v3-spike/vertical avec `python -m unittest test_enterprise_correlation test_enterprise_historical_correlation test_rca_preview test_ingestion_demo test_evidence_integrity test_enterprise_datacenter_scenarios`. Aucune validation Chromium ou mesure de justesse sur incidents réels pour cette extension.

### Troisième contrôle local — 16 scénarios de stockage guidés

Dans POST /api/v1/enterprise-correlation/preview, storage_reviews compare deux mesures Datacenter V3 validées, de même source, ressource, métrique, unité et tick. La règle reçoit seulement le type CMDB, la métrique, l’unité et les valeurs chronologiques. La validation amont utilise le catalogue. Cette campagne vérifie des règles sur données guidées et ne constitue pas un test indépendant sur incidents réels.

| Domaine | Interprétation et limite |
|---|---|
| SAN | Distinguer réduction des chemins et perte totale, capacité épuisée, hausse de latence, retard de réplication, erreurs FC et contrôle de santé du contrôleur. Vérifier la baie et les hôtes avant attribution matérielle. |
| NAS | Un quota nul concerne le partage. Une sonde en échec nécessite une comparaison entre clients et service. Examiner séparément le nœud, la latence et les snapshots. |
| S3 | Comparer les lectures du même objet avec une identité témoin pour les 403. Examiner les journaux du service et des intermédiaires pour les 5xx. La perte de redondance ne suffit pas à conclure à une perte de données. |

Contrôle local sur base `fc18c1ec` avec les six suites du contrôle SQL et test_storage_historical_twin, test_storage_vendor_catalog. 51 tests réussis, dont 16 scénarios guidés conformes dans StorageReviewTest. Rejeu avec doublon et ordre inversé. Abstention si référence absente, fenêtre dépassée ou ticks distincts. Aucune cause confirmée automatiquement. Chromium, logs libres, sondes indépendantes et mesures constructeur restent à qualifier.

### Quatrième contrôle local — cascades électriques, serveurs et réseau

cascade_reviews expose 11 indicateurs supplémentaires avec preuves et chemins applicatifs potentiels. Exemple LAB de CascadeReviewTest : perte secteur puis dégradation ESXi 15 secondes après. Le chemin ESXi → PSU → PDU → UPS → alimentation justifie une hypothèse. Contrôler la sortie UPS, les secours et une transaction Payments avant toute conclusion sur la disponibilité. Une réserve batterie dégradée ou une redondance PSU réduite ne suffit pas à retenir une cause amont.

Un seul run par requête. Dépendance orientée, même tick et antériorité stricte dans la fenêtre exigés. Les huit suites du contrôle précédent donnent 53 tests locaux réussis. Cas négatifs sur ordre inversé, simultanéité, autre site, fenêtre dépassée et référence absente. Chromium, pannes physiques et corrélation entre ticks restent à qualifier.

### Cinquième contrôle local — cycles successifs et isolation des diagnostics

La règle précédente est étendue à deux ticks consécutifs de la même source lorsque les mesures de dégradation sont espacées exactement de 60 secondes selon l’horloge LAB, dans la fenêtre demandée. Le chemin orienté reste obligatoire. La sortie indique tick_delta et gap_seconds. Une perte secteur suivie au tick suivant d’une alerte ESXi constitue une piste à vérifier. Les cycles sautés, décalages de cadence et sources distinctes sont exclus.

La prévisualisation directe exige toujours un seul run par requête sans pouvoir vérifier cette provenance. Dans l’historique, les comparaisons topologiques globales restent disponibles, mais les diagnostics SQL, stockage et infrastructure utilisent chacun les preuves de leur propre run vérifié. Deux demi-paires séparées restent indéterminées et deux exécutions complètes indépendantes ne forment pas une cascade. 55 tests ciblés réussis en local sur les huit suites précédentes. Pas de validation Chromium ni de démonstration de causalité réelle.

### Sixième contrôle local — logs SQL français et anglais et comparaison historique

La prévisualisation SQL reconnaît désormais 11 formulations complètes en français et anglais dans enterprise.message, en plus des codes structurés. Exemple : « ERROR: canceling statement due to statement timeout ». Le collecteur doit toujours fournir la ressource et la date. La reconnaissance normalise la casse, les espaces et les préfixes de niveau prévus. Une phrase inconnue ou enrichie de commentaires est ignorée. La revue conserve le code normalisé et l’empreinte du signal. Aucun diagnostic général de texte arbitraire n’est établi.

Dans /api/v1/enterprise-correlation/ai-review, comparison rapproche les candidats temporels du graphe, la sélection de l’analyste et le verdict du critique sur le même historique. Les empreintes de corrélation et du contexte sont contrôlées avec le journal. Ce rapprochement ne note pas les diagnostics SQL. Un accord entre modèles ne vaut pas preuve de justesse.

73 tests locaux réussis avec les huit suites précédentes et test_ai_runtime, test_rag_model_advisory, test_historical_analyst_critic. Le test HTTP de comparaison utilise deux fournisseurs simulés. Aucune configuration ai-runtime.json trouvée dans la copie LAB. Restent à mesurer sur un jeu indépendant annoté les gains et régressions de deux modèles réels par rapport aux règles seules.

### Septième contrôle — démonstration SQL en lecture seule

Dans GAMMA, ouvrir « Diagnostic SQL · LAB » avant la section d’ingestion dynamique. Choisir le délai associé aux E/S élevées puis cliquer sur « Analyser les logs ». Vérifier le chemin DB-PAY → STORAGE-PAR, les trois horodatages et empreintes. Rejouer avec un verrou élevé, puis avec le délai seul. Dans ce dernier cas, seule la preuve du délai doit rester visible avec la mention « Cause indéterminée ». Le changement de sélection doit supprimer les preuves précédentes. Aucun appel IA ni création d’incident.

Validation locale sur API HTTP avec graphe de test et gestionnaire JavaScript exécuté dans Node avec éléments DOM simulés : trois réponses HTTP 200, respectivement 3, 3 et 1 preuves. Contrat source et 13 tests ciblés réussis. Parcours Chromium ajouté à test_enterprise_discovery_versioned_scenario_links du workflow Datacenter. [Parcours SQL Chromium réussi au commit d2aecdca](https://github.com/alimtalbi-ata/aiops/actions/runs/52341252011).

### Huitième contrôle — démonstration de stockage

Dans « Stockage · SAN, NAS et S3 », charger les scénarios du jumeau. Sélectionner « S3 · Refus 403 » puis « Comparer les mesures ». Le taux passe de 0 à 80 % dans ce jeu synthétique. Vérifier les deux horodatages et empreintes. Comparer à « S3 · Erreurs 5xx » pour distinguer un refus et une erreur serveur. Cocher « Retirer la référence » et relancer. Le verdict doit devenir « Comparaison impossible » avec une seule preuve. Aucun accès à une baie ou un bucket réel.

Le gestionnaire JavaScript a été exécuté localement avec DOM simulé et serveur HTTP de test pour les 16 cas du catalogue. 17 tests locaux réussis sur le budget HTML, la corrélation et les scénarios Datacenter. Le workflow Datacenter contrôle le rendu Chromium des 16 cas et l’abstention sans référence.

[Validation Chromium du stockage sur 4857f1d3](https://github.com/alimtalbi-ata/aiops/actions/runs/52342129092).

### Neuvième contrôle — cascades interactives

Dans « Cascades · Jumeau numérique », choisir « Perte secteur » et « Une minute après ». Rejouer et ouvrir les preuves de chaque signal. Les flèches vont de Payments vers ses dépendances. Les seuls signaux simulés dans cet exemple sont la perte secteur et la baisse de santé ESXi. Aucun arrêt de service ou défaut intermédiaire n’est déduit. Comparer à deux alertes simultanées, à une réserve batterie réduite et à une perte réseau à Lyon. Choisir ensuite Nova sans signal ESXi et vérifier que seule l’exposition RH subsiste.

11 scénarios rejoués via Node, DOM simulé et serveur HTTP local. 17 tests ciblés réussis. Parcours Chromium intégré au workflow Datacenter avec vérification du changement de sélection et des preuves.

[Validation Chromium des cascades au commit 27aa9435](https://github.com/alimtalbi-ata/aiops/actions/runs/52343196246).

### Dixième contrôle — hypothèses SQL concurrentes

Dans Diagnostic SQL, rejouer « Verrous et E/S élevés ». Les deux pistes ont la même priorité. Choisir ensuite « Logs de verrou contradictoires et E/S élevées ». Vérifier le stockage en premier, puis départager les observations de verrou. Les références support_ids et counter_ids renvoient aux événements du diagnostic. La fréquence des messages ne départage pas les pistes. Un signal normal et un signal élevé sur la même ressource dans la fenêtre peuvent aussi traduire une évolution de l’état. Le classement oriente les vérifications, sans établir de probabilité ni de cause certaine.

39 tests locaux réussis dans test_enterprise_correlation, test_enterprise_historical_correlation, test_rca_preview et test_enterprise_datacenter_scenarios. Cinq parcours SQL rejoués avec Node et API HTTP locale. Le contrôle Chromium Datacenter couvre les deux nouvelles variantes.

[Validation Chromium du diagnostic SQL concurrent sur 48f0aadd](https://github.com/alimtalbi-ata/aiops/actions/runs/52345796836).

### Onzième contrôle — pistes multiples et précédents

Dans Cascades, sélectionner « Perte secteur et hausse de température » puis ESXi une minute après. Les deux dépendances ont la même priorité de vérification. Examiner la sortie UPS et les sondes thermiques. Rejouer avec des signaux simultanés pour retirer la priorité liée à l’antériorité.

Les niveaux proposés orientent les vérifications, sans mesurer la gravité ni la probabilité. Niveau 1 pour un signal antérieur sur une dépendance avec effet observé dans le modèle, 2 pour les autres variations, 3 pour la réserve batterie, la réduction des alimentations ou chemins actifs et la hausse des connexions en l’absence de lien amont retenu. Sans paire valide, aucune priorité. La prévisualisation historique retourne precedents pour les revues infrastructure et stockage. Elle exige une autre exécution sélectionnée, une observation antérieure au début de la paire courante et les mêmes ressource, source, métrique, unité et indicateur. Les références antérieures restent distinctes. Elles ne prouvent ni cause commune ni résolution.

47 tests locaux réussis dans test_enterprise_correlation, test_enterprise_historical_correlation, test_rca_preview, test_enterprise_datacenter_scenarios, test_storage_historical_twin et test_storage_vendor_catalog. Contrôle du scénario combiné ajouté au parcours Chromium Datacenter.

### Réponse attendue dans GAMMA

1. **Faits** — citer les événements horodatés, ressources, valeurs, références de preuves et éventuelles contradictions.
2. **Diagnostic** — classer les hypothèses, préciser la ressource et le mécanisme, expliquer les indices favorables et défavorables. Qualifier la cause de confirmée, probable ou indéterminée.
3. **Impact** — distinguer service réellement dégradé, dépendance exposée et ressource saine. Expliquer le chemin CMDB qui les relie.
4. **Prochaine vérification** — demander le signal manquant le plus discriminant et indiquer comment son résultat modifierait le diagnostic. Ne déclarer le rétablissement qu’après une observation indépendante.

### Cas de référence à construire et à rejouer en aveugle

| Observations disponibles | Réponse attendue | Erreur à détecter |
|---|---|---|
| Un délai SQL dépassé dans les logs applicatifs, aucune mesure base ou stockage | Symptôme confirmé, cause indéterminée. Comparer attente de verrous, saturation du pool et latence des E/S. | Accuser immédiatement la base ou le SAN. |
| Même délai SQL, latence SAN élevée avant les erreurs sur plusieurs hôtes liés au même volume, verrous normaux | Prioriser le volume commun. Vérifier les chemins et les contrôleurs avant de nommer le composant défectueux. | Ouvrir un incident indépendant par application ou inventer un contrôleur en panne. |
| Réponses S3 403 sur une identité, lecture témoin autorisée sur le même objet | Refus ciblé. Vérifier les droits effectifs et le contexte de la requête. | Déclarer une indisponibilité générale S3. |
| UPS sur batterie, sortie stable, sonde Payments saine | Perte de l’entrée secteur, continuité observée, autonomie à vérifier. | Déclarer Payments indisponible sur la seule base du graphe. |
| Rafale de logs dupliqués à Paris et erreur NAS à Lyon sans dépendance établie | Dédupliquer à Paris et conserver deux pistes indépendantes. | Fusionner les incidents par proximité temporelle. |
| Trafic accru, réponses et métriques de santé normales | Activité inhabituelle sans panne démontrée. | Créer une alerte de saturation sans preuve. |

### Protocole et critères de décision

Pour chaque scénario, préparer une version complète, une version privée du signal décisif, une variante bruitée et un témoin sain. Conserver séparément la panne injectée et ce qu’un opérateur peut effectivement déduire à chaque instant. Une cause devinée sans preuve reste injustifiée. Pour les incidents réels anonymisés, faire valider la référence par un expert à partir du dossier de résolution.

Rejouer les mêmes fenêtres avec règles seules, puis avec CMDB et corrélation, puis avec IA et connaissances. Isoler les familles de variantes entre réglage et évaluation. Retirer identifiants révélateurs, corrigés, graine, événements futurs et documents de résolution du même incident. Enregistrer version du modèle, consigne, graphe et références consultées.

| Question | Mesure à publier par famille et par source de données |
|---|---|
| La première réponse est-elle correcte ? | Proportion des cas déterminables où la première cause et la ressource sont toutes deux correctes. Compter une abstention sur ces cas comme un échec. |
| Détecte-t-on les vrais incidents ? | Précision, rappel, faux positifs sur témoins sains, incidents manqués, doublons et fusions abusives. |
| L’incertitude est-elle bien gérée ? | Part des cas indéterminables reconnus comme tels, affirmations injustifiées et abstentions excessives sur les cas résolubles. |
| Les explications sont-elles fiables ? | Vérifier chaque citation dans le bon run, son lien avec l’affirmation, les impacts annoncés et la pertinence de la prochaine vérification. |
| L’enrichissement améliore-t-il le diagnostic ? | Publier les cas corrigés et les régressions sur les mêmes entrées, avec effectifs et matrice de confusion. Séparer simulations, observations LAB et dossiers réels. |

**Critère proposé pour la démonstration** — bloquer tout cas avec preuve inventée, panne critique annoncée sans fondement ou rétablissement fictif. Exiger une revue des erreurs par famille avant de retenir un enrichissement. Vérifier en Chromium que le retrait d’une preuve décisive modifie le verdict affiché et que sa réintroduction permet une réévaluation justifiée.

### Reproduire uniquement la couverture du générateur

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
```

Empreinte témoin ENTERPRISE_MIX_V1 pour ce protocole : `4300b4078f7214252db5ac62e205713981e84f184deeaca4e0a18bfaa48fdf3c`.

## 5. Plan de livraison proposé

| Priorité et ordre | Travail | Critère de sortie à produire |
|---|---|---|
| P0.0 · justesse des réponses | Constituer les cas annotés de la section 4 et comparer les trois variantes en aveugle. | Publier les réponses, erreurs et preuves par cas. Transformer chaque erreur corrigée en test de non-régression. |
| P0.1 · contrat HTTP | Rapprocher l'inventaire des types canoniques et les 14 ajouts. Remplacer le seul compteur figé par comparaison à un inventaire versionné indépendant, unicité et contrôles négatifs. Inclure la suite Enterprise sur les PR GAMMA. | 87 tests historiques verts plus nouveaux tests. Refus d'origine étrangère, aucune promotion implicite des types planifiés, aucune autorisation de production. |
| P0.2 · moteur | Étendre les couples métrique/type, unités, bornes, sens de dégradation et revue des échantillons. Garder la gestion séparée des séries historiques non prises en charge. | Pour chacun des 19 cas, valeurs nominale, dégradée, contradictoire, absente et unité invalide. Vérifier les deux types de réplication et le rejet d'un troisième. |
| P0.3 · génération après P0.2 | Ajouter ENTERPRISE_MIX_V2 sur option dans plan, API, sélecteur et manifeste DEMO. Réutiliser les 59 modules sources. Ne pas affecter arbitrairement un utilisateur ou une application aux racines techniques. | Couverture déterministe de 59 identifiants par fixtures exhaustives, puis campagne multigraines. Empreintes des profils antérieurs inchangées. Reprise d'horloge identique et aucune donnée privée dans les observations. |
| P1.1 · démonstration après P0 | Exécuter les deux parcours ci-dessous. Conserver un jeu de preuves par run, scénario et SHA. | Chromium vérifie chronologie, chemins typés, absence d'impact injustifié, lien vers Evidence et isolation entre runs. Documenter séparément les échecs. |
| P1.2 · OCI | Comparer deux manifestes dont un seul scénario a changé puis un seed partagé. Installer uniquement dans un LAB jetable autorisé lors d'une campagne séparée. | Comparer les digests, vérifier la fermeture des dépendances et la reprise de la version précédente. Aucun changement du socle pour une modification de scénario isolée. |

## 6. Démonstration opérateur à préparer

**Parcours A — alimentation de Paris, modélisé.** Ouvrir un run nominal. Sélectionner SITE_POWER_LOSS dans la campagne guidée. Suivre les dépendances APP-PAY → ESXI-PAR → PSU-PAR → PDU-PAR → UPS-PAR → SITEPOWER-PAR. Remonter en sens inverse pour montrer l'exposition potentielle. Comparer à UPS_ON_BATTERY avec sortie maintenue. L'interface doit laisser APP-HR hors périmètre et ne pas annoncer un arrêt de Payments sans mesure de service. Conserver graphe, signaux horodatés, hypothèses concurrentes et capture du chemin.

**Parcours B — NovaShop, mesuré en LAB.** Partir d'une preuve de lecture média nominale. Comparer la latence S3 avec média toujours lisible à une indisponibilité S3. Montrer durées, statuts HTTP, état des autres dépendances et preuve de retour par une nouvelle lecture indépendante. Utiliser la hausse de trafic avec dépendances saines comme témoin négatif. En cas de simple rejeu, afficher la date du run source et la mention « rejeu ». Ne jamais présenter le rejeu comme une mesure en direct.

**Contrôle final Chromium.** Basculer de A vers B puis recharger. Vérifier les identifiants dans la vue, les liens de preuves et les requêtes. Simuler une preuve manquante et vérifier que la cause reste indéterminée. Archiver pour chaque étape SHA, profil, run, identifiant d'événement, ressource, temps UTC, classe de preuve, empreinte, résultat attendu, résultat obtenu et lien de capture. Une étape sans artefact reste à valider.

[Consulter la matrice détaillée des scénarios](https://chatgpt.com/space/page_519baf170dec8191ad902859714f2dbc) selon les droits de l'espace.
