# GAMMA desktop · Recette du dossier actif du 17 décembre 2026

Le candidat reprend l’interface de la [surcouche OCI](https://github.com/alimtalbi-ata/aiops/actions/runs/49989542563/artifacts/17086659944) et les contrôles du catalogue de la PR #1056. Le nouveau parcours est testé sur des données synthétiques dans Chromium. La qualification de restauration sur 965ba916 ne s’étend pas à cette interface.

## Parcours clavier

1. Dans Incidents, actualiser la file et ouvrir un dossier. Vérifier le Run, le nombre de preuves et celui des nœuds potentiellement touchés dans la barre latérale. Les compteurs décrivent le contexte chargé. Ils ne mesurent ni une panne confirmée ni le succès d’une intervention.
2. Avec Tab puis Entrée, passer de File à Diagnostic pour consulter les preuves et le Twin. Le focus rejoint la section. La surbrillance indique la dernière étape choisie.
3. Ouvrir Décision pour consulter Policy. Une prévision ne vaut pas une mesure. Vérification conduit aux contrôles de suivi, dont la lecture reste explicite. Learn conduit aux références historiques du dossier. Les raccourcis ne lancent ni lecture réseau, ni inférence, ni action Worker.
4. Changer de Run. La barre et ses compteurs doivent disparaître immédiatement. Une réponse tardive de l’ancien dossier ne doit pas remplacer l’identité active.
5. Contrôler les cinq captures par résolution et la vue du catalogue à 1366×768, 1440×900, 1600×1000 et 1920×1080. À 390×800, le parcours d’origine reste disponible sans barre supplémentaire.

## Reproduction en LAB isolé

Depuis la racine du dépôt avec Playwright 1.51.0 et Chromium installés, exécuter `GAMMA_DESKTOP_SCREENSHOTS="$(mktemp -d)" python3 -m unittest discover -s v3-spike/vertical -p test_gamma_http.py -v`. Le workflow GitHub publie les captures, la présente recette, le SHA et les empreintes des fichiers. Les dossiers de test A et B et leurs preuves sont simulés. Le rapport ne qualifie ni l’IA, ni Temporal, ni la production.
