# AIOps V3 — immutable laboratory kit

**DISPOSABLE LAB ONLY — NO production or LIVE authorization.**

The assembler consumes the verified nine-image Linux AMD64 OCI BOM from the local disposable registry and produces one build-free Compose file, schema and seed SQL, a file-integrity manifest and the qualification scripts. No credentials, source checkout, Docker socket mount or image layers are included. The only published port is loopback GAMMA 18080. HITL is embedded in GAMMA, not a separately deployed service.

The registry at 127.0.0.1:15080 must still serve the exact manifest digests. The prepared runner must already have rootless Docker, Compose, Python 3 and the dedicated daemon under /tmp/aiops-v3-rootless-ci/docker-data. This package is **not** an offline image archive or a release suitable for a customer's host.

## Independent qualification

The CI assembles once, copies the identical bundle into install-1, install-2 and install-3 under its dedicated root, and invokes install-ci.py with that bundle path and the corresponding slot. The script refuses pre-existing project resources, creates fresh private local credentials, uses a single Compose without builds, verifies all image identities, seeds only the synthetic fixtures, runs the blocked orchestration boundary and GAMMA/HITL checks, verifies the exact PostgreSQL delta, records elapsed time, and removes only its disposable project volumes. The clock includes pull, startup, seeding and runtime checks on a prepared runner, not provisioning Docker or publishing images.

A passing report is evidence for one fresh application/storage installation. The workflow uses one prepared host. Slot 2 runs first on a new rootless Docker data directory after verifying zero images, containers and volumes. The registry data survives outside both Docker roots and its service is pulled by digest before the application images. Slots 1 and 3 reuse the installation daemon. The cold-install.json receipt binds slot 2 to its installation report and manifest. Retain it beside the install directories when replaying the operator checks. Its absence means no cold-start evidence. This exercise requires registry access and does not establish a fresh OS installation.

Slot 3 also stops the stack and copies postgres-data, temporal-data and gamma-audit through private temporary archives into a separate Compose project. The installer checks file hashes, owners and modes before startup, then compares database counts and replays the original GAMMA incident and Temporal workflow. The operator report requires this restore receipt in CI. Older receipts without it provide no recovery evidence. Both projects use the same host, image digests and credentials. The archives are discarded during the test. No retained backup, new host or version change is tested.

The kit does not yet include the E17 target, a distinct HITL image, a running distributed collector, real LLM/tenant ACL qualification, off-host recovery or application/schema upgrades. The product Compose contract is unchanged. File hashes detect inconsistency, not malicious replacement of the bundle or registry trust.

## Optional Datacenter inventory

The verified runtime-support tree and assembled bundle now include the two optional modeled CMDB seeds (`poc-seed-expanded.sql` and `poc-seed-datacenter.sql`). The standard installer still loads only the original seed. The isolated cold-runner gate explicitly loads both extensions after the existing E17 checks, checks the GAMMA catalogue, repeats the seeds, restarts services and verifies equality and unchanged business row counts. This qualifies inventory and catalogue portability only, not actual incident publication, AI remediation, customer installation or production authority.

## Scoped LAB update and rollback

Before the cold restore, slot 3 replaces GAMMA alone with a second registry digest built from the same layers and a changed image label. It checks all eight peer container identities, database counts and the original GAMMA and Temporal results, injects a rejection, then checks them again after automatic rollback. This tests the Compose replacement mechanism on a disposable host. It does not qualify a new application version, unattended crash recovery or a database migration.

For a DEMO update, run the target release's demo_addon_install.py install LAYOUT STORE --expected CURRENT_DIGEST --environment LAB. The CLI compares all module payloads to the local release before switching. It verifies the active index under the store lock and restores the previous pointer and history on a caught activation error. Cached immutable objects remain available for retry. The low-level Python install API requires release_check=True for this mode. Keep the prior digest for explicit rollback after later external checks. SRE and offline qualification run separately.

## GAMMA SRE controls

The dashboard and operator receipt share sre_evidence. Of 301 detection cases, 78 require a matching asset, metric, check family, signal, dependency path and cited guide with expected terms. Another 223 require withholding a check. Conflict and stale counts are subsets of those 223. All 301 inputs have an expectation. Failed input hashes link to dashboard rows. The six SQL controls and 413 model probes remain separate. These deterministic checks do not certify an LLM, confirm causality or authorize actions.

The 41 additional scenarios use existing guides with resource and metric scope. The 24 IA/RAG/E25 targets are unchanged. The separate hr_controls and hr_evidence compare 16 anomalies across five variants with an HR symptom instead of the payment/CRM symptom. Only a current fault or its duplicate on a linked resource warrants a check. Unrelated alerts, conflicting or stale samples cannot independently justify it. These 80 controls do not increase the denominator of 301.

The eight remaining scenarios add 40 deterministic controls. Two concurrent signals on the same shared service justify inspecting request traces or HTTP logs, with both sample hashes retained. A duplicate cannot corroborate itself. Neither application identity nor root cause is inferred. HR HTTP errors, endpoint symptoms, backup failures and object storage errors have no technical path from the selected CRM/payment context. The backup-to-object edge is preserved. A user association alone cannot justify a technical dependency. These checks use modeled metrics and do not ingest or verify actual logs.

## Offline RAG comparison with the 24 SRE reference cases

From v3-spike/vertical, run `python3 gamma_rag_score.py --export > contexts.json` to obtain the closed choices and the case keys. Keep the contexts and replies local. A reply file is a JSON object keyed by case hash. Each supplied value is either `{"abstain":true}` or an object containing root_cause ("UNKNOWN"), signals (exact references), citation (id, version, sha256) and choice (A through I). Missing keys mean no submission. Duplicate or foreign keys are rejected.

Run `python3 gamma_dashboard.py --rag-answers answers.json > dashboard.json` with GITHUB_SHA set to the checked-out revision. Alternatively add `--rag-answers /absolute/path/answers.json` to the existing offline demo_addon_qualify.py command. With --lab-receipts the operator receipt carries the same rag_comparison as the dashboard. The file must be a regular file of at most 1 MiB. Replay is incompatible with --live-lab. Raw replies are not copied to the report. The SHA-256 binds input bytes but does not attest their origin.

Alignment divides matching answers by all submissions including abstentions and malformed answers. With zero submissions the ratio is null. Each reply receives one outcome, so a signal error may mask a citation error. Unsupported causal claims are a specific error class, not an estimate of all hallucinations. These 24 reference checks are separate from the 413 campaign probes. CI supplies an empty object to verify absence of measurements.

## Enterprise and incident evidence

The operator and both OCI workflows use the merged #1197 revision 69de514c70defa75fc9a68cfa1efd7fb67fcbe08. The add-on workflow replays the Kubernetes campaign, partial DGX failure, shared Qwen fallback and SQLite readback using test providers. No model is contacted by these tests.

The dashboard links 27 datacenter and two Kubernetes batches to the SRE controls by scenario, asset, metric, values and topology. Each generated batch passes through ingestion and Twin projection. The four phase hashes cover baseline, incident, log and event. The operator report binds each case to its active module digest and canonical case hash. The observations and scenario batches are separate modeled windows. Local evidence handles do not attest a persisted Core Run, real telemetry or a causal diagnosis.

## Cascade controls

GAMMA displays eight offline timelines from the existing datacenter batches. Six possible upstream links span four timelines. Simultaneous measurements, reverse order, unrelated sites and S3 access denials alone yield no upstream link. Priority 1 means an earlier signal warrants investigation. Priority 2 marks a change and priority 3 calls for a reserve or load check. No priority implies causation. The operator receipt records each timeline hash and the ordered OCI module digests. The 301 SRE controls and 413 model probes keep their own denominators.

### NovaShop — lecture du rétablissement dans GAMMA

Après redémarrage et relecture des sept dossiers, le workflow NovaShop du kit
exécute `demo_addon_incident.py recovery` sur les archives de la campagne.
Il rapproche les mesures Prometheus avant, pendant et après chaque incident
des reçus de publication et de relecture, puis contrôle la commande et les
invariants métier propres au scénario. Un dossier incomplet bloque le rapport.

Dans le dossier NovaShop correspondant, sélectionner `novashop-recovery.json`
extrait de l’artefact de la même exécution. Le navigateur lit le fichier localement
et rapproche le Run, la preuve et la mesure centrale. Les trois heures UTC sont
des instants de mesure. Elles ne donnent pas la durée exacte de la panne.
La relecture HTTP 200 confirme une commande précise. Elle ne démontre ni
une indisponibilité générale ni la cause racine. Le rapport importé est déclaratif,
sans authentification de son origine. Utiliser l’artefact CI de confiance.
Le changement de dossier efface le résultat. Aucune action opérateur n’est exécutée.

### Lecture des cascades dans GAMMA

Le rapport de qualification regroupe 11 chronologies modélisées. Les 10 liens
retenus indiquent un ordre temporel et un chemin du jumeau. Ils ne prouvent
aucune causalité. Deux signaux sur le trajet ESXi → onduleur → secteur relèvent
de la même chaîne. Les branches contrôleur et fabric SAN restent deux pistes
de même priorité. Comparer les compteurs des ports aux alertes du contrôleur.

Pour le pare-feu et le répartiteur, confronter les refus de session aux requêtes
rejetées. Nova et Neutron desservent la même application sans dépendance directe
établie. Les vérifier séparément. Les contrôles NAS et S3 écartent notamment
les signaux simultanés et les refus d’accès isolés comme preuves de propagation.
Les rapports antérieurs à huit chronologies restent consultables dans GAMMA.

### Comparaison des réponses après inversion des guides

Le volet `uncertainty` regroupe 150 cas en 75 paires. Pour chaque paire, les mesures
sont identiques et les deux guides sont présentés dans les deux ordres. La réponse
de l’Analyst est évaluée séparément de la disponibilité du Critic. Les 30 paires
témoins demandent un choix correct dans les deux ordres. Les 45 autres attendent
une abstention face à une mesure absente, une contradiction ou deux anomalies.

Dans `dashboard.json` et dans le reçu opérateur, `guide_order` distingue deux succès,
deux erreurs, un seul succès, une seule décision et aucune décision. Les entrées
`differences` relient chaque écart aux deux empreintes de contexte. Une différence
ne prouve pas à elle seule un biais de position. Sans réponse, la justesse reste
non mesurée. L’exécution hors ligne ne contacte aucun modèle.

### Préparer et reprendre une collecte IA en LAB

Depuis la racine du dépôt, garder la révision Git de la campagne dans `GITHUB_SHA`.
`STORE` désigne le magasin OCI actif, `ACTIVE` son empreinte et `CANDIDATE`
le répertoire `v3-spike/vertical` de la version Enterprise épinglée.
`RUNS` est un répertoire privé existant, extérieur au magasin OCI.
Utiliser une nouvelle destination pour chaque lancement.

```bash
KIT=v3-spike/kit/release-lab/demo_addon_qualify.py
python3 "$KIT" "$STORE" "$CANDIDATE" "$RUNS/check-01" \
  --expected "$ACTIVE" --check-lab --checkpoint-dir "$RUNS/progress"
```

Le fichier `preflight.json` indique les réglages absents ou incompatibles et
les contrôles locaux en échec. Le code 2 indique un blocage. Le statut
`CONFIGURED` ne vérifie ni la disponibilité réseau ni la présence du modèle.
Le profil attendu est `qwen35-9b-shared`. Les variables du LAB ne sont jamais
activées par la commande. Fournir aussi `--lab-receipts` avec le répertoire
des trois installations pour contrôler leurs reçus.

Pour une collecte explicitement activée sur le LAB connecté, lancer la première
commande. En cas d’interruption ou de réponses indisponibles, utiliser la seconde.

```bash
python3 "$KIT" "$STORE" "$CANDIDATE" "$RUNS/run-01" \
  --expected "$ACTIVE" --live-lab --checkpoint-dir "$RUNS/progress"
python3 "$KIT" "$STORE" "$CANDIDATE" "$RUNS/run-02" \
  --expected "$ACTIVE" --live-lab --checkpoint-dir "$RUNS/progress"
```

Sans répertoire explicite, la première collecte utilise `checkpoints` dans sa
destination. Pour reprendre, désigner ce sous-répertoire avec `--checkpoint-dir`.
Un fichier privé par campagne conserve les réponses validées et leurs reçus.
Les abstentions validées sont conservées. Une requête en cours au moment de la
coupure peut être rejouée. Une erreur de transport ou un rejet reste à retenter.
Un seul collecteur peut écrire dans le répertoire à la fois.

Une révision, un module actif, un adaptateur ou des entrées différents bloquent
la reprise de la campagne concernée. Conserver les anciens fichiers et choisir
un autre répertoire pour une nouvelle série. L’empreinte détecte des incohérences
sans authentifier le fournisseur. Utiliser uniquement des fichiers du LAB de
confiance. Les résultats finaux sont recalculés à partir des réponses sauvegardées.

### Suivre la collecte dans GAMMA

Dans **Qualification RCA · Rejeu LAB**, utiliser le même sélecteur pour importer
les fichiers locaux successifs. Chaque import remplace la vue précédente.

1. Lire `preflight.json` après `--check-lab`. Les prérequis locaux et les
   réglages manquants sont affichés séparément. La connexion au modèle reste à tester.
2. Pendant la collecte, importer `progress.json` depuis le sous-répertoire
   de campagne de la destination, par exemple `run-01/uncertainty/progress.json`.
   Réimporter pour actualiser en mode manuel. Conserver les fichiers de `--checkpoint-dir`
   dans le répertoire privé du collecteur. Ils ne sont pas destinés à GAMMA.
3. Vérifier la révision, l’empreinte OCI et l’heure UTC. Un dossier terminé
   comporte une abstention validée ou les deux avis. Le nombre de réponses
   réutilisées compte les rôles, pas les dossiers. Il peut dépasser le nombre
   de dossiers. Si le processus est arrêté brutalement, le dernier relevé
   peut rester à l’état de sauvegarde sans indication d’interruption.
4. Si nécessaire, reprendre la collecte dans une nouvelle destination avec le
   même répertoire privé, puis charger le nouveau relevé. Après relecture,
   importer `dashboard.json` à la racine de la destination pour consulter
   la justesse et les abstentions. Une collecte complète ne garantit pas
   des diagnostics corrects.

Les relevés ne contiennent ni réponses de modèle ni identifiants de preuves.
Le navigateur les lit localement et ne déclenche aucune inférence.

### Actualiser automatiquement le suivi local

Dans **Qualification RCA · Rejeu LAB**, choisir **Suivre un dossier de résultats**
puis la destination d’une collecte IA, par exemple `run-01`. Le navigateur doit
prendre en charge la sélection de dossier en lecture seule et disposer d’un
contexte sécurisé. Si l’option est absente, utiliser l’import manuel.

Toutes les trois secondes, GAMMA recherche uniquement `progress.json` dans les
sous-répertoires des trois campagnes et `dashboard.json` à la racine. Le suivi
cesse à la fermeture du panneau, sur demande, en cas d’erreur ou d’interruption
signalée et dès réception du tableau de bord cohérent. Après une reprise, choisir
la nouvelle destination. Après un arrêt brutal, vérifier l’heure du dernier relevé.
Le navigateur ne lance aucune collecte et ne conserve pas l’accès au dossier
dans le stockage de l’application.

Chaque relevé présente jusqu’à dix reprises avec leur heure UTC et le nombre
de réponses validées réutilisées au démarrage. Les sauvegardes antérieures
restent lisibles. Seules les reprises enregistrées depuis cette version apparaissent.
La matrice par domaine sépare les campagnes et distingue les cas non évalués
des domaines hors périmètre. Les détails donnent les échecs et les cas sans décision.

## Relecture CMDB de 86 cas dans GAMMA

Utiliser les deux fichiers readback.json d’une même révision LAB, issus des
campagnes Datacenter (27 incidents) et Expanded (16). Les 43 versions sans
signal mesurent les abstentions. Le kit vérifie les 172 preuves et reconstruit
les chronologies avant toute collecte. Une archive ancienne reste utilisable
si les empreintes des catalogues, des preuves et du Twin concordent.

Depuis la racine du dépôt, avec GITHUB_SHA défini sur la révision du kit,
utiliser le magasin OCI actif et une destination privée neuve à chaque étape.

```bash
KIT=v3-spike/kit/release-lab/demo_addon_qualify.py
python3 "$KIT" "$STORE" "$CANDIDATE" "$RUNS/cmdb-prepare" \
  --expected "$ACTIVE" --cmdb "$DC_READBACK" "$EXPANDED_READBACK"
python3 "$KIT" "$STORE" "$CANDIDATE" "$RUNS/cmdb-replay" \
  --expected "$ACTIVE" --cmdb "$DC_READBACK" "$EXPANDED_READBACK" \
  --cmdb-answers "$ANSWERS"
```

Seul cmdb-blind.json est destiné aux évaluateurs. Les réponses sont un objet
indexé par identifiant de cas puis par ANALYST ou CRITIC. Chaque rôle fournit
une réponse ou une abstention selon le format de l’export. Le rapport est
consultable dans GAMMA, rubrique « Qualification RCA · Rejeu LAB », en ouvrant
dashboard.json. Les taux par rôle comptent toutes les réponses fournies,
y compris les réponses invalides. La conformité commune porte sur les paires
complètes. Sans réponse, la conformité reste indéfinie.

Pour le seul LAB connecté, après contrôle du profil DGX et de la révision
Enterprise, le mode suivant lance les deux rôles indépendamment. Il ne lance
aucune autre campagne. Le repli partagé ne prouve pas l’indépendance des modèles.

```bash
python3 "$KIT" "$STORE" "$CANDIDATE" "$RUNS/cmdb-live" \
  --expected "$ACTIVE" --cmdb "$DC_READBACK" "$EXPANDED_READBACK" --live-lab
```

Le collecteur conserve cmdb-replies.json et cmdb-receipts.json après chaque
cas. Un code 2 signale des réponses indisponibles. Elles ne valent pas une
abstention. Pour examiner une collecte partielle, utiliser le fichier de réponses
avec --cmdb-answers. Ce mode ne reprend pas les appels interrompus.
