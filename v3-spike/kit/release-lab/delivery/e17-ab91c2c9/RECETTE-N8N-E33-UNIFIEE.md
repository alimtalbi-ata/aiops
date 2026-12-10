# Recette native n8n et diagnostic E33 sur un Run unique

## Preuve qualifiée

- Source : d39085b72698b2e3fd83ef97099fd48bff973f7b
- Run CI : 48569411749, SUCCESS, job 149233004962
- Rapport inspecté : https://github.com/alimtalbi-ata/aiops/actions/runs/48569411749/artifacts/16416823081
- Autres artefacts publiés par le même job : 16417336005, 16417616179, 16417576379 (contenu non inspecté ici).
- Incident : INC-N8N-LAB-VCENTER_API_DOWN-DEMO1
- Run canonique : RUN-7B2499BA3CB42429
- Mode : EXISTING_CANONICAL_NATIVE_SCENARIO
- Verdict : PASS_INTEGRATED_REAL_MODEL_PAIR, phase COMPLETE.

## Résultats effectivement lus dans review.json

| Contrôle | Résultat |
|---|---|
| Twin | 52 noeuds, 90 liens |
| Mesures baseline / défaut / fraîche | 5/5, 0/5, 0/5 |
| Analyst | qwen2.5:0.5b-instruct, VALIDATED, 2953.096 ms, 272 tokens, SELECT_CANDIDATE |
| Critic | qwen2.5:7b-instruct, VALIDATED, 41856.065 ms, 327 tokens, CHALLENGE_CANDIDATE |
| Revue | DISPUTED, cause UNKNOWN |
| Evidence | 4 persistées, 0 éligible à l'action |
| Policy | HUMAN_APPROVAL, UNKNOWN |
| GAMMA | AWAITING_HUMAN_REVIEW, MODEL_DISAGREEMENT |
| SQL indépendant | 4 Evidence, 0 gate, 0 reçu d'exécution, 0 étape non pending |
| Worker | 0 exécution |
| Production | DENY |

Les étapes natives n8n, capture et raccordement ont réussi dans le même job. Le rapport E33 seul ne constitue pas une attestation de capture Chromium ni d'exécution CLI n8n. La restitution GAMMA qualifiée est HTTP, pas une capture de son interface installée.

## Décision de convergence

Conserver la recette positive et ne pas la répéter sans modification significative. Ne pas convertir DISPUTED en accord, ni transformer le reçu historique en autorisation d'action. Le propriétaire du proxy E33 est actuellement limité au contexte de mesure/revue ; il faut préserver la cible dans un propriétaire LAB distinct et construire une nouvelle admission fraîche liée à une décision humaine réellement vérifiée ou à un standard change applicable. Réutiliser les contrats Worker/Temporal/Verify existants, sans substituer une action cache à VMware. L'action E33, Verify post-action et Learn ne sont pas qualifiés. Le kit OCI signé précédent ne couvre pas automatiquement les nouveaux composants sources. Aucune autorisation de production ni qualification L4 globale.
