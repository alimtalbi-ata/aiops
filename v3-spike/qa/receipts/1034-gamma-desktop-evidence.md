# GAMMA — index de recette desktop #1034

## Périmètre exact

- PR #1034, head `b48d0acc291238e835e4cf19c52ba6d93b2a38e5`, base `dbcf6bd4fb9bed1fedc9a2959bd5fdf92e5914b7`, merge candidat `09627e9e7962d47f56ca4f5b185196c1f2262e77`.
- [CI Chromium 47105452125](https://github.com/alimtalbi-ata/aiops/actions/runs/47105452125), job 144249925830 SUCCESS.
- Audit local des trois ZIP originaux téléchargés : SHA256 conforme à l'API, CRC OK, décodage PNG 25/25, 18/18 empreintes et tailles des captures issues de quatre manifestes, 25 captures inventoriées. Python normal et optimisé exécutés sur le générateur local de galerie. Aucun nouveau navigateur exécuté.
- Une capture de composant peut être plus haute ou plus étroite que le viewport. Les trois captures Operations Studio sont des images plein viewport.
- Aucun transfert de qualification vers un autre SHA, aucun GO UX/L4, production DENY.

## Archives originales

| Archive | Captures | SHA256 |
| --- | ---: | --- |
| [Operations Studio 15718786311](https://github.com/alimtalbi-ata/aiops/actions/runs/47105452125/artifacts/15718786311) | 3 | c31bcba2bbadd4a0bd26d63db23aadc8735576ac30d260c928b3a9256216b54e |
| [Commandes et Verify 15719245874](https://github.com/alimtalbi-ata/aiops/actions/runs/47105452125/artifacts/15719245874) | 18 | 0401508c35f2b4a85f7d5edb6a503edb4cd1096150dd5669e10ba5cdf9e0ba54 |
| [Vues modélisées 15719400719](https://github.com/alimtalbi-ata/aiops/actions/runs/47105452125/artifacts/15719400719) | 4 | 79ab447dc079996fba3a8df4511df96c7372c4fe482c913437e8be2b94397911 |

## Parcours de démonstration et limites

| Etape | Preuve archivée | Portée / écart |
| --- | --- | --- |
| 1 Catalogue et sélection | gamma-1440x900-catalog-context.png ; gamma-1600x1000-catalog-context.png ; gamma-1920x1080-catalog-context.png | navigateur Operations Studio, ne prouve pas une exécution réelle |
| 2 Contexte | commands-*/01-catalogue.png ; 02-context.png | FIXTURE_BROWSER_COMMANDS_NOT_REAL_WORKER, 1440x900 et 1920x1080 |
| 3 Twin / CMDB / diagnostic | discovery-datacenter-desktop.png ; legacy-cmdb-desktop.png ; modeled-review-desktop.png ; dependency-archive-desktop.png | vues modélisées ou lecture d'archive, pas mesure physique |
| 4 Demande et approbation | commands-*/03-request.png ; 03-approved.png | fixture, pas décision HITL réelle attestée par ces PNG |
| 5 Changement de sélection | commands-*/04-selection-invalidated.png | fixture, invalidation |
| 6 Soumission / ambiguïté | commands-*/05-submitted-verify-unknown.png ; 06-ambiguous-no-retry.png | fixture, pas intervention physique |
| 7 Verify | verify-*/01-recovered.png ; 02-mismatch-denied.png | FIXTURE_BROWSER_VERIFY_NOT_REAL_RECOVERY, verdicts RECOVERED et UNKNOWN |
| 8 Relecture / Learn | preuves OCI et E32 séparées | pas de parcours GAMMA autonome réel continu sur un SHA consolidé |

## Critères d'acceptation suivants

A/C : exécuter sur candidat intégré qualifié, enchaîner sélection d'un incident réellement persisté, Twin/Evidence, diagnostic IA avec provenance, admission/Worker/Verify et relecture après restart. Capturer à 1920x1080, 1600x1000 et 1440x900, avec Run/incident/admission/Worker/Verify identiques et manifeste SHA256 par capture. Couvrir un cas récupéré, un refus/non-récupéré et changement rapide de Run. Aucune présentation des fixtures comme un Worker réel. Learn uniquement après preuve éligible. D : audit du tuple exact et de l'ensemble des pièces, sans transfert du PASS historique. MTTD/MTTR NOT_MEASURED. HOLD UX/L4, DENY production.
