# Recette installée : mesure seule du proxy vCenter

Cette fiche décrit un raccord à implémenter, pas une recette installée validée. La branche ne modifie ni le candidat signé `b35854e1`, ni les profils Compose. Reprendre le reçu Core validé dans la [recette 49204838504](https://github.com/alimtalbi-ata/aiops/actions/runs/49204838504), mais ne jamais en réutiliser le Run comme entrée active.

## Réutilisation du kit

- L'image Core installe `/app/core` et `/app/shared` ; elle n'embarque pas `v3-spike/vertical`. Ne pas appeler `measure_only` par un import direct dans le Core en cours ni modifier ce conteneur.
- La [recette source](https://github.com/alimtalbi-ata/aiops/blob/eac7a0403da8aff334f2c64473fa05e08a5c40a6/.github/workflows/v3-n8n-source-integrated-diagnosis.yml) utilise déjà un conteneur jetable à partir de l'image Core du récepteur. Réutiliser ce modèle, mais sans monter tout le dépôt ni reprendre modèles, Policy, Evidence ou accès PostgreSQL. Vérifier l'image du récepteur avant exécution puis lancer sans pull ni build, utilisateur non privilégié, sans capacités, racine en lecture seule et tmpfs borné. Aucun port publié, aucun montage de socket Docker. La seule destination réseau applicative du client doit être la lecture Core du réseau interne vérifié ; les mesures du proxy restent en boucle locale du client.
- Le verrou `n8n-measurement-source-lock.json` inventorie les 15 modules locaux atteints par les imports de tête depuis `n8n_measured_handoff` au commit source. Contrôler les objets Git, ne monter en lecture seule qu’une copie temporaire de ces chemins et du script client revu. Les imports différés de la revue IA, de l’ingestion et de la publication sont hors de ce périmètre. Ce contrôle statique ne remplace ni un import isolé ni la recette dans le kit.
- Réutiliser le jeton LAB éphémère détenu par le lanceur, transmis par nom de variable d’environnement uniquement. Ne pas lire le jeton du conteneur depuis l’hôte, le journaliser, l’inclure dans un reçu ou transmettre les identifiants PostgreSQL.

## Critère de réception

Depuis le seul nouvel intake, passer son Run au raccord `check_measurement_on_receiver`. La lecture Core reste l’étape préalable ; la mesure réutilise `measure_only` et son contrôle de panne fraîche, puis doit correspondre au Run, à l’incident et à l’empreinte canonique Core. Vérifier le même conteneur Core après la mesure et conserver les octets liés en SHA-256 avant arrêt. En cas de retour absent, altéré ou ambigu : échec explicite, aucun second intake. Le résultat exporté est historique, DENY, zéro écriture Evidence, zéro modèle, aucun ticket ou workflow d’action. Ne généraliser ni à l'Evidence persistante ni à L4.
