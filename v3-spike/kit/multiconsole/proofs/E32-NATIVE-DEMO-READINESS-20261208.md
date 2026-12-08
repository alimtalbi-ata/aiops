# E32 native — raccordement démonstration et critères d'acceptation

Date : 2026-12-08. Scope : LAB synthétique, production DENY, Learn non qualifié.

## Identités exactes

- Producteur signé : `d07a13e9d71990e5db9a064f3936f2c718828897`, run [48046770945](https://github.com/alimtalbi-ata/aiops/actions/runs/48046770945) SUCCESS.
- ZIP preuve : 16162241310 ; ZIP OCI : 16162462371 ; source et digest épinglés dans `.github/lab-pins/e32-native-cache-action.json`.
- Premier récepteur : `cff3fae818addf2c856d45c1cb4738f78797db37`, run 48048390446 : échec garde branche, étape action SKIPPED.
- Récepteur corrigé : `a5a6a9eb95f2a758513012caea685d3fd11a7ea4`, run [48049360131](https://github.com/alimtalbi-ata/aiops/actions/runs/48049360131), en cours au moment de ce document. Aucun PASS runtime anticipé.
- CENTRAL non modifié par ce chantier.

## Exploiter les preuves sans rejouer

| Preuve existante ou attendue | Utilisation | Limite |
|---|---|---|
| Producteur signé + vérification des deux ZIP | Provenance, installation du paquet exact | Pas un PASS métier |
| receiver-proof/receipt.json | Démarrage stock, image/installation LAB | Pas une clôture E32 |
| joined-cache-receipt.json | Run/incident/UUID Temporal, action, mesure Verify, verdict | Pas l'état terminal Core |
| canonical-cache-receipt.json | Références des trois signaux originaux | Profil historique, pas le batch natif complet |
| core-reconciliation-receipt.json | Événement canonique, version finale, batch, preuves liées | À comparer à la relecture |
| core-terminal-readback.json | GET Core indépendant, même Run/incident/UUID, statut, version, événement, trois Evidence | Pas une capture GAMMA |

Accepter la clôture uniquement si les deux derniers reçus existent, concordent avec le joined, et proviennent du même récepteur et Run. RECOVERED implique RESOLVED ; NOT_RECOVERED implique BLOCKED. En cas de non-récupération, conserver le dossier et ne pas présenter la récupération comme réussie. En cas de statut incertain après action, aucun rejeu automatique.

## Constat concret sur GAMMA

Sur le SHA producteur, `app/core/main.py` expose déjà le GET interne authentifié `/api/noc/runs/{rid}` pour une projection synthétique bornée. `v3-spike/vertical/core_read.py::read_run` conserve le statut canonique ; `v3-spike/vertical/operator.html::renderOverview` affecte `overview-core-status.textContent = r.status`. Il n'est donc pas nécessaire de créer un second sélecteur de Run ni une nouvelle route pour afficher RESOLVED/BLOCKED. La projection NOC ne contient cependant ni version ni événement de réconciliation.

Le récepteur E32 démarre uniquement les huit rôles définis par `e32_cache_receiver_overlay.py::ROLES` : core, twin, evidence, policy, worker, postgres, temporal, temporal-postgres. GAMMA et les consoles ne sont pas démarrées dans cette phase. Le cold receiver précédent et le paquet signé ne constituent pas une capture du Run E32 créé après le redémarrage. Le nettoyage final détruit les volumes de cette phase.

**Décision de coordination :** A exploite les preuves exactes et les captures existantes pour les sections historiques clairement identifiées ; ne pas présenter une capture historique comme celle du Run natif. Pour une capture vivante du même Run, réserver la fenêtre avant cleanup lors d'une prochaine recette réellement nécessaire, en réutilisant GAMMA et le navigateur signés existants, sans élargir les huit rôles de l'action ni lancer une deuxième action. C coordonne l'intégration, D contrôle indépendamment. Aucune nouvelle recette n'est déclenchée par ce document.

## Storyboard de la restitution

1. GAMMA : identité Run/incident, statut canonique, Evidence ; distinguer mesures physiques et hypothèses.
2. Temporal : workflow ID et UUID natif identiques au reçu, activité unique.
3. PostgreSQL/Core : version et événement terminal via API, sans exposition de données brutes.
4. GLPI / Grafana / Prometheus / n8n : montrer les parcours réellement disponibles avec leurs identifiants ; ne pas inventer de corrélation E32. Si historiques, afficher leur périmètre et leur Run distinct.
5. Conclure par le verdict mesuré, la décision DENY production, Learn non éligible. Ne pas déclarer L4 qualifié avant recette intégrale.

Aucun nouvel écran, aucun nouveau test, aucune reconstruction ni modification du récepteur actif dans ce cycle.
