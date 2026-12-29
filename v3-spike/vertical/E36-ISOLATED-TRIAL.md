# E36 — zero-input isolated catalogue qualification

Base: 6899e226005ea576916b9b80742a300fe058034a.

## Scope

The deployed Core authenticates against one configured internal identity. E36's existing identity differs from Enterprise's. This trial deliberately does not extract, copy or rotate Enterprise credentials. It reuses the locally installed Gamma, Core and PostgreSQL image IDs and the existing schema, creates a new internal Docker network and fresh database, provisions random credentials locally, and seeds one synthetic DEMO incident. Only Gamma joins the existing E36 LLM network. No production authorization, host port, Enterprise data or backend attachment is requested.

Run from the checked-out branch on the LAB host where those image/container references exist:

```sh
cd v3-spike/vertical
python3 -B e36_isolated_trial.py
```

No interactive input or environment token is required. Do not execute the old operator-token trial for this qualification. The existing active containers are not replaced. Temporary resources are labelled individually per run, and cleanup is attempted on failure as well as success.

## Evidence and gate

Local Python orchestration unit tests: 3 PASS using actual repository backend imports, mocked Docker and probe calls. These prove command construction, separate generated identity, no host port/Enterprise network attachment, refusal handling and cleanup ordering; they do not prove Docker runtime behavior.

Expected runtime marker: `E36_ISOLATED_CATALOG_TRIAL_PASS`, only after the actual isolated Core accepts the newly provisioned Gamma identity, rejects an unauthenticated catalogue request, the synthetic row is visible through Gamma, DGX/Qwen inventory/runtime checks pass, and the Enterprise reference remains healthy. Docker runtime execution and actual model inference have not been performed in this workspace.

Enterprise real-catalogue integration remains unqualified. A separate explicitly authorized read-only identity mechanism is needed for that boundary; a synthetic trial must not be reported as a live Enterprise catalogue qualification. Production remains DENY. Retain the old models until Enterprise convergence is qualified.

## Hardened runtime gate

The candidate refuses a non-rootless daemon, attaches the existing LLM network before starting Gamma, compares the exact synthetic run and incident IDs and full bounded catalogue between the Core relay and Gamma, and requires `production_authorized=false` and `operational_decision=DENY`. Label-scoped resource discovery must return empty after cleanup before PASS. The local orchestration and projection tests now pass 9/9 with mocked Docker/HTTP transports; the actual installed runtime remains unqualified.

The existing E36 advisory CI also runs a real source Core on disposable PostgreSQL (no OCI build), checking missing/wrong/generated identity and the canonical readback. The source qualification is distinct from the installed OCI/Enterprise integration gate.

## E36.2 — Candidat LAB conservé sur demande

Sans option, la commande reste temporaire. Depuis v3-spike/vertical sur un checkout dédié et immuable, lancer `python3 -B e36_isolated_trial.py --install` une seule fois par candidat. Chaque appel crée un ensemble distinct avec ses propres identifiants. Le marqueur E36_ISOLATED_INSTALLED donne le label à conserver. En cas d’échec avant validation, le script tente de supprimer les ressources du candidat. Après interruption, retrouver le label avec `docker --context rootless ps -a --filter label=aiops.e36.trial`.

Pour supprimer définitivement les trois conteneurs, leurs volumes anonymes et le réseau dédié, lancer `python3 -B e36_isolated_trial.py --remove LABEL` avec le label exact. Le réseau LLM partagé reste en place.

Aucun port publié. Les sources sont montées depuis le checkout. Les secrets générés sont visibles aux administrateurs Docker. Pas de redémarrage automatique ni de conservation de l’audit tmpfs après arrêt. Cette installation sert à la recette synthétique, sans accès au catalogue Enterprise. L4 HOLD / PROD DENY.

Tests locaux avec transports simulés : `python3 -B -m unittest -v test_e36_isolated_trial` (13 tests). Qualification Docker réelle en attente.

## E36.3 — Parcours Chromium HD sur sources

Sur la branche lab/e36-core-gamma-hd-36b5d440, le job core-postgres-source démarre Core et GAMMA en boucle locale. Il vérifie les refus HTTP, compare le catalogue lu par Chromium à celui de Core puis sélectionne le Run synthétique en 1920 × 1080. Le marqueur E36_GAMMA_CORE_POSTGRES_HD_PASS couvre la sélection, sans ouverture du dossier, inférence ni action Worker. La recette des conteneurs installés reste distincte.

## E36.4 — Dossier HD

Le job core-postgres-source ajoute Twin et Evidence sur boucle locale. Chromium ouvre le dossier sélectionné. Le contrôle lie le Run, l’incident, la preuve et sa somme SHA-256 à deux nœuds synthétiques de profondeurs 0 et 1. RCA UNKNOWN et Policy DENY restent obligatoires. Cette recette sur sources ne qualifie ni l’OCI installé ni une inférence réelle.
