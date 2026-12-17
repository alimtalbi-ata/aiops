# GAMMA Enterprise · Parcours opérateur en LAB

Extension de présentation pour le [package signé 49129015851](https://github.com/alimtalbi-ata/aiops/actions/runs/49129015851), source b35854e1bca2193b76a65e4ad06cbcb92ab09750. L’extension est distincte de la signature du producteur. Elle ne contient ni image, ni identifiant de connexion, ni service supplémentaire.

La page et ses styles sont séparés. Le gestionnaire HTTP livré avec la surcharge ajoute seulement la route de lecture /operator.css avec la même vérification d’origine. Les trois montages sont en lecture seule. La signature OCI ne couvre pas ces fichiers supplémentaires.

## Préparation

Utiliser exclusivement le LAB jetable rootless déjà installé et qualifié avec le projet Compose v3-full-technical-ci. Conserver sa configuration et son environnement. Les fichiers de cette extension doivent rester ensemble hors du bundle signé. Depuis le répertoire de l’extension, vérifier les sommes et définir le chemin absolu de la page.

```bash
sha256sum -c SHA256SUMS
export GAMMA_UI_CSS="$PWD/operator.css"
export GAMMA_UI_HTTP="$PWD/http_demo.py"
export GAMMA_UI_HTML="$PWD/operator.html"
export GAMMA_UI_OVERRIDE="$PWD/compose.gamma-ux.yml"
```

Dans le répertoire du bundle, vérifier que le service gamma utilise la référence exacte du fichier de surcharge, et que la page embarquée a pour SHA-256 9bd10e960f4748d0f429069b0bc69a4113d7bd17cf4bdda3fdd11acf747cd7f9. En cas d’écart, arrêter la procédure. Appliquer le montage en lecture seule sur le seul service gamma.

```bash
docker compose -p v3-full-technical-ci -f compose.yml -f compose.consoles.yml -f "$GAMMA_UI_OVERRIDE" up -d --no-deps --no-build --pull never --wait gamma
```

## Parcours

1. Actualiser la file et filtrer par priorité, état ou identifiant. Le bouton « Créer un exemple LAB » enregistre un incident synthétique dans le LAB.
2. Ouvrir la ligne pour vérifier le contexte et consulter le Twin et les empreintes des preuves.
3. Utiliser les étapes Décision, Vérification et Learn pour naviguer dans le dossier. La navigation ne soumet aucune commande.
4. Les archives Learn S3 et Redis sont des instantanés historiques distincts du Run courant. Les identifiants de comparaison renvoient à leur dossier d’origine. Un identifiant inconnu efface les anciennes preuves.

## Retour à la page d’origine

Depuis le même bundle et le même projet isolé, recréer uniquement gamma sans surcharge. Aucun volume à supprimer.

```bash
docker compose -p v3-full-technical-ci -f compose.yml -f compose.consoles.yml up -d --no-deps --no-build --pull never --force-recreate --wait gamma
```

## 2026-12-16 — Harmonisation UX française

Correctif de présentation dans `vertical/operator.html` : filtres, sélection, suivi et libellés accessibles. Aucun changement de contrat API, image OCI, Policy ou Worker. Tests navigateur et vérification du package non exécutés. Revenir au commit parent du correctif pour annuler le changement, ou retirer la surcharge selon la procédure ci-dessus. La campagne OCI existante est liée à sa branche QA exacte ; ne pas contourner cette restriction.

### File opérateur — second incrément

Les outils de session locale sont regroupés dans un volet repliable ; la création LAB reste accessible directement. Les identifiants DOM et les commandes existantes sont conservés. Le message hors filtre rappelle que le dossier sélectionné reste inchangé. Vérification requise : ouverture du volet au clavier, création LAB, lecture du catalogue et absence de POST lors de la navigation. Tests non exécutés. Rollback : revert du commit 8e57f4213c25dad5dfbd2bb71fbad3e03c40e000.

### Diagnostic et Twin — troisième incrément

Le commit cb2b6845fdd44440e58448d7250ec7882a0aabd4 clarifie les libellés de profondeur, les limites de l’impact potentiel et la distinction entre évaluation par règles et revue IA consultative. Aucun changement de données, de logique ou de droits. Vérifier les libellés accessibles, le rendu des preuves et le maintien de UNKNOWN/DENY dans le navigateur. Tests non exécutés. Rollback par revert du commit.

### Décision HITL — quatrième incrément

Commit 7def490a1ec23d8c0747dbb7e3b60caa46abf9c3 : clarification des titres et avertissements du panneau E17, distinction entre approbation, soumission et vérification. Aucun changement de commande, de droits ou de logique. Les boutons existants sont conservés. Vérifier les états désactivés et les transitions autorisées en LAB ; tests non exécutés. Rollback par revert du commit.

### Verify et Learn — cinquième incrément

Commit b50bbf2c368ee6bb88637b0fbf77266c87099ae4 : huit libellés et descriptions accessibles clarifient le suivi local, la lecture seule, les archives mesurées et les limites des revues historiques. Aucun changement de logique, de données ou de droits. Vérifier la séparation des archives S3/Redis et du Run courant, l’effacement des preuves pour un identifiant inconnu et l’absence de POST en navigation. Tests non exécutés. Rollback par revert du commit.

### Qualification — constat de taille Gamma

Run 49906875719, job 153808977615 : smoke initial GET / échoue sur la condition combinée taille <= 262144 et Cache-Control no-store. Taille UTF-8 du source operator.html : référence 52744d285ce4ae4368ada38488d78fd0f3ebec94 = 295114 octets ; UX 73cb15d43861a6d158371a1f54837de05b9c3112 = 295618 octets. Dépassement source préexistant ; taille HTTP et en-tête non mesurés indépendamment. Ne pas augmenter le seuil sans décision explicite ; distinguer les assertions puis qualifier le rendu et les limites API. Aucun PASS revendiqué. Production non autorisée.

### Qualification — garde de régression

Les commits 49290cd88398ce06262ee413fe1f7cd6fd4d4d15 et 4584fbd3b278b923b6051907788962fee115f513 distinguent les assertions HTTP taille/cache et ajoutent un contrôle de taille source. Ce dernier est attendu en échec tant que le HTML dépasse 262144 octets. Aucun test exécuté. Le serveur existant `vertical/http_demo.py` utilise des routes explicites ; aucun montage CSS seul ne suffit. L’extraction CSS nécessite une évolution coordonnée du serveur et du packaging, distincte du bundle signé. Rollback : revert des deux commits de test. Production non autorisée.

## Barre latérale du dossier

Cette version reprend les fichiers HTML et CSS du [parcours desktop](https://github.com/alimtalbi-ata/aiops/actions/runs/49992500579). Sur un écran de bureau, ouvrir le dossier et comparer son Run et le nombre de preuves avec le volet de gauche. Actualiser la file doit effacer les compteurs. Rouvrir la ligne et utiliser Tab puis Entrée sur les cinq raccourcis. Le focus rejoint chaque étape sans requête réseau. La sélection de Vérification ou Learn ne lance aucune intervention.

Les quatre vues initiales et cinq captures supplémentaires sont conservées dans le dossier gamma-ux des reçus CI. Comparer les empreintes du rapport et celles du paquet. Le contrôle porte sur un incident synthétique, sans inférence ni soumission au Worker.

## Mesures Capacity et portée de la restauration

Le contrôle Chromium applique la fonction de durée installée aux deux horodatages du cas disque de la campagne source e475fc89. L’affichage attendu est 122,62 s. Ce test n’exécute pas de remédiation sur le récepteur.

Le reçu gamma-postgres-restore.json décrit uniquement la base applicative. Le reçu distinct gamma-temporal-databases.json vérifie les bases de persistance et de visibilité après arrêt des écrivains. Il compare les lignes, les colonnes, les index et les contraintes avant et après copie dans un conteneur sans réseau. Les sauvegardes restent en mémoire. Les copies ne sont pas atomiques entre services. Ni le rejeu de l’historique par le serveur ni le collecteur ne sont qualifiés.
