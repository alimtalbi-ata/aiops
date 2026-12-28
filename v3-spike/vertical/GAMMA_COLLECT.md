# P0.23 — Collecte E25 en LAB

Depuis v3-spike/vertical de la branche #1194, utiliser une copie de confiance de #1196 au commit 2ffdf919e60fb19ff157670b43f2cb5c30782abf dans CANDIDATE_ROOT. Le collecteur importe son code Python. Vérifier la révision avant utilisation. Le LAB isolé doit déjà disposer de Nemotron et du service Ollama partagé qualifié. Aucun téléchargement ni démarrage de service.

La collecte exige CONTAINER_LAB, DGX_LAB et DGX_FALLBACK_LAB à 1 et DGX_LOCAL_PROFILE à qwen35-9b-shared, avec le préfixe AIOPS_V3_GAMMA_ pour les quatre variables. Utiliser un répertoire de résultats inédit.

```bash
GITHUB_SHA=$(git rev-parse HEAD) python -I gamma_collect.py "$CANDIDATE_ROOT/v3-spike/vertical" collecte-01 --live-lab
```

Le routeur reçoit uniquement les 24 contextes synthétiques E25. Il privilégie Nemotron et peut utiliser Qwen en secours. Un échec ou une abstention Analyst arrête le cas avant Critic. Les rôles peuvent partager un modèle. Aucun fournisseur ni aucune indépendance ne sont attestés.

Après la campagne, replies.json contient les réponses structurées validées et reconstituées sous alias, e25.json les scores et reçus, dashboard.json la vue importable dans Qualification RCA. Les autres parcours sont absents. Les fichiers sont écrits en fin de campagne, sans reprise automatique. Le code de sortie 2 signale aussi une campagne sans paire complète. Contrôler les statuts même en cas de sortie 0. La CI utilise uniquement des simulations. PROD DENY, L4 HOLD.
