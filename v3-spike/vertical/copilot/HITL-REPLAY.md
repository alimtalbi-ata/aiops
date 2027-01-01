# Relecture des échanges humains dans le rapport GLPI S3

Dans l’export hors ligne de GAMMA, terminer un exercice puis ouvrir **Décision humaine**. Sous chaque demande, réponse ou décision, **Revoir l’événement** place le curseur sur la ligne correspondante du journal complet. **Archives de cette étape** ouvre les pièces LAB de la phase. Une demande et sa réponse ont des positions distinctes et partagent les pièces de leur phase.

Le JSON de reprise conserve la position absolue, sans le texte privé. Le lecteur réimporté affiche les explications prédéfinies du LAB. Aucune écriture GLPI ou Mattermost, aucune autorisation et aucun changement du format gamma.s3.bookmark.v1.

Depuis ce répertoire, avec Playwright et Chromium installés, lancer `python test_hitl_replay.py -v`. Le test utilise un rapport synthétique de refus et des images factices à 1440 × 900 et 1920 × 1080. Il vérifie le clavier, les trois positions, les pièces, le JSON et la reprise. La validation du paquet Studio complet reste distincte.
