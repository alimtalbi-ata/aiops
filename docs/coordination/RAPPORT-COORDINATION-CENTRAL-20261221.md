# Rapport de coordination CENTRAL — AIOps V3

**Date :** 2026-12-21  
**Auteur :** agent CENTRAL (Foreman / Discovery / Product Owner)  
**Dépôt :** github.com/alimtalbi-ata/aiops  
**Branche de convergence :** `v3-spike/central-integration` → `138bb53b75fbc7a50d7a7df72713743ea9f41c6f` (référence distante, voir `AIOPS-V3-CURRENT.md`)  
**Worktree cible :** `~/ai-factory/worktrees/central` (détaché @ `138bb53b7`, propre)  
**Statut qualification :** L4 HOLD / production DENY (pas de preuve de qualification complète)  
**Fichier :** `docs/coordination/RAPPORT-COORDINATION-CENTRAL-20261221.md`

---

## 1. Objectif

Produire un rapport de coordination versionnable (preuves, priorités, dépendances, critères de validation, prochaines actions) pour préparer les missions des équipes GAMMA, Incidents IA, Integration et Recette, sans push, merge, déploiement ni modification du runtime actif.

---

## 2. État des lieux — preuves vérifiées

### 2.1 Référentiel et branche de convergence

| Élément | Valeur | Preuve |
|---|---|---|
| Dépôt distant | `alimtalbi-ata/aiops` (public) | `git fetch origin` OK sur `~/ai-factory/aiops` |
| Branche de convergence | `v3-spike/central-integration` (absente en local) | `AIOPS-V3-CURRENT.md` ligne 6 : `138bb53b7 refs/heads/v3-spike/central-integration` |
| SHA convergence | `138bb53b75fbc7a50d7a7df72713743ea9f41c6f` | `git rev-parse HEAD` des worktrees central/gamma/incidents/integration/recette |
| Ancêtre de `main` ? | NON | `merge-base --is-ancestor 138bb53b7 main` → NON |
| Ancêtre de central ? | OUI (c'est le HEAD) | travailtree central @ `138bb53b7` |

### 2.2 Worktrees des équipes (état au 2026-12-21)

| Worktree | SHA | Branche | État |
|---|---|---|---|
| central | `138bb53b7` | détaché | propre |
| gamma | `138bb53b7` | détaché | propre (même base que central) |
| incidents | `138bb53b7` | détaché | propre (même base que central) |
| integration | `138bb53b7` | détaché | propre (même base que central) |
| recette | `138bb53b7` | détaché | propre (même base que central) |
| demo | `81f81e67` | `feat/v3-demo-lab-oci-addon-20261220` | propre (avance sur Demo) |

**Constat :** les équipes GAMMA, Incidents IA, Integration et Recette partagent **toutes la même base `138bb53b7`**. Aucune n'a encore avancé sur une branche propre. Seul le Demo a une avance (`81f81e67`, PR #1136).

### 2.3 Pull requests ouvertes (source : `AIOPS-V3-CURRENT.md` + `pull-requests.json`)

| PR | Titre | SHA head | Base | Équipe | État |
|---|---|---|---|---|---|
| #1140 | feat(oci): converge signed Enterprise Grafana with immutable GAMMA HTML readback | `7b3b9c0b` | `grafana-command-center-convergence-20261220` | Integration / Enterprise | OPEN, draft |
| #1139 | docs(integration): coordinate Enterprise GAMMA Grafana and optional Demo convergence | `60324e42` | — | Integration | OPEN |
| #1138 | design(ux): refonte GAMMA NOC, investigation IA et parcours incident | `6ecdd10d` | `lab/e17-current-pin-gate-20261220` | GAMMA | OPEN, draft |
| #1137 | docs(ADR): Enterprise OCI autonomous core; Demo OCI optional adapter | `3e1d4a49` | — | Integration | OPEN |
| #1136 | feat: offline Demo LAB storage addon first increment | `81f81e67` | `lab/e17-current-pin-gate-20261220` | Demo | OPEN |
| #1135 | docs: inventory existing Demo LAB Bench Simulation assets | `13991c3a` | — | Demo | OPEN |
| #1134 | feat(observability): converge Grafana command center | `dbc80b11` | — | GAMMA / Integration | OPEN |
| #1132 | fix(e17): retain Grafana companion failure witness | `a80696ed` | — | GAMMA / E17 | OPEN |
| #1130 | [LAB][Convergence] Réconcilier produit OCI signé et train GAMMA | `a48a29d7` | `lab/enterprise-source-convergence-20261220` | Integration / Enterprise | OPEN |
| #1129 | fix(lab): bind mounts de mesures accessibles non-root | `6255da31` | — | LAB / Demo | OPEN |
| #1128 | fix(gamma): ouvrir la chronologie du Run | `f92c0f11` | — | GAMMA | OPEN |
| #1127 | fix(lab): conserver preuves GAMMA/Temporal | `1187e7c1` | — | GAMMA / Recette | OPEN |
| #1126 | fix(gamma): ouvrir directement Verify E17 | `0177dbe3` | — | GAMMA | OPEN |
| #1125 | fix(lab): exporter captures natives E17 GAMMA/Temporal | `60d20b9f` | — | GAMMA / Recette | OPEN |
| #1124 | feat(gamma): expliquer état symptôme simulé SAN/NAS | `b77555fc` | — | GAMMA | OPEN |
| #1123 | fix(worker): align deployment ID validation with Temporal | `0414e6ed` | — | Incidents IA / Worker | OPEN |
| #1122 | fix(gamma): restore retained NovaShop replay navigation | `6c8ae86e` | — | GAMMA | OPEN |
| #1114 | LAB: isolate receiver failure diagnostics | `feb94069` | — | Incidents IA | OPEN |
| #1111 | Restore historical Enterprise proxy Verify | `32e5bd9e` | — | Incidents IA | OPEN |
| #1107 | feat(gamma): expose multidomain LAB scenario catalogue | `c5e7d845` | — | GAMMA | OPEN |
| #1105 | test(gamma): converge desktop Learn on qualified OCI receiver | `d3b5c1cf` | — | GAMMA / Recette | OPEN |
| #1103 | test(gamma): reconcile desktop Learn recipe | `a6fa7d6f` | — | GAMMA / Recette | OPEN |
| #1102 | ci(oci): converge qualified GAMMA cold transport | `0cb6ca31` | — | Integration / GAMMA | OPEN |
| #1100 | test(gamma): aligner recette Learn sur parcours desktop | `8b1d551b` | — | GAMMA / Recette | OPEN |
| #1098 | fix(gamma): traduire métriques et abstentions revue IA | `aa3ba289` | — | GAMMA | OPEN |
| #1068 | [LAB][E34] Convergence recette physique S3 sur PostgreSQL/Temporal | `2b4eede2` | — | Recette / Demo | OPEN |
| #1067 | [LAB][E34] Convergence Temporal sur recette PostgreSQL | `ab5abf26` | — | Recette / Demo | OPEN |
| #1148 | docs(demo): auditer admission canonique 42 scénarios Storage | `f65083e6` | `fix/demo-storage-simulator-key-20261221` | Demo / Recette | OPEN |
| #1149 | feat(demo): jouer scénarios Storage et collecter reçus | `60b8d80c` | `fix/demo-storage-simulator-key-20261221` | Demo / Recette | OPEN |
| #1150 | fix(demo): identify failed Storage play operation safely | `2ebf5c92` | `fix/demo-storage-simulator-key-20261221` | Demo / Recette | OPEN |

**Total :** 19 PR ouvertes (liste `pull-requests.json`), dont la majorité des drafts créées les 20-21/12.

### 2.4 État des CI (source : `ci-runs.json` + `AIOPS-V3-CURRENT.md`)

| SHA concerné | Workflows | État |
|---|---|---|
| `138bb53b7` (convergence central) | aucun run (`total_count: 0`) | **pending** — pas de CI exécutée |
| `d4c0baef` (ancienne base central-integration) | aucun run (`total_count: 0`) | **pending** |
| `7b3b9c0b` (Enterprise signé, PR #1140) | aucun run (`total_count: 0`) | **pending** |
| `81f81e67` (Demo, PR #1136) | quality gates success ; POC kit static success ; 3 clean LAB kit installs success ; **Demo LAB offline addon success** | verte partielle (run 50845678558) |
| `2ebf5c92` (PR #1150) | quality gates success ; **Demo LAB offline addon FAILURE** (run 50906084049) | **échec récurrent** |
| `5e069dd4` (GAMMA #1138 recette visuelle) | CI #50662268710 SUCCESS | verte, mais **précède le HEAD `1a906041`** — recette à renouveler |

**Preuve blocage Demo (PR #1150, `demo-storage-failure.log`, ligne 317) :**
```
Demo scenario interrupted: RUN-8554D896C2C79280; inspect before retry
(create: CalledProcessError(exit=1))
```
Le scénario de création du stockage Demo échoue au démarrage. Le SHA candidat `2ebf5c92` est en échec récurrent sur le workflow "V3 Demo LAB offline addon".

---

## 3. Blocages prioritaires (classés)

### B1 — Démo Storage : création en échec (bloquant Recette + Demo)
- **Preuve :** `demo-storage-failure.log` (PR #1150, SHA `2ebf5c92`) : `create: CalledProcessError(exit=1)` au RUN `8554D896C2C79280`.
- **Conséquence :** la PR #1150 (fix stockage) ne peut être validée ; les PR #1148/#1149 (audit + reçus) en dépendent.
- **Propriétaire :** Demo / Recette.

### B2 — Branche de convergence sans CI verte (bloquant toutes les équipes)
- **Preuve :** `138bb53b7`, `7b3b9c0b`, `d4c0baef` → statut CI `pending`, `total_count: 0`. Aucun run exécuté sur les SHAs de convergence.
- **Conséquence :** impossible de fusionner ou de qualifier quoi que ce soit sur la branche de convergence sans CI verte.
- **Propriétaire :** CENTRAL / Integration.

### B3 — Recette visuelle GAMMA périmée (bloquant GAMMA)
- **Preuve :** PR #1138 : CI #50662268710 SUCCESS sur `5e069dd4`, mais ce PASS **précède le HEAD `1a906041`**. Nouvelle recette nécessaire sur le HEAD.
- **Conséquence :** la refonte UI GAMMA n'a pas de preuve de recette à jour.
- **Propriétaire :** GAMMA.

### B4 — Runtime non qualifié (L4 HOLD)
- **Preuve :** `manifests/MANIFEST.json` → `"runtime_qualified": false`. Contraintes `AIOPS-V3-CURRENT.md` : L4 HOLD / production DENY.
- **Conséquence :** aucun déploiement, aucune mise en production autorisée.
- **Propriétaire :** CENTRAL / toutes les équipes.

### B5 — 50 PR ouvertes empilées sur des bases hétérogènes (risque de conflits)
- **Preuve :** 19 PR listées, bases variées (`grafana-command-center-convergence`, `lab/e17-current-pin-gate`, `fix/demo-storage-simulator-key`, etc.), majorité des drafts.
- **Conséquence :** risque de conflits de branches et de doublons ; pas de revue croisée organisée.
- **Propriétaire :** CENTRAL.

---

## 4. Dépendances inter-domaines

```mermaid
flowchart TD
    Demo[Demo #1136 addon storage] -->|dépend| DemoFix[Demo #1150 fix stockage play]
    DemoFix -->|bloque| DemoAudit[Demo #1148 audit 42 scénarios]
    DemoAudit -->|alimente| DemoReceipt[Demo #1149 reçus scénarios]
    DemoReceipt -->|fournit preuves à| Recette[Recette #1067/#1068 E34]
    
    Enterprise[Enterprise #1130 OCI signé] -->|base| Grafana[Integration #1140 Grafana+GAMMA]
    Grafana -->|consomme| GammaUX[GAMMA #1138 refonte UI]
    GammaUX -->|nécessite recette à jour| GammaRecette[GAMMA recette desktop Learn #1100/#1105]
    
    Worker[Incidents IA #1123 Worker/Temporal ID] -->|alimente| RecetteTemp[Recette #1067 Temporal PostgreSQL]
    Receiver[Incidents IA #1114 receiver diagnostics] -->|alimente| Core[Core / Verify]
    
    Convergence[Branche v3-spike/central-integration 138bb53b7] -->|CI pending| Toutes[Toutes les équipes]
```

- **Demo → Recette :** les reçus storage (#1149) et l'audit (#1148) sont nécessaires aux recettes E34 (#1067, #1068).
- **Integration → GAMMA :** #1140 consomme #1138 (HTML readback) ; #1138 a besoin d'une recette visuelle à jour.
- **Incidents IA → Recette :** Worker/Temporal (#1123) et receiver diagnostics (#1114) alimentent les recettes E34.
- **Toutes → Convergence :** aucune merge n'est possible tant que la CI de `138bb53b7` est `pending`.

---

## 5. Plan de missions par équipe

### 5.1 GAMMA (UI / parcours opérateur / Learn)
| Mission | PR liée | Critère de validation | Preuve attendue |
|---|---|---|---|
| Recette visuelle à jour sur HEAD | #1138 | CI Chromium PASS sur `1a906041` (HEAD), captures 1920×1080 + 1440×900 revues | artefact CI lié au SHA HEAD |
| Navigation Run + Verify direct | #1126, #1128 | ouverture chronologie du Run, Verify E17 depuis dossier opérateur | tests backend conservés |
| Captures natives E17 GAMMA/Temporal | #1125, #1127 | export preuves lié au Run, indépendance console | preuve d'export |
| Symptôme simulé SAN/NAS | #1124 | explication état par révision | rapport symptôme |
| Learn desktop sur OCI qualifié | #1100, #1105, #1103 | recette Learn alignée desktop, OCI receiver qualifié | recette Learn verte |

**Propriétaire :** équipe GAMMA. **Bloquant :** B3 (recette périmée), B2 (CI convergence pending).

### 5.2 Incidents IA (Worker / Temporal / receiver / Verify)
| Mission | PR liée | Critère de validation | Preuve attendue |
|---|---|---|---|
| Validation ID déploiement avec Temporal | #1123 | alignement identifiant déploiement / workflow Temporal | contrat ID vert |
| Diagnostics receiver failure | #1114 | isolation + régression test receiver | tests receiver verts |
| Restauration Verify proxy Enterprise | #1111 | implémentation Verify historique restaurée | CI Verify verte |

**Propriétaire :** équipe Incidents IA. **Bloquant :** B2 (CI convergence pending).

### 5.3 Integration (convergence Enterprise/GAMMA/Demo, ADR)
| Mission | PR liée | Critère de validation | Preuve attendue |
|---|---|---|---|
| Convergence Grafana Enterprise + GAMMA | #1140 | 2 fichiers, readback HTML SHA immuable, pas de replay Enterprise | CI #1140 verte sur `7b3b9c0b` |
| Matrice de convergence | #1139 | document actualisé Enterprise/GAMMA/Demo | PR #1139 à jour |
| ADR frontière Enterprise/Demo | #1137 | Enterprise autonome, Demo optionnel, pas de dépendance Enterprise→Demo | ADR validé |
| Convergence OCI signé + GAMMA | #1130 | produit OCI signé réconcilié train GAMMA sans réécrire preuves | preuve de réconciliation |
| Cold transport GAMMA qualifié | #1102 | transport cold qualifié sur receiver réconcilié | CI cold transport verte |

**Propriétaire :** équipe Integration. **Bloquant :** B2 (CI convergence pending), B5 (bases hétérogènes).

### 5.4 Recette (E34 / Temporal / PostgreSQL / validation indépendante)
| Mission | PR liée | Critère de validation | Preuve attendue |
|---|---|---|---|
| Convergence Temporal PostgreSQL | #1067 | recette Temporal sur PostgreSQL convergente | CI E34 verte |
| Convergence physique S3 → PostgreSQL | #1068 | recette physique S3 réconciliée | CI E34 verte |
| Audit admission 42 scénarios Storage | #1148 | audit canonique des 42 scénarios | audit documenté |
| Reçus scénarios Storage | #1149 | reçus observés 8 scénarios / 32 signaux | reçus collectés |
| Fix stockage play | #1150 | scénario création ne plante plus (exit 0) | log sans `CalledProcessError` |

**Propriétaire :** équipe Recette. **Bloquant :** B1 (stockage création en échec), B2 (CI convergence pending).

---

## 6. Critères de validation (GO L4)

Le GO L4 exige (selon CLAUDE.md) : installation, IA réelle multifamille, Policy, Worker Temporal, Verify mesuré, Learn persistant, escalade, GAMMA, restauration, validation indépendante D, intégration CENTRAL.

Critères concrets issus de ce rapport :

1. **CI verte sur la branche de convergence** `v3-spike/central-integration` (`138bb53b7`) — résout B2.
2. **Stockage Demo création en succès** (exit 0) — résout B1, débloque #1148/#1149.
3. **Recette visuelle GAMMA à jour** sur HEAD `1a906041` — résout B3.
4. **Runtime qualifié** (`runtime_qualified: true`) — résout B4, lève L4 HOLD.
5. **Preuves par équipe** : recettes E34, Learn, Verify, Worker/Temporal, captures GAMMA, reçus storage.

---

## 7. Prochaines actions (priorité)

1. **[CENTRAL]** Créer/pointer la branche `v3-spike/central-integration` sur `138bb53b7` et déclencher la CI pour obtenir un état vert (résout B2). — pas de push, pas de merge.
2. **[Demo/Recette]** Corriger l'échec `create: CalledProcessError(exit=1)` du stockage Demo sur `2ebf5c92` (PR #1150) — priorité absolue, résout B1.
3. **[GAMMA]** Renouveler la recette visuelle sur le HEAD `1a906041` (PR #1138) — résout B3.
4. **[Integration]** Finaliser #1140 (CI sur `7b3b9c0b`), #1139 (matrice), #1137 (ADR).
5. **[Toutes]** Nettoyer les 50 PR ouvertes : identifier doublons, fermer les obsolètes, organiser les revues croisées (max 3 PR d'intégration ouvertes simultanément).
6. **[CENTRAL]** Consolider les preuves et mettre à jour ce rapport à chaque itération.

---

## 8. Limites et restrictions respectées

- Aucun push, merge, déploiement, ni modification du runtime actif (commit local uniquement si nécessaire).
- Pas de modification de `main`, `LIVE`, `INT07`, des hôtes existants, des ports 7770/7777/7790, des crons, secrets ou données clients.
- Maximum 3 PR d'intégration ouvertes simultanément.
- L4 HOLD / production DENY tant que les preuves manquent.
- Pas de lancement des autres agents depuis ce rapport.
- Tous les travaux réutilisent les OCI et composants existants ; aucune image reconstruite sans justification technique.

---

## 9. Preuves référencées

- `~/ai-factory/context/AIOPS-V3-CURRENT.md` — branche convergence, PR, CI, contraintes.
- `~/ai-factory/context/ci-runs.json` — état des CI par SHA.
- `~/ai-factory/context/pull-requests.json` — liste des 19 PR ouvertes.
- `~/ai-factory/context/evidence/demo-storage-failure.log` — blocage stockage Demo (ligne 317).
- `~/ai-factory/context/evidence/pr-1140.json`, `pr-1136.json`, `pr-1138.json` — corps des PR clés.
- `~/ai-factory/worktrees/central/manifests/MANIFEST.json` — `runtime_qualified: false`.
- `~/ai-factory/aiops` (fetché) — dépôt distant, branche `main` @ `779daff6`.

---

**SHA de ce rapport :** à calculer après commit local.  
**Prochaine révision :** après résolution de B1 (stockage Demo) et B2 (CI convergence).
