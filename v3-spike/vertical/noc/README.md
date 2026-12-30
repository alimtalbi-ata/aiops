# Supervision GAMMA en démonstration HD

Dans le Centre de conduite, ouvrir **Tableaux NOC**. Les trois vues sont des archives en lecture seule. La navigation ne modifie aucun service.

* **Scénarios** utilise la [campagne historique](https://github.com/alimtalbi-ata/aiops/actions/runs/49044515561) pour comparer les phases de Redis et S3. Une phase sans échantillon reste désactivée.
* **Chronologie** rejoue la [campagne isolée 52804505439](https://github.com/alimtalbi-ata/aiops/actions/runs/52804505439). Sélectionner un repère, cliquer sur une courbe ou utiliser le curseur au clavier. Chaque ligne affiche la valeur au même instant. Les trois identifiants Core apparaissent après publication groupée des observations S3. Redis et l’injection d’erreur API sont des expériences distinctes. Les codes HTTP sont les maxima des sondes médias. Le chevauchement temporel ne prouve aucune causalité.
* **Vue Grafana** contient trois captures natives. Les boutons du bas téléchargent les tableaux JSON à importer dans Grafana. Les deux tableaux Prometheus utilisent les données et la période de l’instance de destination. Les captures HD et la chronologie restent fixes.

| Fichier | Type et UID de la source | Panneaux |
|---|---|---:|
| gamma-archive.json | TestData `gamma-archive` | 8 |
| gamma-shop-noc.json | Prometheus `novashop-prom` | 22 |
| gamma-core-noc.json | Prometheus `v3-lab-prometheus` | 16 |

## Vérification

L’artefact [live-noc](https://github.com/alimtalbi-ata/aiops/actions/runs/52804505439/artifacts/18262079916) contient les captures et `metrics.json`. SHA-256 du ZIP `7787ccbf8a6d106afea25d9af5cd84eb712c9117ff9a76ad240c549e40ff18e2`. Le [test LAB](https://github.com/alimtalbi-ata/aiops/blob/4b1469ced246e9f2eb7f5e16926edc75c5b60f7c/v3-spike/qa/gamma_live_noc.py) compare les requêtes des tableaux provisionnés aux JSON, interroge Grafana et vérifie la récupération. Les 38 panneaux Prometheus ont fourni des échantillons pour 46 requêtes. Les sept séries embarquées sont les valeurs de `traces`, soit 56 points chacune au pas de trois secondes. La période commence au timestamp Unix 1798652486. Les états sont maintenus jusqu’au point suivant.

Le test Chromium `check_guided_demo.cjs` couvre les captures, la navigation et la remise à zéro du curseur sur la démo HTTP locale avec réponses API simulées. Les images et les JSON servis sont contrôlés par empreinte dans `http_demo.py`. Aucun droit d’action ni de production.
