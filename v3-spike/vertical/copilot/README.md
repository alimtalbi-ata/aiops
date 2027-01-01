# GAMMA Copilot · Démonstration isolée

Dans GAMMA servi par http_demo, ouvrir **Tableaux NOC → Intégrations → S3 · Panne → GLPI**. Cliquer sur **Chatbot IA**, puis **Revue HITL**. Lire la preuve, l’avis Analyst et la contre-analyse Critic. Renseigner un motif avant de valider la simulation ou de refuser. Le bouton **Mattermost** affiche le canal de démonstration associé au ticket nº 2. Essayer `/aiops evidence` dans le chatbot.

Le fichier HTML autonome contient tous les écrans. Dans le NOC, la décision sur le ticket nº 2 est visible aussi dans la vue Mattermost de la même page. Elle reste en mémoire jusqu’au rechargement. Changer de dossier annule une saisie inachevée. Le bouton Mattermost → de la revue nº 2 ouvre le canal avec la revue en attente. Cliquer sur Reprendre, saisir un motif puis choisir la décision. Le bouton GLPI → permet de retrouver son résultat. Les fichiers HTML ouverts séparément restent indépendants.

## Applications natives en LAB

Utiliser un profil Chromium de test. Décompresser le ZIP, ouvrir la gestion des extensions, activer le mode développeur et choisir **Charger l’extension non empaquetée** dans le répertoire contenant manifest.json. Actualiser les onglets du LAB. Le portail GAMMA de cette PR intègre déjà le bouton via son serveur de démonstration.

| Application | Écran pris en charge sur 127.0.0.1 |
|---|---|
| GLPI 12 | Port 18080, /front/ticket.form.php, dossiers de démonstration 2, 3 et 4 |
| Mattermost 12 | Port 18065, /aiops-lab/channels/incident-lab pour le ticket 2, incident-lab-3 et incident-lab-4 pour les tickets 3 et 4 |
| Grafana 12 | Ports 13000 ou 3000, URL /d/ des neuf tableaux GAMMA |

L’extension 1.5 synchronise les trois revues entre GLPI et Mattermost dans le même profil Chromium. Ouvrir les deux onglets sur les écrans indiqués, ouvrir la revue dans GLPI puis cliquer sur Reprendre dans le chatbot Mattermost. Les canaux doivent contenir le Run et la preuve du bon dossier. La première décision enregistrée prévaut. La permission storage sert au stockage de session de l’extension. Il conserve la clé du dossier synthétique, son état et les applications d’ouverture et de décision. Les motifs et les questions restent dans la page de saisie. Recharger la page conserve le résultat sans le motif. Fermer le navigateur ou recharger l’extension réinitialise la session.

L’extension n’envoie aucune requête réseau et ne soumet aucun formulaire aux applications. Elle affiche des repères locaux à partir du texte visible des dossiers de test. Ce rapprochement visuel ne constitue aucune authentification. Ne pas utiliser pour autoriser une intervention. Le profil de démonstration historique restreint conserve ses restrictions.

## Origine et limites

Le dialogue reconnaît des sujets prédéfinis et restitue des avis IA existants. La proposition de contrôle en lecture seule est un exemple pédagogique. Le texte saisi ne peut ni autoriser ni exécuter une action. Aucun appel de modèle, envoi de message, changement GLPI, écriture d’audit ou déclenchement Worker. La commande native Mattermost /aiops et le circuit HITL serveur restent indépendants.

Les trois avis C001 ont été rapprochés des tickets, Runs, incidents et preuves dans l’archive de la campagne 49044515561. La cause reste inconnue. Vérification hors ligne depuis le dossier copilot avec le ZIP de l’artefact 16647206897 de la PR #1042.

    python3 check_archive.py 16647206897.zip

## Relais HITL du ticket nº 2

**Revoir le relais HITL** ouvre les trois captures natives du [test Chromium 52860786763](https://github.com/alimtalbi-ata/aiops/actions/runs/52860786763). Sélectionner la demande GLPI, la reprise dans Mattermost puis le résultat dans GLPI. **Retour à la démo** restitue la vue précédente. Le chatbot visible sur une capture est figé. Pour simuler une autre revue, revenir à la démo dans une session neuve.

Le test compare les trois tickets aux enregistrements historiques de la PR #1042 et contrôle les identifiants des messages avant et après la décision. Le brouillon et le motif restent propres à chaque onglet. La décision de simulation survit au rechargement du ticket dans le même profil Chromium. Dans GLPI, Chromium a nécessité une activation DOM des boutons après échec des clics Playwright. Ce test valide la logique et les écrans, sans qualifier la souris sur GLPI natif. Mattermost a reçu les clics Playwright.

Archive native-relay 18285742622 · sha256:49ca2b5a4d635827a3326927e423b100c46b3dc79ac4d1d105e548dbddf1ede1


## Grafana S3 · version 1.1.2

Importer les tableaux gamma-s3-2, gamma-s3-3 et gamma-s3-4 avec une source TestData d’UID `gamma-archive`. Ouvrir le tableau dans un onglet ou actualiser la page. Pour afficher les preuves, le chatbot recherche le ticket, la campagne et une seule paire Run et Evidence concordante. La revue reste dans GLPI ou dans le canal Mattermost lié au nº 2. Dans le LAB GLPI, ouvrir un onglet de travail après connexion puis le réutiliser pour les trois tickets.

## Redis · version 1.1.3

Sur le tableau gamma-redis, le chatbot restitue les mesures archivées quand la référence de campagne, le nom du fichier et le titre concordent. **Preuves** affiche la source des mesures. Ce scénario reste indépendant des trois tickets S3 et ne permet aucune décision.

## Dossier GLPI · version 1.2.0

Dans un onglet de travail authentifié, ouvrir le ticket de démonstration nº 2, 3 ou 4. Cliquer sur **Dossier GLPI** à côté de **Chatbot IA**. L’exercice est local à la page. La demande d’information est renseignée sur le même écran, sans envoi externe. Un second champ identifie le décideur du plan. Cette saisie ne constitue pas une authentification. La revue de diagnostic du chatbot et la décision sur la résolution sont indépendantes. Le contrôle final compare des mesures historiques et ne ferme pas le ticket.

Exporter le journal ou le rapport TXT avant tout rechargement. Les champs saisis sont inclus dans le rapport. Utiliser des données fictives. Les étapes non exécutées après refus, absence de réponse ou échec restent sans résultat de santé. Aucun changement de GLPI, de Mattermost ou de l’infrastructure depuis l’extension.

### Commandes de lecture

Dans le dossier décompressé, avec Python 3, choisir le ticket 2, 3 ou 4 et la phase during ou after. Aucun réseau ni identifiant requis.

    python incident_cli.py 2 during
    python incident_cli.py 2 after
    python incident_cli.py 3 after --archive 16647206897.zip

Les deux premières commandes analysent les extraits livrés. La troisième vérifie aussi les mesures et les références contre le ZIP historique de la PR #1042, à fournir séparément. La CLI renvoie un code non nul si les critères de santé échouent ou si l’archive est incohérente. Le bouton de collecte dans le navigateur analyse localement les mêmes données sans exécuter de shell.

## Version 1.4 · Fil Mattermost par incident

Dans **Dossier GLPI**, choisir **Fil Mattermost**. Les cinq messages de chaque exercice expliquent le rattachement au ticket, le signal retenu par Analyst, les limites relevées par Critic, la question SRE et les conditions de décision. Le fil reste consultable après la décision. Les réponses et motifs locaux se trouvent dans le rapport TXT. Le JSON exclut le texte libre.

| Dossier | Question à résoudre | Risque évité |
|---|---|---|
| 2 · Médias en 503 | Un changement de route ou une maintenance explique-t-il l’incident ? | Intervenir sans distinguer le réseau du stockage |
| 3 · Image en 404 | Le retrait était-il volontaire et quelle version fait référence ? | Rétablir un contenu volontairement retiré |
| 4 · Latence | Quelle était la fenêtre d’injection des 800 ms ? | Confondre le délai de test avec une panne du service |

Ces fils sont des exercices locaux. Le canal incident-lab reste réservé au nº 2. Les deux autres tickets utilisent chacun leur canal dans le LAB jetable. Aucune publication vers Mattermost, aucune transmission des réponses et aucune autorisation d’action. Les avis archivés restent séparés de la notation du diagnostic du Studio.


## Version 1.5 · Relais natif

Dans le profil de test, ouvrir le ticket GLPI et son canal dans deux onglets. Les messages initiaux sont créés et relus par la préparation du LAB, exclusivement sur les instances jetables. Le chatbot vérifie le canal, le Run et la preuve visibles. Une référence contradictoire empêche la revue. Le module de session vérifie à nouveau le chemin et la clé du ticket. La décision est locale à la session Chromium. Elle ne modifie ni les messages ni le ticket GLPI et n’accorde aucun droit à un Worker. Les rapports du dossier pédagogique suivent un parcours distinct.

Pour revoir les 18 captures natives, utiliser le ZIP original de l’artefact native-relay du [run 53028036321](https://github.com/alimtalbi-ata/aiops/actions/runs/53028036321) pendant sa durée de rétention. Depuis v3-spike/vertical, exécuter la commande suivante.

    python copilot/export_demo.py GAMMA-Relais-HITL.html --relays native-relay.zip

Le générateur refuse une archive dont l’empreinte diffère. L’export autonome conserve les captures après expiration de l’artefact. Les trois boutons S3 ouvrent les séquences correspondantes. Les boutons de la capture sont figés. Revenir à la démo pour pratiquer une revue locale.

## Dossiers avec captures par étape

    python copilot/export_demo.py GAMMA-Dossiers-S3.html --dossiers native-relay.zip

Le même ZIP vérifié alimente la consultation des dossiers. Cliquer sur la vignette du volet droit pour consulter le ticket, le signal Grafana, les messages, la demande HITL ou les suivis associés à l’étape. Cliquer sur l’image pour l’agrandir. Échap ou **Retour au dossier** conserve le brouillon. Une capture ne valide aucune décision. Après un refus ou une escalade, les étapes de simulation et de santé non exécutées ne proposent pas de résultat. Le rapport permet de comparer le retour historique dans GLPI à l’exercice local.

Les mesures CLI et de santé proviennent des extraits de la campagne 49044515561. Le retour dans GLPI et les échanges du LAB sont archivés séparément de la saisie en cours. Les champs libres restent dans la page et dans le rapport TXT local.

### Revue du rapport dans l’export hors ligne

Avec `--dossiers`, la dernière étape regroupe la demande et la décision humaines, les avis Analyst et Critic, les cinq messages scénarisés et le contrôle de santé. Chaque rubrique permet de rouvrir les documents du ticket. Les motifs privés sont rendus comme texte local. Le verdict de la campagne 53028036321 reste distinct du choix de l’exercice. Après un refus ou une escalade, seules les mesures initiales sont proposées dans la rubrique Santé. Le rapport TXT et les événements de navigation Studio conservent leur format.

Dans le rapport final, « Revoir le parcours » parcourt les entrées horodatées du journal de la session. Le curseur et les boutons permettent de revenir sur la demande, la réponse, le motif et les vérifications effectuées. La dernière entrée donne la suite à prévoir. Après une escalade sans réponse ou un échec du précontrôle, le lecteur s’arrête à cet événement. La consultation ne rejoue aucune commande et ne crée aucun marqueur Studio. Le journal reste dans l’onglet et le rapport TXT peut être téléchargé avant fermeture.

### Conserver la position de lecture après fermeture

Dans « Revoir le parcours », télécharger le JSON à la position souhaitée. Dans une nouvelle session hors ligne, sélectionner le même ticket et utiliser « Ouvrir un parcours JSON » sous la vignette. Les boutons numérotés permettent de consulter les documents de chaque événement. La fermeture restitue le formulaire en cours.

Le format gamma.s3.bookmark.v1 contient uniquement les références du dossier, les titres prédéfinis, les heures UTC et l’index. Les explications sont relues à partir des données de démonstration embarquées. Les noms et les textes saisis restent exclus. Le TXT complet peut contenir ces données privées. Le JSON est un aide-mémoire local non authentifié. Il ne prouve aucune décision et ne restaure aucun droit. Le lecteur limite les fichiers à 8 Kio, contrôle les références, le parcours, la chronologie et la position. Il reste séparé des vidéos et marqueurs Studio.

### Synchronisation HITL de l’extension 1.5.1

Une lecture périodique ne verrouille plus les boutons. L’ouverture ou la décision rend sa réponse obsolète, y compris si elle se termine en erreur. Pendant une écriture, les autres écritures et les lectures restent bloquées dans cet onglet. Le service worker sérialise toujours les décisions des deux applications. Le motif reste privé dans l’onglet gagnant.

Le contrôle Chromium check_session.cjs crée une copie temporaire de l’extension où la réponse réelle du service worker est retenue puis rejetée après la saisie ou la décision. Il vérifie le maintien des deux formulaires, la convergence après deux choix opposés et la confidentialité des motifs. Le scénario contrôlé démontre un conflit possible sans attribuer rétrospectivement le délai du premier essai à une cause certaine.

### Campagne native GLPI et Mattermost 1.5.1

Utiliser le ZIP original native-relay de la [campagne 53148320598](https://github.com/alimtalbi-ata/aiops/actions/runs/53148320598) avec `--relays` ou `--dossiers`. L’archive 18405024467 est vérifiée par son empreinte SHA-256 `9e73f7dd94188fd71f4432927cfb8a498999bec328872d83c6ac4290aadde664`. L’ancienne campagne 53028036321 reste lisible.

Les sept vues par ticket montrent la demande GLPI, le canal, la reprise et les avis dans Mattermost, la décision relue après rechargement du canal, le retour GLPI puis la relecture du ticket. Dans le dossier complet, les trois captures supplémentaires par ticket montrent la réception, le signal Grafana et les suivis privés du LAB. Le rapport donne accès à la décision archivée via les rubriques Décision humaine et Mattermost.

Le LAB jetable charge l’extension du commit f9aa91ce. Cinq messages synthétiques par canal sont préparés par le test, relus et comparés après la décision. Les brouillons et les motifs visibles dans les captures avant décision sont fictifs. L’extension partage le statut dans un seul profil Chromium. Elle ne modifie aucun message, ne réplique pas les motifs et ne clôture pas le ticket. Le lecteur hors ligne ne communique pas avec les applications.

### NOC S3 hors ligne

Dans la colonne droite, « NOC S3 · Mesures et Grafana » ouvre les mesures de la campagne 49044515561 et la capture Grafana du ticket. Les mêmes graphiques sont disponibles dans les preuves de collecte et de santé, notamment en relecture. Le bouton « Tableau seul » masque les barres.

Les codes HTTP et les durées sont distincts. La règle des 500 ms appartient au scénario de latence. Les durées partagent une échelle linéaire par ticket. Le contrôle historique est comparé par chemin S3. Un objet non remesuré reste sans valeur et sort du dénominateur des indicateurs de contrôle. Les archives ne prouvent aucun effet de la simulation. Un refus, une escalade ou un précontrôle échoué ne donnent pas accès aux mesures postérieures dans le bilan.

### Télécharger les preuves depuis le dossier ou la relecture

Dans la fenêtre de consultation, le lien sous les documents enregistre la capture affichée au format PNG ou les mesures au format CSV. Sur la vue Grafana, le second lien fournit le JSON importable avec la source TestData gamma-archive. La génération vérifie l’empreinte du tableau, son identifiant et ses références au scénario, au Run et à la preuve.

Le CSV de collecte contient uniquement les lectures pendant l’incident. Celui de santé contient aussi les lectures de contrôle réellement archivées. Un objet non remesuré n’a aucune ligne de contrôle. Les temps sont exprimés en millisecondes avec trois décimales. Les fichiers proviennent des archives synthétiques et excluent les saisies de la session en cours. Les captures peuvent montrer des saisies fictives du LAB.
