# Recette Observabilité — 10 décembre 2026
Verdict SUCCESS, run [48553349909](https://github.com/alimtalbi-ata/aiops/actions/runs/48553349909), job 149175938791.
Checkout récepteur : ce2b0b31ce0af11caf2f39ba9d7171c44e0ed27e.
Source des images : ab91c2c9e84a390145c46cb45c00e7cd3ccccb3f.
BOM : sha256:fadb8cc44ac40ccf754843cb68e0a425435bf4fb9b9f7cb0beb9fa3e5f8a63ff.
Archives originales : 16370271704 et 16370596241, run producteur 48478999083.
## Preuves
Import 24 images, socle 9 services, activation par aiops enable observability, 13 services, conservation des 9 identités initiales et 3 volumes initiaux.
Après arrêt/démarrage, 13 identifiants de conteneurs et 6 noms de volumes conservés; marqueur PostgreSQL retained-e17 relu.
GAMMA HTTP et Grafana /api/health, Prometheus /-/ready, Alertmanager /-/ready, Temporal UI / vérifiés avant et après redémarrage.
Journaux HTTP consoles : 13:19:27Z et 13:20:03Z.
Dernière ligne : Modular observability acceptance PASS: 13 containers and 6 volumes preserved.
## Portée
Disponibilité HTTP et cycle de vie sur candidat exact, pas une preuve de qualité des dashboards, d'alerte bout en bout, de restauration multistore, de workflow n8n, de ticket GLPI, de Mattermost ou d'opérateur E17 nominatif.
Ne pas transférer automatiquement le verdict aux commits suivants; recette métier delta c1eed76fcf2db3bb20001b9544401c2d8d7e9a03 publiée. Aucune reconstruction OCI requise pour le delta récepteur. Production DENY, L4 HOLD.
