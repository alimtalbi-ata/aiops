# AIOPS V3 — passage LAB vers production (décision du propriétaire, 15/12/2026)

## Décision et état vérifié

Le propriétaire du projet autorise le travail de mise en production. Cette décision **ne transforme pas** le kit `v3-spike/kit/release-lab` en environnement de production : ce kit est explicitement synthétique, ses identifiants et données de démonstration sont bornés au LAB et ses réponses d'exécution restent `DENY`. Ne pas modifier ces preuves historiques ni présenter une simulation comme une remédiation.

État de référence : commit `11703b76`, workflow `gamma-bom` SUCCESS (neuf images épinglées, redémarrage persistant, HTTP GAMMA/HITL), `negative-contract` SUCCESS (82 tests). Le job `rootless` doit encore rendre son verdict. Aucun reçu de remédiation NovaShop Worker/Temporal de production n'est attesté.

## Voie d'activation sans casser le LAB

1. **Profil distinct** : introduire un manifeste `release-production` indépendant, sans modifier `release-lab/compose.template.yml`. Utiliser des secrets et endpoints propres à l'environnement; ne pas réutiliser `V3_LAB_TOKEN` ni `RUN-CI-CONTEXT`.
2. **Contrat d'exécution** : faire porter la décision sur une politique explicite par tenant, incident, action et environnement. Les opérations de lecture/diagnostic peuvent fonctionner sans autorisation de remédiation; une action mutatrice exige un reçu d'approbation applicable à ce Run et une vérification d'identité/fraîcheur.
3. **Worker et Temporal réels** : relier une commande autorisée à une exécution unique, journalisée et idempotente, puis à une mesure après action. Un échec ou une ambiguïté ne doit pas produire de reçu `RECOVERED`.
4. **GAMMA** : afficher distinctement `LAB/SIMULATED`, `PRODUCTION/OBSERVED`, `APPROVED`, `EXECUTED`, `VERIFIED`; ne jamais inférer une exécution depuis une capture, un replay ou un nettoyage CI.
5. **Qualification ciblée** : une installation à froid du profil production, une lecture Core/Evidence authentifiée, un scénario d'action autorisée et un refus d'action non autorisée, avec SHA, Run, Evidence, décision, reçu Worker, résultat Temporal et mesures avant/après.

## Critère de sortie

Le mode production sera considéré opérationnel lorsque le profil dédié est installable, que les reçus d'exécution et de vérification sont liés au même Run, et que les actions hors périmètre restent refusées. L'autorisation du propriétaire permet de développer ce mode immédiatement; elle ne dispense pas de ces preuves techniques.

## Priorité immédiate

Terminer la recette `rootless` du commit `11703b76`, puis créer le profil de déploiement séparé et raccorder le transport Compose au Worker/Temporal réel, sans rejouer les 82 tests E34 déjà validés.
