# Simulateur SAN AIOPS V3 · LAB uniquement

Un service séparé et facultatif, hors du kit OCI signé. Trois profils de
simulation : commandes de style Brocade FOS et Cisco MDS sur un modèle
de double fabric A/B, plus chemins iSCSI modélisés. Le moteur StorageCraft
est épinglé, sans dépendance npm et sans firmware constructeur. Le service
ne contacte ni équipement, ni cible iSCSI réelle, ni API d'un tiers.

## Démarrer sur un hôte Docker Compose dédié au LAB

Depuis ce dossier, avec un compte habilité et un moteur LAB :

```bash
umask 077
mkdir .secrets
openssl rand -hex 32 > .secrets/sim_observer
openssl rand -hex 32 > .secrets/sim_controller
chmod 0444 .secrets/sim_observer .secrets/sim_controller
docker compose -p v3-san-sim-lab up --build -d --wait
docker compose -p v3-san-sim-lab exec -T san-sim node --input-type=module < smoke.mjs
```

Le dossier secret reste en 0700 ; les fichiers sont lisibles dans le
conteneur non-root et exclus du contexte de build. Ne les recopier ni dans
Git ni dans les journaux. Le smoke est à lancer une fois sur une instance
vide ; il réserve deux Run de recette préfixés `RUN-1A10`.
Pas de port hôte, pas de socket Docker, racine en lecture seule et réseau
Compose interne. Les états sont en mémoire : un redémarrage les efface ;
jusqu'à 32 Run sur une instance. Rien n'est ajouté au runtime standard.

## Contrat de raccordement

Endpoint interne `http://san-sim:8080`. Aucun routage vers la production.
Intégrer ultérieurement un lecteur AIOPS sur ce réseau privé avec **le
jeton observateur seul**. Ne pas monter le jeton contrôleur dans GAMMA,
Prometheus, n8n ou un Worker générique. Injecter/remettre en état le
modèle via le contrôleur LAB ; aucun raccord automatique à Policy/Worker
n'est livré ici et aucun shell libre n'est exposé.

| Accès | Méthode et route | Effet |
|---|---|---|
| Public dans le réseau interne | `GET /healthz` | Disponibilité du processus seulement |
| Observateur | `GET /v1/catalog` | Profils, cibles et sondes CLI autorisées |
| Observateur | `GET /v1/runs/{run}` | État, chemins, phase et révision |
| Observateur | `GET /v1/runs/{run}/events` | Journal synthétique JSON et ligne de style syslog, sans push UDP |
| Observateur | `GET /v1/runs/{run}/cli/{device}/{probe}` | Commande, stdout/stderr et code retour ; liste fermée |
| Observateur | `GET /metrics` | Scrape Prometheus ; nombre de chemins et révision par Run |
| Contrôleur LAB | `PUT /v1/runs/{run}` | Corps `{"profile":"fc"}` ou `{"profile":"iscsi"}`. Jamais de reset d'un Run existant |
| Contrôleur LAB | `POST /v1/runs/{run}/fault` puis `/restore` | Une transition du modèle, avec `{"revision":1}` puis `{"revision":2}` |

Hormis `healthz`, envoyer le jeton du rôle dans `Authorization: Bearer …`.
Les mutations exigent `Content-Type: application/json`. Utiliser un Run
au format `RUN-0123456789ABCDEF`. Un Run extérieur, une sonde inconnue,
un jeton du mauvais rôle et une mutation périmée sont refusés. Les
observations CLI, le journal et les métriques sont dérivés du même Run et
de son état. Un lecteur Verify peut mesurer à nouveau le modèle :
**2→1→2** après restauration et **2→1→1** en cas de refus ou d'absence
de restauration. Ce n'est pas une validation physique d'I/O.

## Pas dans cette livraison

Simulate ONTAP et Cisco CML sont des environnements externes à brancher
séparément avec leurs images/licences officielles. PowerMax, PowerStore et
FlashArray nécessitent des adaptateurs REST/CLI spécifiques ; ils ne sont
pas annoncés comme disponibles. Pas de SSH exposé, ni de faux endpoint
constructeur. Aucun kit OCI signé ou incident métier n'est rejoué.
