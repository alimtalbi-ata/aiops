# D · Recette finale de #1056 · 17 décembre 2026

**HOLD L4.** La [PR #1056](https://github.com/alimtalbi-ata/aiops/pull/1056) est fusionnée dans ux/gamma-oci-fr-20261216. CENTRAL reste à `138bb53b75fbc7a50d7a7df72713743ea9f41c6f`. La validation porte sur les archives des deux séries. Aucune fusion D.

| Version | SHA de tête | SHA testé par GitHub | Installations préparées en secondes |
|---|---|---|---|
| #1056 | b81f7e2ab1968eccc98b7c3960c0804ba0dafa09 | 406510de60fbf840f520ffc7d9812cab2e62fa2c | 27,687 / 27,573 / 27,533 |
| Livraison UX | de06c87f11141df7576528c5b012bfbfbf951c96 | 2e7a999231fa663037f78a249587cafaee4c44cd | 30,200 / 30,067 / 30,416 |

Les quatre arbres Git ont la même empreinte `f058fa98d35d2f0fe1699297a5754fac2ac47be1`. Les deux commits testés ont chacun la tête correspondante en second parent. Les contrôles conservent les SHA distincts.

[V3 source POC kit static](https://github.com/alimtalbi-ata/aiops/actions/runs/50125073588) · [AIOps quality gates](https://github.com/alimtalbi-ata/aiops/actions/runs/50125073674) · [V3 rootless digest-pinned GAMMA HITL BOM](https://github.com/alimtalbi-ata/aiops/actions/runs/50125073635) · [V3 prepared three clean LAB kit installs](https://github.com/alimtalbi-ata/aiops/actions/runs/50125073596)

[V3 prepared three clean LAB kit installs](https://github.com/alimtalbi-ata/aiops/actions/runs/50128136815) · [V3 rootless digest-pinned GAMMA HITL BOM](https://github.com/alimtalbi-ata/aiops/actions/runs/50128136492) · [V3 source POC kit static](https://github.com/alimtalbi-ata/aiops/actions/runs/50128136436) · [AIOps quality gates](https://github.com/alimtalbi-ata/aiops/actions/runs/50128136397)

| Critère #845 | Résultat limité à ces preuves |
|---|---|
| T1 | Trois installations réussies par série sur runner préparé. Ubuntu vierge et contrôle intégral des montages restent ouverts. |
| T2 | Neuf images BOM, 27 conteneurs et neuf volumes distincts par série. Contrôle d’échec forcé présent. |
| T3 | Pas de certification de la corrélation des trois types de signaux par cette recette. |
| T4 | Causalité non établie. E21, E25 et E28 ignorés par les conditions des deux runs source POC. |
| T5 | Par série, 24 captures desktop de six vues sur quatre résolutions et huit captures E17 liées aux manifestes. Le détail E17 de #1056 reste en anglais. |
| T6 | Relecture identique des décisions DENY et SIMULATE_ONLY. Le rejet de nonce et l’isolation tenant B restent à prouver. |
| T7 | Sauvegarde PostgreSQL comparée sur 17 tables. Restauration Temporal et autorité du collecteur NOT_RUN. |
| T8 | 18 ZIP épinglés par identifiant et SHA-256. Rejouer avec python3 -O audit_1056.py DOSSIER, chaque ZIP nommé par son identifiant numérique. Aucun JUnit global L4 certifié. |

Les mesures E17 proviennent du LAB synthétique avec une activité et onze événements Temporal par essai. La tolérance est de 1,5 fois la référence. La CI D refuse la substitution d’une archive de l’autre série.

| Série | Résultat | Référence / incident / comparaison (ms) |
|---|---|---|
| #1056 | RECOVERED | 10,565 / 120,811 / 10,456 |
| #1056 | NOT_RECOVERED | 10,849 / 120,816 / 121,086 |
| UX | RECOVERED | 10,405 / 120,822 / 10,324 |
| UX | NOT_RECOVERED | 10,353 / 120,484 / 120,641 |

## Relais hors périmètre du verdict #1056

A — [3676644](https://github.com/alimtalbi-ata/aiops/actions/runs/50163478428) sépare latence, cible et gain simulé dans la vue Décision. 17 tests et 28 captures sur données synthétiques. Vérifier la francisation du détail E17 séparément.

C et CENTRAL — [7a34061](https://github.com/alimtalbi-ata/aiops/actions/runs/50157335235) documente le démarrage OCI et la navigation. Les indicateurs cold_install_qualified et runtime_qualified restent faux. Qualifier la reprise applicative et la chaîne IA réelle multifamille sur le candidat commun avant toute décision L4.
