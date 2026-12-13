# NovaShop — campagne LAB AIOPS V3

Le kit NovaShop autonome (Docker Swarm, Nginx, FastAPI, PostgreSQL, Redis, Prometheus, Grafana) reste un workload externe. Ce raccord ne modifie ni les droits de Policy, ni les images OCI signées. La projection enterprise-discovery expose une sous-campagne distincte, sans modifier les 72 familles historiques.

## Démonstration

1. Installer le kit NovaShop v1.1 (sondes par tâche obligatoires) dans un LAB isolé; vérifier la disponibilité et la collecte à 5 s. Préserver la baseline et les commandes de test.
2. Désactiver l'autoscaler autonome en mode application (`--apply`) si AIOPS doit piloter les actions. Swarm continue sa réconciliation native; distinguer les actions Swarm des actions AIOPS.
3. Depuis la racine du dépôt, exécuter `python3 v3-spike/vertical/novashop_lab.py NOVASHOP_LATENCY` pendant une dégradation réelle. Port Prometheus local 9090, modifiable via `--prometheus-port`. Les valeurs manquantes, ambiguës, périmées, NaN sont refusées. Aucune valeur inventée.
4. Pour publier via Core/Evidence existants: ajouter `--publish --core-port PORT --evidence-port PORT` et définir `AIOPS_CORE_TOKEN` hors logs. Le run demeure CI-INGEST/DEMO; le scénario NovaShop est porté par le signal Evidence. Le contrat d'ingestion existant utilise des messages d'événements pour les KPI non pris en charge. Le verdict RCA reste UNKNOWN, la Policy d'ingestion SIMULATE/OBSERVE ne permet aucune action.
5. Pour vérifier le retour à la normale, réexécuter la collecte et archiver les mesures; un seuil non franchi n'est pas à lui seul un reçu Verify. Relever les identités Swarm avant/après, les transactions persistées et les métriques Grafana.

## Parcours
- NOVASHOP_API_LOSS: nombre de sondes HTTP /healthz réussies inférieur au nombre désiré, distinct du scrape up et de la disponibilité de PostgreSQL; une disparition trop brève entre scrapes peut être manquée, ne pas inventer d'incident.
- NOVASHOP_LATENCY: P95 supérieur à 500 ms.
- NOVASHOP_HTTP_5XX: débit d'erreurs supérieur à 0,1/s (absence de série => abstention).
- NOVASHOP_HIGH_LOAD: charge totale supérieure à 40 requêtes/s, indicateur de triage et non preuve de saturation.
- NOVASHOP_REDIS_DOWN: perte cache; vérifier le fallback PostgreSQL.
- NOVASHOP_POSTGRES_DOWN: dépendance indisponible; interdire scaling aveugle.
- NOVASHOP_GATEWAY_DOWN: sonde HTTP gateway en échec; cause indéterminée.

Les seuils sont des seuils LAB, pas des SLO de production. Les références du catalogue ne sont ni des commandes Worker ni des admissions Policy. Restent à qualifier: runtime Prometheus réel, création Core/Evidence, graph Twin NovaShop, lien GLPI, UI GAMMA interactive, actions Worker/Temporal autorisées et Verify physique avec mesures indépendantes; aucune qualification n'est revendiquée.

Test ciblé: `cd v3-spike/vertical && python3 -m unittest test_novashop_lab`.

## Extension stockage objet S3
- NOVASHOP_S3_DOWN: bucket S3 inaccessible (sonde authentifiée), indépendamment des commandes.
- NOVASHOP_S3_LATENCY: durée de sonde S3 > 500 ms ; diagnostic seulement, injection non qualifiée.
- NOVASHOP_S3_MEDIA_MISSING: sonde HTTP média retourne 404 ; ne pas assimiler à une panne S3 globale.
La recette physique dédiée vérifie les médias PNG/TXT/MP4, les empreintes SHA-256, le repli de l'interface et les commandes persistantes. Les actions restent opérateur LAB.
