# Recette activation n8n et GLPI — 10 décembre 2026

Verdict SUCCESS : [run 48555592607](https://github.com/alimtalbi-ata/aiops/actions/runs/48555592607), job 149183835607.
Checkout récepteur c1eed76fcf2db3bb20001b9544401c2d8d7e9a03; images source ab91c2c9e84a390145c46cb45c00e7cd3ccccb3f.
Archives originales 16370271704 et 16370596241, BOM sha256:fadb8cc44ac40ccf754843cb68e0a425435bf4fb9b9f7cb0beb9fa3e5f8a63ff.

- Import 24 images, vérification des identités : PASS.
- Socle 9 et observabilité 4 : installés; identités initiales conservées lors de l'activation n8n.
- n8n et n8n-intake : activation, CLI native et absence de port publié pour n8n; journal 13:30:45Z.
- GLPI et MariaDB : HTTP, arrêt, démarrage, conservation des deux conteneurs et des 15 conteneurs du projet principal.
- GAMMA HTTP après opérations.
- 13:31:34Z : Business activation delta PASS: 17 containers; ticket and workflow NOT qualified.

Portée : disponibilité et activation, pas preuve de ticket GLPI ni de workflow n8n, ni de persistance métier GLPI après recréation. Mattermost non testé. Les modifications postérieures du gestionnaire mutualisé et de l'installateur centralisé ne sont pas couvertes. Production DENY; L4 HOLD.
