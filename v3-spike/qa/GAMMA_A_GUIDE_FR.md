# GAMMA desktop — navigation française, LAB #845

Sur le SHA inscrit dans commit.txt, lancer la suite depuis la racine avec Playwright 1.51 et Chromium installés.

```sh
GAMMA_DESKTOP_SCREENSHOTS="$(mktemp -d)" python3 -m unittest discover -s v3-spike/vertical -p test_gamma_http.py -v
```

Dans la console synthétique, ouvrir un dossier après avoir changé de sélection. Naviguer avec Entrée vers Jumeau et preuves, Politique et validation puis Télémétrie IA. Vérifier la rubrique active, le focus de destination et l’identifiant du dossier. Revenir depuis les raccourcis du dossier et suivre File, Diagnostic, Décision, Vérification et Learn. Les changements de rubrique et d’étape ne doivent produire aucune requête réseau. Le contrôle de sélection tardive reste actif.

Contrôler les sept captures par taille, de 1366 × 768 à 1920 × 1080. Vérifier les fichiers avec `sha256sum -c SHA256SUMS`. Captures Chromium réelles sur données simulées, sans validation du runtime OCI ni de l’IA réelle. HOLD L4.
