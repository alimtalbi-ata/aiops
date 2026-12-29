# E36.7 — Learn et sondes IA

Depuis v3-spike/vertical, lancer `python3 -B -m unittest -v test_autonomous_resolution_memory test_e36_pair_guard`. Une nouvelle sauvegarde doit refuser un identifiant interne divergent même si le contenu a été rehaché. La sonde exige exactement deux rôles et refuse une abstention de Critic. Ces tests utilisent SQLite temporaire et des réponses IA simulées.

Pour la recette sur hôte LAB, conserver le checkout exact et les images existantes. Vérifier le catalogue isolé avec e36_isolated_trial.py puis examiner les modes de e36-models.sh avant les inférences. Conserver séparément les résultats directs, routés et OCI. Une sonde autonome ne qualifie ni le scénario vCenter installé ni la persistance après intervention Worker. L4 HOLD / PROD DENY.
