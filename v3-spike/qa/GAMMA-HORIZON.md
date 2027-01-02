# Poste de triage GAMMA · P0.58

Ouvrir `GAMMA-Triage-LAB.html` dans un navigateur. Les contrôles sont calculés localement. Une fenêtre modifiée ne reçoit jamais les avis ni les empreintes de l’exemple initial. Les boutons de téléchargement enregistrent des fichiers JSON sur le poste. Le navigateur n’envoie rien à un serveur.

1. Commencer par « Verrou SQL ». Comparer les 5 ms de référence aux 2 500 ms de l’incident. Cliquer sur la mesure citée pour lire sa provenance.
2. Choisir « Journal contradictoire ». Une contre-mesure structurée contredit la valeur d’incident. Le contrôle doit disparaître.
3. Choisir « Doublon ». La seconde copie identique de la mesure compte une seule fois.
4. Dans « Mes signaux », adapter les valeurs puis cliquer sur « Analyser ». Utiliser « Exporter la revue » pour conserver les éléments à transmettre au spécialiste.
5. Pour la campagne IA, revenir au dossier complet E10 et déplier les avis. Les modèles ont reçu les cinq mêmes choix dans deux ordres, puis un dossier avec une seule mesure. Les exemples des groupes Datacenter et Expanded servent ici à vérifier les règles.

## Construction locale sans téléchargement ni inférence

Depuis la racine du dépôt, avec Python 3.12 et Node 22 ou plus récent pour les tests JavaScript, sous Linux.

```bash
export PYTHONPATH=v3-spike/vertical:v3-spike/qa
python3 -B -m gamma_horizon offline ./triage-lab "$(git rev-parse HEAD)"
python3 -B -m unittest -v test_gamma_horizon test_gamma_rag_score
node v3-spike/qa/test_gamma_signal_review.cjs ./triage-lab
```

Le rapport autonome contient les 59 cas et le classement lexical sur les 16 cas E10. La commande `offline` exclut tous les avis IA. Pour reproduire la notation des avis enregistrés, décompresser l’artefact `gamma-horizon` de la CI dans un autre dossier et travailler sur une copie. Utiliser la révision de collecte complète affichée dans le rapport.

```bash
python3 -B -m gamma_horizon review ./copie-recus "$REVISION_COLLECTE"
```

## Format et contrôle

Dans « Mes signaux », télécharger un exemple. Le même moteur fonctionne sans navigateur avec le catalogue construit par le dépôt.

```bash
node v3-spike/vertical/gamma_signal_review.js ./triage-lab/triage.json ./signaux.json
```

Utiliser le catalogue de confiance généré localement. Les apports de l’opérateur ne doivent contenir que les observations. Le champ `schema` vaut `gamma.lab.signals.v1`. Le repère `as_of` est une heure de lecture UTC déclarée, distincte de l’horloge du poste. La collection `signals` contient au plus 32 objets. Chaque objet porte un `id`, une ressource `resource`, un indicateur `metric`, une unité `unit`, un horodatage `at` et une phase `phase`. Les heures respectent le format YYYY-MM-DDTHH:MM:SSZ. Une mesure `baseline` ou `incident` porte une valeur numérique `value`. Un `log` ou un `event` fournit un `message` et peut contenir une valeur de contrôle de l’incident. Le texte est affiché comme donnée. Aucune contradiction sémantique n’est déduite automatiquement du texte libre.

Les observations doivent porter sur une seule série et se situer dans les cinq minutes précédant le repère inclus. Cette durée est un choix de LAB. Un signal répété à l’identique est dédupliqué. Les identifiants contradictoires, une référence déjà en alerte, les unités incompatibles et les séries étrangères ne donnent aucun guide. L’ancienneté est relative au repère fourni, sans garantie de fraîcheur réelle. Les seuils reprennent les contrats existants du LAB, sans calibration de production. Les références du graphe expriment des dépendances possibles.

## Évaluation

Les 16 scénarios E10 complètent les 27 cas Datacenter et 16 Expanded. Ils sont extérieurs aux 43 dossiers de P0.57 et font déjà partie du catalogue de développement. Les règles utilisent neuf associations supplémentaires, les seuils techniques et les seuils historiques des applications et postes de travail. Les deux procédures neutres des services partagés sont conservées. Les correspondances de règles et les notes attribuées aux modèles restent séparées.

Les lots ne contiennent que les signaux publics et le choix de textes. Les entrées Expanded contenant des libellés de scénario dans leurs journaux ne sont pas projetées. La sélection des cinq guides, les consignes, le schéma à champ unique, les deux modèles et la notation reprennent P0.57. Pour un dossier complet, la note exige le bon guide, les deux références et une cause inconnue. Un retrait de mesure exige une abstention explicite. Les rejets restent au dénominateur, y compris si le bon guide manque dans la liste.

Aucun nouvel avis en direct dans le navigateur. Les empreintes vérifient la cohérence des données de test, sans authentifier un agent ou un locataire. Aucune écriture Core, Evidence ou Worker. LAB seulement. PROD DENY, L4 HOLD et CENTRAL inchangée.
