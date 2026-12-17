# Recette client autonome — 2026-12-01

Candidat exact : 2bc7bb5982574de71bbdc8ebb05ce78674cbdc1c. Source kit [46624960136](https://github.com/alimtalbi-ata/aiops/actions/runs/46624960136) 4/4 jobs applicables SUCCESS. Campagne [46624959625](https://github.com/alimtalbi-ata/aiops/actions/runs/46624959625) SUCCESS. Aucun PASS transféré au successeur.

Archive client 15475082040, SHA-256 `78de0383ecb799922db164f032b91770108d466c22b43dffcdac8a8df484bf72`. Vérification hors ligne réellement effectuée :
- 3 RECOVERED, 3 ESCALATED, 3 ADVISORY_ONLY ; 18 invocations VALIDATED ; 8137 tokens provider_reported.
- 6/6 avis modèles APPLICABLE_CHECK sur Learn ; médiane défaut→mesure rétablie 23.001781 s (trois cas LAB, pas SLA).
- 9 identités installées conservées, reçu de restart post-action présent, 15 vues API et 15 captures 1600×1000 dont 6 positives et 9 négatives.
- Les empreintes review/décision/plan/Verify/Temporal/Learn concordent ; relecture sans inférence ni soumission.
- 10 mutations refusées sur cette archive avec l'auditeur offline, SHA256 du script local original 03a708bcf390cbfbfb99f6589ef30c1e58767f71819b7cfec98d426419e78efa.

Reproduction : `python3 v3-spike/qa/audit_client_autonomy.py ARCHIVE EXACT_SOURCE_SHA --self-test`. Le nouveau workflow assemble les reçus de son propre candidat et fait échouer la recette si l'audit ne confirme pas le restart, les captures et les tests négatifs. Le hash de cette archive intermédiaire ne doit pas être confondu avec le hash ZIP de l'artifact final GitHub.

Limites : contrôle de cohérence, non signature ni réexécution indépendante. Pas de preuve de maturité L4, de disponibilité production, de lancement autonome hors GitHub Actions ou de distribution OCI complète. Le verdict indépendant D reste nécessaire sur #1021 et chaque candidat suivant. Les modèles peuvent varier ; l'intégrité ne doit pas assimiler NOT_APPLICABLE à un échec technique ou masquer une régression sémantique. DENY production.
