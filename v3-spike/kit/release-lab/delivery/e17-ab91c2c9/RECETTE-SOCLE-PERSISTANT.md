# Qualification du socle persistant — 10 décembre 2026

Preuve exacte : https://github.com/alimtalbi-ata/aiops/actions/runs/48548824527/job/149160035957
Récepteur c635dc2e12c068eacef9d96b4b97b70f5523a705 ; producteur ab91c2c9e84a390145c46cb45c00e7cd3ccccb3f.
Originaux 16370271704 (support) et 16370596241 (OCI), producteur 48478999083.
BOM sha256:fadb8cc44ac40ccf754843cb68e0a425435bf4fb9b9f7cb0beb9fa3e5f8a63ff.
Daemon récepteur fdf5e305-30c9-49de-a52e-084759d374ae.

## Résultat attesté par les journaux
- 24 images importées, manifestes, identités moteur et configuration plateforme vérifiés.
- 9 services running/healthy/image_matches avant et après arrêt/redémarrage.
- GAMMA HTTP 18080 disponible avant et après.
- 9 identifiants de conteneurs et 3 noms de volumes conservés.
- Marqueur PostgreSQL retained-e17 relu après redémarrage.
- Arrêt terminé 12:55:34Z ; démarrage terminé 12:56:38Z.
- Conclusion SUCCESS ; Persistent synthetic base acceptance PASS.

## Portée et suites
Socle synthétique LAB seulement ; aucune autorisation production, aucun opérateur nominatif ni scénario de remédiation exécuté. Le workflow appelle directement préparation/import/install et les commandes aiops status/stop/start ; la commande aiops install intégrale et les nouveaux preflight/modules/plan restent à qualifier. Le contrôle de persistance porte sur un marqueur PostgreSQL et la conservation des noms de volumes, pas une restauration multi-store.
Ne pas relancer cette recette identique. Pour les extensions, réutiliser les profils signés et les lanceurs existants, conserver les preuves par candidat, vérifier uniquement le delta nécessaire. Priorité P0 Observabilité puis intégrations métier et navigation GAMMA. D conserve son verdict indépendant ; L4 HOLD.
