# AIOPS V3 Enterprise — conduite de démonstration NovaShop / GAMMA (LAB)

> **Document opérateur, non preuve d'exécution.** Candidat parent : `361058477d4cd302c6f1c1d88a3ac10ea7e48c93` (PR #1048), empilé sur #1047. Ce guide n'autorise ni admission LAB, ni déploiement production. `production_authorized=false`.

## Objectif et récit utilisateur (8–10 minutes)

Le service client de NovaShop signale que les images produits se chargent lentement ou échouent pendant une campagne commerciale. L'opérateur NOC constate une dégradation côté stockage objet S3, distingue l'impact client de la cause encore incertaine, confronte les signaux du Twin et les observations Core/Evidence, puis montre la décision Policy et la vérification après action. **Ne jamais annoncer une remédiation exécutée si le reçu Worker/Temporal du Run présenté n'en atteste pas.**

| Minute | Ce que montre l'opérateur | Preuve attendue / garde-fou |
|---|---|---|
| 0–1 | Page NovaShop, parcours utilisateur, produit et médias S3 | Montrer le symptôme réel du banc LAB ; pas de panne inventée à l'écran. |
| 1–2 | Vue GAMMA NOC : gravité, service affecté, Run et chronologie | Identifiants Run cohérents entre les vues. |
| 2–3 | Twin : NovaShop → service objet → dépendances | Distinguer topologie simulée et métriques réellement collectées. |
| 3–4 | Evidence/Core : observations horodatées, fraîcheur et corrélation | Vérifier l'origine et l'âge des observations ; refuser les preuves étrangères/périmées. |
| 4–5 | Analyst / Critic : hypothèses, désaccord, latence, abstention | Nommer les modèles et afficher UNKNOWN si la RCA n'est pas prouvée. |
| 5–6 | Policy / HITL : action proposée, autorisée ou refusée | Aucun accès production ; montrer DENY sans le maquiller en réussite. |
| 6–7 | Worker / Temporal : tentative et résultat **si reçus présents** | Ne pas inférer l'exécution à partir d'un bouton ou d'un statut UI. |
| 7–8 | Verify : avant/après, restauration du service et observations | Comparer les mêmes ressources et le même Run ; pas de RECOVERED sans mesures. |
| 8–9 | Learn / dossiers NOC : historique, récidive, décision finale | Learn seulement avec reçu éligible ; distinguer archivage et apprentissage. |
| 9–10 | Bilan : MTTR mesuré, impact, preuves, limites, HOLD LAB | Exposer clairement les écarts et l'absence d'admission indépendante. |

## Sélection du Run

Utiliser **un seul Run réellement présent** dans les preuves du kit installé et relever : identifiant, SHA du candidat, heure de collecte, identité de la source, Evidence, décision Policy, reçus Worker/Temporal, Verify, Learn, et chemins des captures. Les runs `RUN-46242DD8A6AB1768` et `RUN-844335CE9B65ACCB` sont cités dans #1047 comme recettes S3 **DENY** : ne pas les présenter comme des remédiations réussies.

## Réemploi des acquis — ne pas relancer par défaut

- PR #1047 : GAMMA NOC, fraîcheur S3, kit installé et captures ; consulter les preuves liées dans la description de la PR. L4 non qualifié.
- PR #1048 : tests négatifs sur identité source absente et Evidence étrangère, CI `49632961731`, `49632961804`, `49632961780` SUCCESS au SHA parent.
- Artefact `capacity-preparation-proof` ID `16925725805` : consulter les originaux plutôt que régénérer des images.
- La revue GitHub `6359441086` est COMMENTED, **pas** APPROVED. Issue de revue D : #1049.

## Conditions d'arrêt

Arrêter le récit d'exécution et basculer en « preuves insuffisantes / HOLD » si le Run affiché diffère du Run des reçus, si une preuve est absente/étrangère/périmée, si l'identité de la source est inconnue, si la décision Policy est DENY, ou si le reçu Worker/Temporal manque. Le public doit voir la raison du refus et l'étape atteinte, sans écran de succès synthétique.

## Critères d'acceptation de la démonstration

1. Parcours NovaShop → GAMMA → Twin → Evidence → IA → Policy → Worker/Temporal (si exécuté) → Verify → Learn (si éligible) navigable sur bureau 1920×1080 et 1440×900.
2. Captures reliées au même Run, au SHA et aux médias originaux ; séparation visible entre simulation, mesure réelle, IA et action.
3. Démonstration du refus de clôture pour identité manquante / Evidence étrangère.
4. Rapport final : ce qui a été réellement mesuré, ce qui a été refusé, ce qui reste UNKNOWN, et état d'admission LAB.
5. Aucune affirmation d'installation V4 ou d'admission indépendante sans preuve externe ; `production_authorized=false`.

Ce document est un **script de présentation**, pas une certification de bout en bout. La recette D indépendante et l'ancre de confiance hors enveloppe restent séparées.

## Index des preuves originales (métadonnées GitHub vérifiées le 15/12/2026)

| Candidat | Run Actions | Artefact | ID | SHA-256 de l'archive déclaré par GitHub |
|---|---|---|---|---|
| #1047 `960728fbfea3ffc1fb5326a7d69ebeef438d96cb` | [49149882099](https://github.com/alimtalbi-ata/aiops/actions/runs/49149882099) | `capacity-preparation-proof` | `16691308217` | `9359bbec62f75ea9d2ed42c897cc36c50e7ef2c6aa4b1de3c983e5b05e1cb5aa` |
| #1047 même SHA | [49149882099](https://github.com/alimtalbi-ata/aiops/actions/runs/49149882099) | `v3-temporal-orchestration-receipts` | `16690733681` | Empreinte non relevée dans ce contrôle |
| #1048 `361058477d4cd302c6f1c1d88a3ac10ea7e48c93` | [49632961780](https://github.com/alimtalbi-ata/aiops/actions/runs/49632961780) | `capacity-preparation-proof` | `16925725805` | `2066a562ee837f576a6a010c3fd285a7da836d1afa036e1b89163b68e15aa777` |
| #1048 même SHA | [49632961780](https://github.com/alimtalbi-ata/aiops/actions/runs/49632961780) | `v3-temporal-orchestration-receipts` | `16924008787` | `9f85a2ea90cb458b97947f1a0a1f50d2a6ab8ba0f38ef95625af95812bc5f62c` |

Ces SHA sont des **digests déclarés dans les métadonnées GitHub**, non des empreintes recalculées localement. Les archives sont indiquées `expired=false` à la consultation. Pour affirmer que captures, reçus et scénario portent le **même Run métier**, ouvrir les originaux et comparer leurs identifiants internes : la concordance du SHA Git du workflow ne suffit pas. Ne pas mélanger les preuves #1047 et #1048 dans une même démonstration sans expliciter les candidats.

## Lecture effective de l'archive #1048 — distinction critique

L'archive `16925725805` a été ouverte et ses JSON lus le 15/12/2026. **Elle porte des scénarios de capacité** `CPU_SATURATION`, `DISK_CAPACITY` et `DB_CONNECTION_SATURATION`, **pas une preuve de panne NovaShop S3**. Ne pas utiliser ses captures comme illustrations d'un incident S3 réellement exécuté.

Le fichier `capacity-client-audit.json` rapporte `desktop_png=18`, `recovered=3`, `escalated=3`, `median_fault_to_after_s=84.448917`, `l4_ready=false`, `runtime_independently_executed=false`. Les trois cas de `capacity-real-ai.json` déclarent chacun `action_attempts=1`. Le `source_sha` **interne** des JSON est `433124cf289d4b5bab24dc2cc77095efa5995f79`, différent du SHA Git du workflow `361058477d4cd302c6f1c1d88a3ac10ea7e48c93` : la filiation de ces deux identifiants doit être expliquée par le manifeste, pas supposée.

**Conséquence opérateur :** choisir soit (A) une démonstration **capacité** réellement illustrée par cette archive, soit (B) le récit **S3 NovaShop** avec ses propres originaux de recette. Ne pas mélanger les deux. Les chiffres ci-dessus sont ceux du JSON de recette, non une nouvelle qualification indépendante L4.

## Fiche Run S3 effectivement inspectée — recette #1047

Archive originale `16690219667` du [run 49149877164](https://github.com/alimtalbi-ata/aiops/actions/runs/49149877164) téléchargée et `independent.json` lu le 15/12/2026. `sha.txt` = `960728fbfea3ffc1fb5326a7d69ebeef438d96cb`, identique à `source_sha` du JSON et à la tête #1047.

| Champ | Valeur constatée |
|---|---|
| Run métier | `RUN-844335CE9B65ACCB` |
| Scénario | `NOVASHOP_S3_DOWN` / `DEPENDENCY_UNAVAILABLE` |
| Verdict de recette | `result=PASS` ; décision opérationnelle `DENY` |
| Preuves | `BASELINE=EVD-F1824DB6D269369E`, `FAULT=EVD-893209245F1AC906`, `REFRESH=EVD-61343EDC44C9B7F9` ; toutes portent le **même Run** |
| État S3 pendant panne | `value=0`, `triggered=true`, `replicas=0` |
| PostgreSQL pendant panne | `value=1`, `triggered=false` |
| Médias pendant panne | image, description et vidéo : HTTP `503` dans les observations FAULT |
| Après nettoyage du banc | les trois médias : HTTP `200` |
| Durée panne → relecture | `fault_to_readback_ms=10038` |
| Polls | 6, avec observations de fraîcheur intermédiaires |
| Autorisation et exécution | `action_authorized=false`, `max_attempts=0`, `worker_action_verified=false`, `action_owner=LAB_TEST_CLEANUP` |
| Production | `production_authorized=false` |

**Message à afficher à l'écran :** « La panne S3 a été observée et corrélée ; la Policy refuse la remédiation. Le banc LAB remet ensuite les médias en état. Il ne s'agit pas d'une réparation exécutée par AIOPS. »

Ce dossier établit une **cohérence interne Run/Evidence** pour cette archive précise, pas la concordance avec une capture GAMMA externe, ni une admission indépendante L4. La restauration par le banc n'est pas un reçu Worker.

## Vérification des captures GAMMA — archive originale de rejeu

Archive `16690764102` (`novashop-gamma-replay-49149407524`) téléchargée et `browser-audit.json` lu le 15/12/2026. L'audit contient **24 captures** : 3 captures `gamma-novashop-replay` et 21 captures de dossiers NOC (E32/E34/relevé) en 1920×1080, 1600×1000 et 1440×900. `source_sha=960728fbfea3ffc1fb5326a7d69ebeef438d96cb`, `result=PASS`, `altered_projection_rejected=true`, `offline_verified=true`, `replay_isolation_verified=true`, `new_replay_requests=0`, `live_service_readback=false`, `production_authorized=false`.

**Portée exacte :** ces captures démontrent une **restitution navigateur hors ligne**, pas une lecture live de l'incident S3 `RUN-844335CE9B65ACCB`. Le `browser-audit.json` ne relie pas explicitement ses captures à ce Run métier. Ne pas affirmer que la capture GAMMA est une observation directe de cette panne. Présenter deux panneaux distincts : « panne S3 mesurée / Evidence du Run » et « restitution NOC rejouée / captures hors ligne ». Une preuve de correspondance au même Run ne pourra être déclarée que si les identifiants internes du dossier GAMMA et de la recette S3 sont vérifiés ensemble.

## Contrôle croisé des deux ZIP originaux — verdict FAIL CLOSED

Comparaison directe des archives `16690219667` (S3) et `16690764102` (GAMMA) : le Run `RUN-844335CE9B65ACCB` figure dans `independent.json` S3 mais **n'apparaît ni dans `browser-audit.json` ni dans `GAMMA-NOC.html`**. L'audit navigateur référence `dossier_sources=[49117451819,49002041790]` et `audit_run=49040643796`, qui sont des identifiants de runs de recette, pas une preuve de correspondance avec le Run métier S3. `live_service_readback=false`.

**Verdict de liaison : `NOT_LINKED`**. La restitution GAMMA hors ligne ne peut pas être décrite comme la vue du Run S3 mesuré. Pour passer à `LINKED`, fournir un reçu ou manifeste qui relie explicitement le même Run métier, les Evidence `BASELINE/FAULT/REFRESH`, le SHA du scénario et les captures du dossier GAMMA, puis vérifier l'intégrité de ce manifeste. **Ne pas contourner ce verrou en renommant les captures ou en injectant un identifiant dans un HTML statique.**


## Contrat automatisé de liaison — vérification avant démonstration

Le vérificateur `v3-spike/qa/e34_demo_run_link.py` accepte les originaux `independent.json` S3, `browser-audit.json` GAMMA et le répertoire des PNG. La génération d'un manifeste candidat est **conditionnée** par un audit navigateur live portant le même Run et les empreintes des captures. Les anciennes archives rejouées sont rejetées.

```bash
python3 v3-spike/qa/e34_demo_run_link.py \
  --s3 independent.json --gamma browser-audit.json \
  --screenshots ./captures --emit-manifest ./e34-link-candidate.json
```

La commande ne doit pas créer de candidat lorsque `live_service_readback=false`, lorsque `run_id` ou `run_captures` sont absents, lorsque les Evidence diffèrent, ou lorsque les PNG ne correspondent pas aux SHA-256. La sortie `LINKED` ne vaut **ni admission indépendante, ni autorisation Worker, ni autorisation de production**. Ne jamais fabriquer les champs live pour obtenir un succès. Le producteur LAB mesuré et la lecture Core/Evidence du kit ont des contrats distincts, décrits ci-dessous.



## Collecteur HTTP/DOM GAMMA — mode LAB strict

Le collecteur `v3-spike/qa/e34_gamma_live_http_dom.py` est une **sonde de lecture**, pas un endpoint. Il ne fabrique pas une mesure et n'expose aucun service. La réponse HTTP doit provenir d'un endpoint **déjà existant**, sur la même origine loopback que la page GAMMA, avec la classification `E34_INDEPENDENT_SAMPLE_LAB`, `result=PASS`, `operational_decision=DENY`, `production_authorized=false` et le Run mesuré sous `snapshot.run.run_id`. L'endpoint `/api/v1/core-run` actuel, de classification `SYNTHETIC_CANONICAL_RUN`, **ne satisfait pas** ce contrat. Ne pas l'utiliser comme source S3.

Sur le banc **déjà actif**, reprendre l’origine loopback annoncée par le banc (port éphémère, jamais le port OCI 18080), le Run et le SHA source du fichier original `independent.json`. La page mesurée déclenche la lecture elle-même : aucun clic ni sélecteur de bouton. Utiliser un répertoire de sortie neuf.

```bash
: "${ORIGINE_LAB:?origine loopback éphémère du banc déjà actif}"
: "${RUN_ID:?snapshot.run.run_id du reçu original}"
: "${SOURCE_SHA:?source_sha du reçu original}"
: "${RECU_S3:?chemin du reçu indépendant original}"
OUT="$(mktemp -d ./captures-e34.XXXXXX)"

python3 v3-spike/qa/e34_oci_readiness.py \
  --origin "$ORIGINE_LAB" --run "$RUN_ID"

python3 v3-spike/qa/e34_gamma_live_http_dom.py \
  --page-url "$ORIGINE_LAB/e34/measured?run=$RUN_ID" \
  --api-url "$ORIGINE_LAB/api/v1/e34/measured-run/$RUN_ID" \
  --run-id "$RUN_ID" --source-sha "$SOURCE_SHA" \
  --dom-run-selector '#run-id' \
  --s3-receipt "$RECU_S3" --out "$OUT"
```

La première commande vérifie le rapport et les empreintes des trois médias. La seconde compare les Evidence `BASELINE`, `FAULT`, `REFRESH` au reçu original, les confronte à l’écran et produit `gamma-live-audit.json` et le PNG. Sans banc actif ni reçu original, conserver le statut `NOT_LINKED` pour une capture non établie ; ne pas relancer un incident pour cette seule vérification.

**Sur GAMMA OCI déjà installé**, utiliser `python3 v3-spike/kit/e34_oci_http_smoke.py "$RUN_ID"` sur l’hôte admis, avec un Run existant de cette installation. La route fixe `/api/v1/e34/oci-live/` relit uniquement Core et trois Evidence. Elle n’alimente pas le collecteur HTTP/DOM du LAB mesuré ; son succès ne prouve ni le rapport S3 complet, ni Worker/Temporal, ni l’installation hors ligne.

## Recette live E34 réalisée — référence opérateur (15 décembre 2026)

**Ce chapitre remplace les placeholders de démonstration live pour la recette CI ci-dessous, sans réécrire les constats historiques des archives #1047.** La démonstration doit distinguer trois statuts indépendants : (1) qualité de la recette S3, (2) preuve de liaison navigateur GAMMA au même Run, (3) autorisation d'une action de remédiation. Un succès sur les deux premiers ne vaut pas succès du troisième.

| Élément | Reçu vérifiable |
|---|---|
| Workflow et statut | [Actions #49649501439](https://github.com/alimtalbi-ata/aiops/actions/runs/49649501439), `samples=SUCCESS` |
| Code exécuté | `37917e9239b4d7a476b0737156910f3e5322bfb2` (PR #1051) |
| ZIP original | `novashop-independent-49649501439`, artifact `16932461067`, SHA-256 déclaré `048a07b71034582871ac8492e382a4a557d997710c9b74087959eeb730cb50ff` |
| Run métier commun | `RUN-9980EBC346989D24` |
| Evidence BASELINE | `EVD-547D507266CB6D7F` |
| Evidence FAULT | `EVD-24DAE19DDE56E4C0` |
| Evidence REFRESH | `EVD-4DC2CC7BB31E1A71` |
| Provenance GAMMA | `HTTP_RESPONSE`, `new_http_requests=1`, Run visible dans le DOM |
| Capture | `gamma-live-run-1920x1080.png`, SHA-256 `a29baec6c457133ff110d20ae0ec7a960a844a169948cff2684a3c9949efcc32` |
| Décision et retour du service | `DENY` ; remise en état par `LAB_TEST_CLEANUP`, **pas** par Worker/Temporal |

**Parcours opérateur concret :** dans l'archive du workflow, ouvrir `independent.json` et relever `snapshot.run.run_id` et les trois `snapshot.evidence[*]` ; ouvrir `gamma-live-audit.json` et confirmer la lecture HTTP et les mêmes identités ; ouvrir le PNG réellement capturé ; comparer son SHA-256 à l'audit. Le point d'entrée de cette recette est la page loopback `/e34/measured?run=RUN-9980EBC346989D24` pendant l'exécution CI, alimentée par `/api/v1/e34/measured-run/RUN-9980EBC346989D24`. **Ces URLs loopback sont éphémères : ne pas les présenter comme un endpoint permanent du produit OCI installé.**

**Narration fidèle à l'entreprise :** les médias NovaShop deviennent indisponibles lors de la panne S3 ; le système collecte les mesures et les trois Evidence, et GAMMA affiche une lecture réelle du même Run. La Policy refuse l'action ; la restauration observée est réalisée par le banc de test. L'absence de reçu d'action Worker/Temporal ne doit jamais être convertie en succès de remédiation. Les autres vues NOC/Twin/IA peuvent illustrer le contexte, mais ne doivent pas être présentées comme des observations de ce Run sans reçu portant son identité.

**Critère de livraison démo :** liaison S3→GAMMA établie sur cette exécution ; parcours OCI complet, Worker/Temporal et revue indépendante restent des qualifications distinctes. Les limites de la recette E34 ne bloquent pas le développement des autres composants. Ne pas remplacer les anciens constats `NOT_LINKED` par un `LINKED` rétroactif : ils concernent d'autres archives et d'autres Runs.


## Relais vers la démonstration OCI — qualification du 15 décembre 2026

La recette de référence desktop est [Actions 49657141503](https://github.com/alimtalbi-ata/aiops/actions/runs/49657141503), source `0dd48863e963ee5b7578ec5dac189114e1c0cd4b`, artefact original `novashop-independent-49657141503` (ID `16934248136`, SHA-256 d'archive déclaré par GitHub `d9aa9a3ef2309104c4a21339b3e0e4425f0bf386dc0779ff6ef23d7a7cdc3d1d`). Le job `samples` est SUCCESS : déploiement temporaire, médias, Chromium, observations et publication. La capture desktop montre les trois Evidence, la chronologie et les cinq étapes AIOPS. Ce reçu qualifie **le banc éphémère CI**, pas l'installation OCI autonome.

### Contrat de reprise sans falsification

1. Installer le kit OCI à partir de ses propres images/BOM et conserver le reçu d'installation, le SHA source et la topologie réellement démarrée. Le transport existant `v3-spike/kit/release-lab/novashop_oci_transport.py` est un transport d'octets, **pas** une preuve d'installation ni une signature de release.
2. Ouvrir GAMMA sur l'instance installée et contrôler que le Run présenté provient de **cette** instance : lecture HTTP, Evidence BASELINE/FAULT/REFRESH, scénario S3, mesures 200/503/200 et empreinte de la capture. Ne jamais présenter le Run CI comme un Run de l'installation OCI.
3. Si l'instance OCI ne fournit pas le fournisseur de lecture E34, signaler `NON RACCORDE` ; le fournisseur E34 CI est volontairement restreint au loopback GitHub-hosted et n'est pas activable par défaut en conteneur. Ne pas contourner cette restriction pour afficher un succès.
4. Ne déclarer Worker/Temporal, Verify ou Learn exécutés qu'en présence de reçus propres au Run OCI. Le nettoyage physique du banc reste distinct d'une remédiation AIOPS.
5. Avant toute affirmation « OCI démontrable », fournir un artefact d'installation autonome et une capture GAMMA du même Run, avec les identités des images et le SHA des preuves. En l'absence de ces éléments, le statut exact est « recette CI E34 PASS ; reprise OCI non qualifiée ».

**Priorité d’intégration :** vérifier la lecture Core/Evidence déjà présente dans le code sur une installation OCI admise et relier les preuves du parcours complet au même Run. Ni la présence du code ni la recette CI du rapport mesuré ne valent qualification du kit installé.
