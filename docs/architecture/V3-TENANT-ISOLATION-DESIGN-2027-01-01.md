# AIOps V3 — conception de l’isolation tenant / Run / Incident / Evidence

Date : 2027-01-01  
Statut : **proposition d’architecture — aucun changement de schéma ni d’autorisation dans cette PR**  
Périmètre : Core, Evidence, Twin, Policy, Worker, API internes et persistance PostgreSQL.

## 1. Décision de sécurité

Ne pas ajouter simplement `tenant_id` à `aiops.evidence`. L’isolation doit être une propriété cohérente du graphe de données et de chaque chemin d’accès : identité authentifiée → tenant et acteur résolus côté serveur → Run / Incident → Evidence et objets Twin → décisions Policy → exécution Worker.

Un tenant transmis dans le JSON, les paramètres d’URL, les métadonnées Evidence ou un header arbitraire n’est jamais une preuve d’appartenance. Le serveur doit dériver le scope d’un principal authentifié et d’une adhésion/autorisation vérifiée côté serveur.

Aucune transition vers LIVE, aucune remédiation supplémentaire et aucune autorisation de production ne découlent de cette conception.

## 2. État observé sur `main`

Inspection statique de `db/migrations/001_schema.sql`, `004_operational_model.sql`, `007_runtime_hardening.sql`, `app/shared/tenant_scope.py`, `app/core/main.py` et `app/evidence/main.py` :

- Les tables `runs`, `incidents`, `evidence`, `run_events`, `gates`, `command_receipts`, `twin_nodes`, `twin_edges`, `twin_facts`, `observations`, `changes`, `impact_assessments`, `run_checkpoints` et `demo_artifacts` ne portent pas de colonne relationnelle `tenant_id`.
- Les liens Run/Evidence sont partiellement encodés dans JSON : `run_id` dans `evidence.provenance`, incident et Run dans certains payloads. Cela ne constitue pas une FK tenant-scoped.
- `runs.idempotency_key`, `command_receipts.idempotency_key` et `incidents.external_id` ont actuellement des contraintes uniques globales. La déduplication Evidence utilise `payload_hash` et `source` sans tenant.
- Core authentifie ses routes sensibles avec un secret Bearer interne partagé. Ce mécanisme n’établit ni identité d’acteur, ni tenant, ni adhésion tenant.
- `reject_unqualified_tenant_scope` refuse les revendications de tenant non qualifiées dans certains payloads NOC/ingestion. C’est une barrière de rejet, pas un résolveur d’identité ou une ACL.
- Le code Evidence présent sur `main` ne montre pas de vérification Bearer sur les routes de données. La PR #1208 ajoute cette barrière sur sa branche, mais reste indépendante et non fusionnée à la date de cette note.
- Le vérificateur de contexte signé #1204 est un contrat isolé. Il n’est pas branché à Evidence, Core, Portal, Policy ou Worker.

Ces observations décrivent les fichiers inspectés, pas une preuve d’exposition réseau publique ni une démonstration d’exploitation.

## 3. Modèle de confiance cible

### 3.1 Principal authentifié et scope serveur

Introduire un objet immuable `RequestPrincipal` créé exclusivement par la couche d’authentification serveur, avec au minimum :

- `issuer`, `subject`, `audience`, `expires_at`, identifiant de session/token et méthode d’authentification ;
- `actor_id` canonique ;
- `tenant_id` canonique ;
- rôles/scopes accordés et version de politique d’accès ;
- pour les appels machine-à-machine : `service_id`, audience de service et droits minimaux.

Le composant d’authentification valide signature, issuer, audience, dates, révocation/rotation et identité de workload. Il résout ensuite l’appartenance tenant/acteur dans un registre d’autorisation serveur. Les claims tenant du client ne sont jamais utilisés directement pour choisir le tenant. Si le client en transmet un, il doit correspondre au scope résolu, sinon rejet.

Le secret partagé de #1208 est un premier contrôle d’accès interne, pas le modèle d’identité final. Prévoir des identités distinctes par service (OIDC workload identity ou mTLS avec certificats gérés), audiences dédiées et scopes explicites. Ne pas propager le token entrant d’un utilisateur à un service aval.

### 3.2 Portée de chaque objet

Chaque objet persistant doit appartenir à un tenant, ou être explicitement classé comme catalogue global non sensible. Aucun objet ne doit être « global par omission ».

- **Run** : propriétaire tenant immuable ; acteur créateur et service initiateur conservés dans l’audit.
- **Incident** : tenant obligatoire ; rattachement Run contrôlé dans le même tenant.
- **Evidence** : tenant obligatoire ; source/service émetteur, Run, Incident, horodatage d’observation, horodatage d’ingestion et provenance authentifiée conservés séparément.
- **Twin** : distinguer catalogue de types/blueprints réellement globaux des instances CMDB tenant-scoped. Nœuds, arêtes, facts et observations d’une CMDB client sont isolés par tenant ; une relation ne peut joindre deux tenants.
- **Policy / HITL / receipts** : décision, approbation, preuve, action et reçu portent le même tenant, Run et Incident, sans pouvoir changer de scope en cours de workflow.
- **Worker / Temporal** : message de workflow signé ou authentifié par service, contenant les IDs canoniques et un scope serveur vérifiable ; le Worker relit les objets dans le tenant attendu avant toute action.

## 4. Schéma relationnel proposé

Conserver les identifiants actuels pour compatibilité initiale, mais ajouter des clés candidates et des FK composites. Exemple de forme cible (noms indicatifs) :

```sql
ALTER TABLE aiops.runs ADD COLUMN tenant_id text;
ALTER TABLE aiops.runs ADD CONSTRAINT uq_runs_tenant_run UNIQUE (tenant_id, run_id);

ALTER TABLE aiops.incidents ADD COLUMN tenant_id text;
ALTER TABLE aiops.incidents ADD CONSTRAINT uq_incidents_tenant_incident
  UNIQUE (tenant_id, incident_id);

ALTER TABLE aiops.evidence ADD COLUMN tenant_id text;
ALTER TABLE aiops.evidence ADD CONSTRAINT uq_evidence_tenant_evidence
  UNIQUE (tenant_id, evidence_id);
```

Après backfill et validation, ajouter des références composites :

- `run_events(tenant_id, run_id) → runs(tenant_id, run_id)`
- `gates(tenant_id, run_id) → runs(tenant_id, run_id)`
- `command_receipts(tenant_id, run_id) → runs(tenant_id, run_id)`
- `execution_receipts`, `run_checkpoints`, `demo_artifacts` et `run_stage_state` → Run du même tenant
- `incidents(tenant_id, service_id) → twin_nodes(tenant_id, node_id)` lorsque le service est une instance tenant
- `twin_edges` : FK composites distinctes sur source et target, toutes deux dans le même tenant
- `twin_facts`, `observations` et `impact_assessments` : FK composites vers nœud, Evidence, Run et Incident du même tenant.

Remplacer les contraintes globales d’idempotence par des contraintes tenant-scoped, par exemple `UNIQUE(tenant_id, idempotency_key)` et `UNIQUE(tenant_id, external_id)`. La déduplication Evidence doit au minimum être `(tenant_id, source, payload_hash)`, jamais globale entre tenants.

Les PK globales existantes peuvent être conservées dans la première migration pour limiter les ruptures, mais les FK composites doivent devenir la garantie relationnelle du scope. Toute suppression d’ancienne contrainte unique doit attendre l’inventaire des consommateurs et une migration contrôlée.

Le hash actuel Evidence couvre uniquement `payload`. Il faut distinguer `payload_sha256` et un `envelope_sha256` canonique couvrant les champs pertinents (tenant, IDs Run/Incident, source/issuer, claim, confiance, timestamps, provenance, payload, version de schéma). La signature de l’émetteur doit lier l’enveloppe complète. Le hash seul n’authentifie pas l’émetteur.

## 5. RLS et accès PostgreSQL

Activer RLS sur toutes les tables tenant-owned, avec `ENABLE ROW LEVEL SECURITY` et `FORCE ROW LEVEL SECURITY`, politiques restrictives pour SELECT/INSERT/UPDATE/DELETE et rôle applicatif non propriétaire, sans `BYPASSRLS`.

Le scope doit être défini dans chaque transaction via un helper unique qui exige un principal vérifié et utilise `SET LOCAL` (jamais un état de session persistant dans un pool). Le helper doit échouer si tenant absent, acteur absent ou service sans scope autorisé. Les jobs asynchrones doivent reconstruire le contexte à partir d’un message de service authentifié, pas d’un tenant arbitraire stocké dans un payload.

**Limite importante :** un GUC PostgreSQL tel que `app.tenant_id` est une défense en profondeur, pas une frontière cryptographique si un rôle DB compromis peut librement le modifier. Il faut donc combiner RLS, rôles distincts et privilèges minimaux, identité de service, requêtes paramétrées, absence de rôle propriétaire/BYPASSRLS dans les workloads et tests de non-contournement. Documenter explicitement le modèle de menace.

Les métriques globales ne doivent exposer que des agrégats autorisés et non ré-identifiants. Les endpoints de santé peuvent rester accessibles sans données métier.

## 6. Contrats API

- Le tenant n’est pas accepté comme champ d’autorité dans les corps `RunIn`, `IncidentIn`, Evidence ou commandes.
- Les handlers dérivent tenant et actor de `RequestPrincipal`, puis propagent un contexte interne signé/typé.
- Recherche Evidence : tenant implicite obligatoire ; `run_id` ne filtre qu’à l’intérieur de ce tenant. Aucun endpoint « list all tenants » dans les APIs ordinaires.
- Lecture par ID : recherche tenant-scoped ; retourner 404 pour une ressource hors scope afin de limiter l’énumération.
- Création Evidence : vérifier que Run et Incident appartiennent au tenant, que l’émetteur est autorisé pour la source et que la provenance est authentifiée ; ne pas accepter `tenant_id` fourni par l’appelant.
- Core vérifie les FK et l’appartenance tenant de chaque Evidence ID avant de l’associer à un Run/Event/Gate.
- Les réponses, erreurs, logs et traces ne doivent pas divulguer l’existence d’IDs d’un autre tenant.

## 7. Migration progressive sans « tenant par défaut »

1. **Inventaire et gel du contrat** : inventorier tous les producteurs/consommateurs SQL et les appels interservices ; établir les identités de service et le mapping des tenants à partir d’une source d’autorité externe.
2. **Expand** : ajouter colonnes tenant nullable et index non bloquants ; ne pas mettre de valeur par défaut partagée.
3. **Backfill contrôlé** : rattacher uniquement les lignes dont le tenant peut être établi à partir d’un registre fiable. Les lignes ambiguës vont dans une zone de quarantaine non accessible aux tenants ordinaires. Ne pas déduire le tenant de JSON non authentifié.
4. **Dual validation** : les nouvelles écritures doivent avoir un principal vérifié et un tenant ; les lectures legacy restent bloquées ou limitées à un opérateur de migration audité.
5. **Contraintes** : ajouter unique composites, FK composites et contrôles de cohérence ; valider les références orphelines/croisées.
6. **RLS** : activer RLS puis FORCE RLS table par table après tests sous le rôle applicatif réel et sous les rôles d’administration.
7. **NOT NULL** : rendre tenant obligatoire après couverture complète, et seulement après preuve que les anciens producteurs ont été migrés.
8. **Retrait legacy** : supprimer les chemins sans principal, les clés globales d’idempotence et les appels Evidence non scopés après période d’observation et plan de rollback.

Aucun `DEFAULT 'tenant-1'`, aucun tenant déduit du header client, aucun backfill arbitraire et aucun basculement big-bang.

## 8. Qualification obligatoire avant activation

Tests contractuels et d’intégration sous plusieurs tenants A/B :

- lecture Evidence/Run/Incident/Twin d’un autre tenant : 404/deny, aucune fuite de payload, hash, nom ou existence ;
- création et rattachement cross-tenant : rejet avant toute écriture ;
- collision d’IDs externes et idempotency keys entre A/B : indépendance sans écrasement ;
- Evidence refs étrangères, Run/Incident mismatched, graph Twin cross-tenant : rejet ;
- tenant absent, tenant client falsifié, acteur non autorisé, mauvais issuer/audience, token expiré/révoqué, mauvais service : fail-closed ;
- réutilisation de connexions poolées et transactions rollback : aucun contexte tenant résiduel ;
- jobs Temporal redémarrés, retries, outbox/inbox, backup/restore : scope préservé et auditable ;
- RLS testé avec rôle applicatif non propriétaire, rôle Worker, rôle Evidence, rôle migration et rôle d’administration ; aucun rôle applicatif avec BYPASSRLS ;
- migration d’une base représentative : orphelins, données ambiguës, contraintes et rollback ;
- audit de logs/traces/metrics pour absence de fuite inter-tenant.

Les tests doivent inclure des preuves négatives et une exécution réelle sur PostgreSQL. Des tests unitaires isolés ne qualifient pas RLS.

## 9. Ordre de réalisation recommandé

1. Stabiliser et reviewer #1208 (auth interne Evidence) sans la confondre avec l’isolation tenant.
2. Définir et implémenter l’identité de service et le résolveur serveur tenant/actor.
3. Ajouter un socle de migration relationnelle et les FK composites Run/Incident/Evidence.
4. Introduire RLS et le helper de contexte transactionnel, avec tests PostgreSQL cross-tenant.
5. Scoper APIs Core/Evidence/Twin et les clients internes.
6. Propager un contexte de service authentifié dans Policy, Temporal et Worker.
7. Brancher le vérificateur de contexte #1204 seulement après résolution Evidence fiable, cycle de vie des clés et anti-rejeu atomique.
8. Requalifier les parcours DEMO/LAB ; conserver LIVE désactivé jusqu’à une revue de sécurité distincte.

## 10. État des PR concurrentes au 2027-01-01

- #1208 porte l’auth Bearer interne Evidence ; ouverte, draft, non fusionnée à l’inspection.
- #1204 fournit un contrat de vérification d’enveloppe signé, sans intégration aux services.
- #1206/#1207 portent des extensions Twin/GAMMA et des relectures de données synthétiques ; leurs descriptions ne déclarent pas de changement au modèle d’identité ou à l’isolation tenant.
- #1198 poursuit le NOC/GAMMA et ses preuves UI/telemetry ; ce travail ne remplace pas un contrôle d’accès côté serveur.

Avant toute implémentation, rebaser ce plan sur les HEAD réels des PR actives et vérifier leurs changements de schéma et de contrats. Cette note est une conception, pas une déclaration de qualification ou de conformité.
