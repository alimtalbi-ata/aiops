# NovaShop — profil de recette Docker Swarm

Sous-ensemble versionné du kit NovaShop v1.1: API métier, catalogue huit produits, PostgreSQL, Redis, Nginx, Prometheus et Blackbox. La page web est un profil de recette simplifié (pas le panier complet de l'archive). Grafana provisionné avec 16 panneaux et capture réelle en CI. L'autoscaler autonome complet reste dans le kit externe; pas d'équivalence binaire attestée. 

Exécuter uniquement sur un hôte LAB jetable et mono-nœud, ports 8080, 9090 et 3000 libres, sans données réelles. Les identifiants sont fictifs. Ne pas exposer les ports sur Internet. 

Le workflow PR crée un Swarm éphémère, vérifie la récupération Redis puis la disparition/remplacement d'une tâche API et la persistance métier. La campagne utilise l'adaptateur NovaShop existant et ne revendique ni action Worker, ni reçu Verify AIOPS, ni haute disponibilité de PostgreSQL.
