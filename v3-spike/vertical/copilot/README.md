# GAMMA Copilot · Démonstration isolée

Dans GAMMA servi par http_demo, ouvrir **Tableaux NOC → Intégrations → S3 · Panne → GLPI**. Cliquer sur **Chatbot IA**, puis **Revue HITL**. Lire la preuve, l’avis Analyst et la contre-analyse Critic. Renseigner un motif avant de valider la simulation ou de refuser. Le bouton **Mattermost** affiche le canal de démonstration associé au ticket nº 2. Essayer `/aiops evidence` dans le chatbot.

Le fichier HTML autonome contient tous les écrans. Dans le NOC, la décision sur le ticket nº 2 est visible aussi dans la vue Mattermost de la même page. Elle reste en mémoire jusqu’au rechargement. Changer de dossier annule une saisie inachevée. Le bouton Mattermost → de la revue nº 2 ouvre le canal avec la revue en attente. Cliquer sur Reprendre, saisir un motif puis choisir la décision. Le bouton GLPI → permet de retrouver son résultat. Les fichiers HTML ouverts séparément restent indépendants.

## Applications natives en LAB

Utiliser un profil Chromium de test. Décompresser le ZIP, ouvrir la gestion des extensions, activer le mode développeur et choisir **Charger l’extension non empaquetée** dans le répertoire contenant manifest.json. Actualiser les onglets du LAB. Le portail GAMMA de cette PR intègre déjà le bouton via son serveur de démonstration.

| Application | Écran pris en charge sur 127.0.0.1 |
|---|---|
| GLPI 12 | Port 18080, /front/ticket.form.php, dossiers de démonstration 2, 3 et 4 |
| Mattermost 12 | Port 18065, /aiops-lab/channels/incident-lab avec le Run et la preuve du ticket 2 |
| Grafana 12 | Ports 13000 ou 3000, URL /d/ des cinq tableaux gamma |

L’extension 1.1 synchronise la revue nº 2 entre GLPI et Mattermost dans le même profil Chromium. Ouvrir les deux onglets sur les écrans indiqués, ouvrir la revue dans GLPI puis cliquer sur Reprendre dans le chatbot Mattermost. Les tickets 3 et 4 restent réservés aux vues GLPI correspondantes. La première décision enregistrée prévaut. La permission storage sert au stockage de session de l’extension. Il conserve la clé du dossier synthétique, son état et les applications d’ouverture et de décision. Les motifs et les questions restent dans la page de saisie. Recharger la page conserve le résultat sans le motif. Fermer le navigateur ou recharger l’extension réinitialise la session.

L’extension n’envoie aucune requête réseau et ne soumet aucun formulaire aux applications. Elle affiche des repères locaux à partir du texte visible des dossiers de test. Ce rapprochement visuel ne constitue aucune authentification. Ne pas utiliser pour autoriser une intervention. Le profil de démonstration historique restreint conserve ses restrictions.

## Origine et limites

Le dialogue reconnaît des sujets prédéfinis et restitue des avis IA existants. La proposition de contrôle en lecture seule est un exemple pédagogique. Le texte saisi ne peut ni autoriser ni exécuter une action. Aucun appel de modèle, envoi de message, changement GLPI, écriture d’audit ou déclenchement Worker. La commande native Mattermost /aiops et le circuit HITL serveur restent indépendants.

Les trois avis C001 ont été rapprochés des tickets, Runs, incidents et preuves dans l’archive de la campagne 49044515561. La cause reste inconnue. Vérification hors ligne depuis le dossier copilot avec le ZIP de l’artefact 16647206897 de la PR #1042.

    python3 check_archive.py 16647206897.zip
