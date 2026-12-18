# GAMMA desktop — navigation française, LAB #845

Sur le SHA inscrit dans commit.txt, lancer la suite depuis la racine avec Playwright 1.51 et Chromium installés.

```sh
GAMMA_DESKTOP_SCREENSHOTS="$(mktemp -d)" python3 -m unittest discover -s v3-spike/vertical -p test_gamma_http.py -v
```

Dans la console synthétique, ouvrir un dossier après avoir changé de sélection. Naviguer avec Entrée vers Jumeau et preuves, Politique et validation puis Télémétrie IA. Vérifier la rubrique active, le focus de destination et l’identifiant du dossier. Revenir depuis les raccourcis du dossier et suivre File, Diagnostic, Décision, Vérification et Learn. Les changements de rubrique et d’étape ne doivent produire aucune requête réseau. Le contrôle de sélection tardive reste actif.

Contrôler les huit captures par taille, de 1366 × 768 à 1920 × 1080. Vérifier les fichiers avec `sha256sum -c SHA256SUMS`. Captures Chromium réelles sur données simulées, sans validation du runtime OCI ni de l’IA réelle. HOLD L4.

## Lecture de la décision

Dans la capture « decision », vérifier les trois indicateurs de latence. La mesure synthétique vaut 160,5 ms. Le retour hypothétique à 40 ms correspond à un gain estimé de 120,5 ms. Seule une vérification indépendante peut établir la récupération. Le gain ne doit pas servir de valeur après intervention. Après actualisation indisponible, le dossier et ses valeurs doivent disparaître. La simulation et le reçu de validation conservent le refus opérationnel DENY.

## Détail E17 et historique Temporal

L’artefact gamma-desktop-fixture-commands contient les dossiers verify par résolution. Comparer les mesures et la synthèse Worker et Temporal pour chacune des trois captures. La référence est de 40 ms et la latence pendant l’incident de 200 ms.

- 01-recovered montre 45 ms et RECOVERED.
- 01b-not-recovered montre 210 ms et NOT_RECOVERED.
- 02-mismatch-denied montre UNKNOWN et l’effacement des données du dossier précédent.

La consultation conserve DENY. Les chiffres proviennent des réponses HTTP simulées du test. Le compteur Temporal synthétique de huit événements ne qualifie aucun Worker réel.

## Désaccord Learn sur une décision enregistrée

Les captures avis montrent un dossier synthétique ancien dont le reçu conserve CANDIDATE_ONLY. Seul Analyst retient la référence historique. GAMMA affiche les deux avis et la nécessité d’une revue humaine, sans changer l’état enregistré ni envoyer de notification. Vérifier la séparation des preuves E1 et E2 et de la citation REF. Une réponse contradictoire efface les détails. Un accord valide retire l’avertissement et un changement de sélection efface le reçu. Les seules requêtes métier permises dans ce test sont une lecture de télémétrie et trois lectures de décision.
