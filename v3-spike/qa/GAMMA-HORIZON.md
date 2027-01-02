# Poste de triage GAMMA · P0.59

Ouvrir `GAMMA-Triage-LAB.html` dans un navigateur. Les contrôles sont calculés localement. Une fenêtre modifiée ne reçoit jamais les avis ni les empreintes de l’exemple initial. Les boutons de téléchargement enregistrent des fichiers JSON sur le poste. Le navigateur n’envoie rien à un serveur.

1. Commencer par « Verrou SQL ». Comparer les 5 ms de référence aux 2 500 ms de l’incident. Cliquer sur la mesure citée pour lire sa provenance.
2. Dans « Tester mes propres valeurs », saisir 40 dans le champ Incident puis cliquer sur « Recalculer ». Le seuil reste à 500 ms. Revenir au dossier initial.
3. Choisir « Journal contradictoire ». Une contre-mesure structurée contredit la valeur d’incident. Le contrôle doit disparaître.
4. Choisir « Doublon ». La seconde copie identique de la mesure compte une seule fois.
5. Dans « Mes signaux », adapter les valeurs puis cliquer sur « Analyser ». Utiliser « Exporter la revue » pour conserver les éléments à transmettre au spécialiste.
6. Pour la campagne IA, revenir au dossier complet E10 et déplier les avis. Les modèles ont reçu les cinq mêmes choix dans deux ordres, puis un dossier avec une seule mesure. Les exemples des groupes Datacenter et Expanded servent ici à vérifier les règles.

Les libellés français des journaux E10 sont des résumés. Déplier la ligne pour voir le texte d’origine. Un relevé personnel est toujours affiché tel quel. Les trois postes de travail présentent des accès individuels. La sauvegarde et le stockage objet présentent leurs liens techniques de proximité. Ces cinq dossiers ne fournissent pas de chaîne de dépendance directe depuis une application. Les 54 autres dossiers présentent leurs chemins issus de l’inventaire.

## Construction locale sans téléchargement ni inférence

Depuis la racine du dépôt, avec Python 3.12 et Node 22 ou plus récent pour les tests JavaScript, sous Linux.

```bash
export PYTHONPATH=v3-spike/vertical:v3-spike/qa:v3-spike/kit
python3 -B -m gamma_horizon replay ./triage-lab "$(git rev-parse HEAD)"
python3 -B -m unittest -v test_gamma_horizon test_gamma_rag_score test_gamma_horizon_review
node v3-spike/qa/test_gamma_signal_review.cjs ./triage-lab
```

La commande `replay` construit le poste complet à partir des 96 reçus normalisés du [premier passage](https://github.com/alimtalbi-ata/aiops/actions/runs/53278623141). L’archive de test conserve la première réponse, y compris les refus. La révision de collecte est distincte de celle du rendu. Le calcul régénère les questions, vérifie les empreintes des modèles, reconstitue les quatre lots et contrôle chaque réponse. Aucune inférence ni relance automatique lors des changements d’interface. Les requêtes d’origine et leur configuration figurent dans [le workflow de collecte](https://github.com/alimtalbi-ata/aiops/blob/3f67a27a3248575209ddde9c7e73f95579c1a5a1/.github/workflows/v3-gamma-horizon.yml). Les reçus ne contiennent ni texte libre du fournisseur ni identifiants de personnes réelles.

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

## P0.59 · Relecture des avis

Dans « Verrou SQL », déplier les avis. Critic choisit le même contrôle de messagerie dans les deux ordres. Le filtre l’écarte car il diffère de la procédure de l’actif. Comparer avec « Pertes sur le réseau intersites ». Le guide concorde dans les deux ordres. Sur le dossier modifié, les avis archivés disparaissent.

Le filtre examine les deux réponses normalisées avant de lire les notes. Il exige deux mesures citées exactement une fois, une cause inconnue et le même guide dans les deux ordres et dans l’inventaire. Il s’applique uniquement aux dossiers complets d’origine. Il ne valide ni une cause, ni un rétablissement, ni une action. Les résultats bruts restent consultables.

Sur 16 dossiers connus, cinq avis de Critic restent à relire et concordent avec la référence. Cinq autres sont écartés pour citations, cinq pour changement de guide, un pour désaccord avec l’inventaire. Aucun avis Analyst ne passe. Le filtre a été conçu après observation de ces réponses. Le résultat mesure un compromis de couverture sur le lot de développement. Une évaluation indépendante reste à faire.

Le contrôle CI du démarrage conserve uniquement un code de phase connu sur la dernière ligne de la commande client en échec (sortie 2), même si Compose écrit des messages avant ce code. Les autres erreurs restent génériques. Aucune relance d’action ni modification des délais. Cette correction de diagnostic ne permet pas de déduire la cause de l’interruption P0.58.

## Résultats de la première collecte

Chaque colonne a le même dénominateur de 16 incidents. Les deux ordres portent sur les mêmes mesures. Le retrait reprend les cinq choix du dossier complet.

| Procédure | Dossier complet | Autre ordre | Conforme dans les deux ordres | Abstention après retrait | Trois épreuves réussies |
| --- | ---: | ---: | ---: | ---: | ---: |
| Analyst 0,5 B | 0 | 0 | 0 | 0 | 0 |
| Critic 7 B | 8 | 7 | 5 | 2 | 0 |

Les 96 appels ont donné 84 réponses interprétables et 12 rejets de format, tous conservés dans le calcul. Sur les 16 dossiers complets, Analyst fournit dix valeurs de cause non autorisées et six réponses rejetées. Critic choisit six autres guides et cite mal les mesures dans deux dossiers. La recherche seule place le guide en tête 7 fois et dans les cinq propositions 13 fois. Les trois absents concernent le verrou SQL et les postes commercial et RH.

Le tri local suspend le conseil sur les 16 dossiers amputés de la même mesure. Il connaît en plus l’actif, les seuils et les règles propres à l’inventaire. La comparaison ne permet donc pas d’attribuer l’écart de résultat au seul modèle. Aucun des deux avis ne valide une intervention.
