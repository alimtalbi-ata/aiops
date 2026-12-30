# E36.10 — Démarrage du candidat GAMMA

Parent E36.9 `44b1dc5264f3518b88c909d461acaf56ea0d54b7`. Le job candidate extrait l’archive, vérifie les migrations et lance son gamma-container.py sous UID 1000 dans Python 3.12 slim. Le système de fichiers est en lecture seule avec /audit privé et /tmp éphémère. Le conteneur ne dispose que de la boucle locale. Le jeton est généré en mémoire.

Le marqueur E36_GAMMA_OFFLINE_BOOT_PASS exige une page HTML sans le jeton et un statut HTTP 200 avec IA et routage DGX activés, décision DENY et production interdite. Toute erreur bloque la publication de l’archive. La suppression du conteneur termine cet essai.

## Suite de la qualification

1. Sur le LAB, contrôler SOURCE_SHA et SHA256SUMS du même artefact. Réutiliser les images installées selon E36-9-CANDIDATE.md. Ce test CI ne qualifie ni leur contenu ni les modèles.
2. Exécuter le parcours isolé avec --models, sans conservation initiale. Vérifier le catalogue Core, la paire Analyst et Critic en direct puis via le routeur et le modèle local partagé Qwen 3.5 9B. Conserver uniquement les résultats expurgés et vérifier le nettoyage.
3. Rejouer VCENTER_API_DOWN dans GAMMA HD, vérifier les preuves, le désaccord éventuel de Critic, Learn et DENY avant revue par C. Aucune fusion automatique, aucune activation en production.
