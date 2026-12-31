# AIOps V3 — consolidation des forks : télémétrie, Twin, Demo et Bench

**Date de l'inventaire :** 2026-12-31  
**Base examinée :** `alimtalbi-ata/aiops@af660332c6e5909ab178efed67da65dc06989623` (`main`)  
**Nature :** décision de portage et matrice de convergence ; aucune qualification de production n'est revendiquée.

## Décision

Conserver le code canonique AIOps V3 comme socle. Réutiliser sélectivement les contrats, invariants et idées de la branche `AIOPS_GAMMA`, mais **ne pas importer son backend, son schéma de données ni sa console comme deuxième plateforme**.

La revue de `main` montre que plusieurs capacités visées existent déjà dans AIOps : services Twin et Evidence, observations mesurées, calcul d'impact, parcours DEMO/REPLAY, pipeline Worker/Policy et gouvernance de benchmark. La valeur de Gamma est donc principalement une source de scénarios de tests, de contrats d'échange et d'améliorations ciblées de l'expérience Demo/Twin/Bench.

## Inventaire AIOps existant

Les éléments suivants ont été retrouvés dans l'arbre de `main` :

- `app/twin/main.py` : API du Twin, graphe, impact et lecture temporelle.
- `app/evidence/main.py` : service Evidence et persistance.
- `app/shared/v3_measured_observations.py` : projection d'observations mesurées LAB depuis des preuves liées au Run/incident, avec contrôle d'intégrité et rejeu.
- `app/shared/v3_measured_impact.py` : calcul d'impact mesuré LAB, avec état métier UNKNOWN et absence d'autorisation de production.
- `docs/architecture/AIOPS2-AI-BENCHMARK-BASELINE-2026-10-30.md` et `docs/benchmarks/2026-10-30-ci-deterministic-ai-baseline.md` : gouvernance et limites du benchmark déterministe.
- `v3-spike/contracts/` et `v3-spike/kit/` : contrats d'attestation, snapshots, bindings, tenant convergence et outillage LAB.

Ces fichiers ne sont pas déclarés « production-ready » par leur seule présence. Cette liste indique où adapter une contribution, pas une preuve d'exécution ou de qualification.

## Sources Gamma examinées

Dépôt : [AIOPS_GAMMA](https://github.com/alimtalbi-ata/AIOPS_GAMMA)

- [PR #1 — socle FastAPI/PostgreSQL/OpenSearch](https://github.com/alimtalbi-ata/AIOPS_GAMMA/pull/1), HEAD `8ae612180e4ba263cbbff67da053744c16460a02`, 303 fichiers annoncés, draft.
- [PR #10 — console et AI Intelligence](https://github.com/alimtalbi-ata/AIOPS_GAMMA/pull/10), HEAD `3b200d43bfda204b8da06b625011e0b462a90a69`, draft.
- [PR #12 — qualification intégrée](https://github.com/alimtalbi-ata/AIOPS_GAMMA/pull/12), HEAD `90f53c4bc141844fa280e849cc3a2086cbce89f3`, 322 fichiers annoncés, draft, description NO-GO.

Les modules suivants ont été lus sur la branche `feat/gamma-ux-integrated-qualification` de #12 : `unified_telemetry.py`, `telemetry_correlation.py`, `telemetry_evidence_graph.py`, `telemetry_rca_analyst.py`, `telemetry_rca_critic.py`, `telemetry_copilot.py` et `telemetry_human_review.py`.

Leur implémentation se présente explicitement comme une preview offline : observations non authentifiées, relations temporelles non causales, absence de persistance, absence d'invocation de modèle et absence d'autorisation de remédiation. Ces garde-fous sont utiles à préserver. Ils ne constituent pas une intégration de télémétrie réelle ni une qualification de l'analyste/critic.

## Matrice de portage

| Capacité observée dans Gamma | Destination AIOps V3 | Décision |
|---|---|---|
| Normalisation des observations et horodatages | `app/shared/v3_measured_observations.py` et contrats d'ingestion existants | Adapter les validations utiles ; ne pas créer un deuxième modèle d'observation concurrent. |
| Grants tenant/ressource et bindings de service explicites | Core / boundary / contrats de tenant et de Twin | Réutiliser comme exigences de tests et de contrat. Les grants doivent être construits côté serveur, jamais acceptés du payload. |
| Corrélation temporelle Sentinel/ArgusLM | Twin + Evidence + Demo | Candidat Demo/Twin uniquement après authentification des sources, mapping de ressources qualifié, fraîcheur et isolation tenant. Une proximité temporelle reste une relation candidate, jamais une causalité. |
| Graphe d'évidence | Service Evidence et graphe Twin existants | Réutiliser l'idée de nœuds d'observation et de références ; ne pas transformer une arête de corrélation en preuve causale. |
| Analyst / Critic déterministes | Pipeline Analyst/Critic existant et benchmark AIOps | Réutiliser les contrôles d'abstention et les listes de vérifications. Ne pas importer une deuxième chaîne RCA ni présenter ces previews comme inférence de modèle. |
| Copilot à intentions bornées | Portal / parcours de démo existants | Réutiliser les intents fermés et les citations de contexte dans le parcours Demo, sans nouvel endpoint d'autorité. |
| Revue humaine liée à un digest | Contrats HITL / Policy / Evidence existants | Réutiliser le principe de snapshot immuable et de digest. Une preview non persistée n'est pas une approbation HITL réelle. |
| Console Gamma et backend complet | Portal, Twin, Evidence et services AIOps | Ne pas importer en bloc : risque de double architecture, double source de vérité et duplication de sécurité. |

## Séparation des domaines

### Plateforme Enterprise

À reprendre comme exigences ou tests, après adaptation aux contrats canoniques :

1. Identité de service et authentification de la source.
2. Autorisation acteur → tenant → ressource → incident vérifiée côté serveur.
3. Liaison vérifiable entre observation, source, Run, incident et Evidence.
4. Fraîcheur, horodatage, idempotence, anti-rejeu et intégrité.
5. Tests négatifs inter-tenant, source non authentifiée, ressource non mappée et observation périmée.

Aucun code de connecteur Sentinel/ArgusLM ne doit être activé sur la seule base de ces previews. Aucune modification du chemin LIVE, de Policy ou du Worker n'est proposée dans cette consolidation.

### Demo / Twin

Portage possible en tranche isolée :

- affichage d'observations normalisées ;
- relations de proximité temporelle clairement étiquetées `UNVERIFIED` ;
- graphe d'observations avec références Evidence ;
- filtres de fraîcheur et compteurs d'éléments exclus ;
- explication des hypothèses alternatives et des vérifications requises.

Les parcours doivent rester DEMO/LAB, avec données synthétiques ou fixtures identifiées. Pas de nouvelle persistance ni d'effet sur les nœuds canoniques du Twin sans contrat dédié.

### Bench

Portage possible :

- cas adversariaux de données périmées, contradictoires, non mappées et inter-tenant ;
- mesure de la couverture, des abstentions, des omissions et des candidats tronqués ;
- distinction explicite entre fixture déterministe, exécution de modèle et résultat noté par humain ;
- conservation de la provenance dataset, modèle, prompt, version de code et artefacts.

Les dépôts OpenRCA/RCAEval sont des pistes de référence pour de futurs adaptateurs de datasets. Aucun dataset, poids, licence ou résultat externe n'est déclaré intégré ou validé dans cette PR.

## Convergence avec les PR AIOps déjà ouvertes

État des branches relevé le 31 décembre 2026 :

| PR AIOps | HEAD | Base | Portée | Conséquence |
|---|---|---|---|---|
| [#1194](https://github.com/alimtalbi-ata/aiops/pull/1194) | `b46b738e83df83db72b9eef5a3f88c7b6a4807f9` | `ui/gamma-guided-demos-20261227` | Twin Relationship Explorer | Conserver comme flux UI/Twin distinct ; vérifier ses preuves et CI au HEAD exact. |
| [#1198](https://github.com/alimtalbi-ata/aiops/pull/1198) | `564e574212ea9c69f12c6bcff1aa7159c5a869b8` | `integration/v3-e35-gamma-dgx` | NOC, dashboards et démo LAB | Ne pas recopier les écrans ni fixtures de démo dans cette tranche. |
| [#1196](https://github.com/alimtalbi-ata/aiops/pull/1196) | `960a4e317494019b4fd702e6ad741565f1413165` | `integration/v3-e35-gamma-final` | Fallback Qwen 3.5 9B | Hors périmètre ; qualification séparée. |
| [#1192](https://github.com/alimtalbi-ata/aiops/pull/1192) | `d790ccfe04575ba1fb7e880df84b40ffabff5006` | `integration/v3-e35-gamma-final` | Transport OCI delta | Hors périmètre ; ne pas coupler à la consolidation Demo/Twin/Bench. |
| [#1193](https://github.com/alimtalbi-ata/aiops/pull/1193) | `9b928e048ca7a73f3048ef8ea5171665d2cc2b1c` | `main` | Démos guidées et organigramme Twin | Réutiliser les parcours existants plutôt que créer une navigation concurrente. |

Les branches de ces PR ont des bases différentes. La présente PR est volontairement basée directement sur `main` et ne tente pas de résoudre leur convergence ni de fusionner leurs commits.

## Gates avant tout portage de code

- [ ] Identifier le contrat AIOps canonique correspondant et le propriétaire du service.
- [ ] Établir la provenance et la licence de chaque source/dataset externe.
- [ ] Ajouter des tests de contrat sur le HEAD exact de la branche de portage.
- [ ] Prouver l'isolation tenant et l'authentification source côté serveur.
- [ ] Prouver que les corrélations restent non causales et les états inconnus restent UNKNOWN.
- [ ] Séparer les résultats simulés des mesures et inférences réelles.
- [ ] Vérifier les workflows CI et les artefacts du SHA exact.
- [ ] Maintenir LIVE désactivé ; aucune écriture ou action opérationnelle issue du Twin/Copilot/Bench.

## Limites de cette revue

Revue documentaire et statique de fichiers GitHub. Aucun code n'a été exécuté, aucun test n'a été lancé, aucune donnée de production n'a été consultée et aucun endpoint Sentinel/ArgusLM n'a été appelé. Les statuts CI ne sont pas certifiés par ce document. Les nombres de fichiers et HEAD sont des instantanés au moment de l'inventaire et peuvent évoluer.

## Conclusion

**Consolider les contrats et les cas de test, pas les plateformes.** Le meilleur apport Gamma est une couche Demo/Twin/Bench explicative et bornée, raccordée aux services et données canoniques AIOps. Côté Enterprise, reprendre d'abord les exigences de sécurité et de provenance comme tests de qualification ; ne pas importer le backend Gamma ni ses connecteurs tant que les contrats réels ne sont pas prouvés.


## Addendum — interface review Demo/Twin (2026-12-31)

A follow-up code review compared the isolated bridge in [PR #1200](https://github.com/alimtalbi-ata/aiops/pull/1200) with the topology contract in [PR #1203](https://github.com/alimtalbi-ata/aiops/pull/1203).

### Compatibility finding

These two modules are **not currently plug-compatible**:

- The existing `enterprise_context.Graph` consumed by #1200 exposes a dict-like `nodes` collection and tuple-shaped `edges` (`(source, target, relation)`).
- `twin_topology_contract.cjs` in #1203 returns `nodes` as a JavaScript `Map` and edges as objects (`source_id`, `target_id`, `relation_type`).
- The identifier conventions differ: the existing enterprise graph uses `NODE-CI-ENT-*` identifiers (plus its service roots), while the extracted contract accepts the broader `NODE-CI-*` form.

Therefore, #1203 is a standalone topology contract, not an implementation replacement for the graph currently used by #1200. Any future convergence needs an explicit adapter or a versioned canonical inventory schema, plus cross-contract tests for identifier, node, edge and relation semantics. Do not silently coerce these structures at the UI boundary.

### Additional validation requirement

The extracted contract validates known relation names and endpoint existence, but does not validate the permitted source/target node-type pair for each relation. Before using it as an inventory ingestion boundary, add a relation-to-node-type matrix (or explicitly document that this is a caller-owned validation) and negative tests for invalid typed edges. Authentication, tenant authorization, Run/incident binding and outer-envelope verification remain caller responsibilities as stated in the original contract.

### Demo bridge trust limitation

The #1200 bridge checks that caller-provided core/context/records agree on synthetic Run and incident identifiers. However, the existing `ingestion_demo.ingest()` normalizes records into its own event schema and does not retain those top-level Run/incident fields in the normalized evidence digest. These checks are useful synthetic consistency guards, not authenticated evidence-to-Run binding. Keep the bridge Demo-only until a server-owned, verifiable context/evidence envelope is actually integrated.

### CI snapshot for this addendum

- #1200 HEAD `da8a6a82abc39d2b8153a4e10611b3106fa2e785`: two check suites completed successfully; this does not authenticate caller-supplied context.
- #1203 HEAD `5608420e8f45d0cb4a872d2e9329caa2b4131767`: four check suites completed successfully, including the dedicated 35-assertion topology contract gate; this does not prove compatibility with #1200.

Both PRs remain draft and unmerged. No production, tenant-authorization, causal-inference, remediation or LIVE qualification is claimed.
