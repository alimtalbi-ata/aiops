# Relecture des échanges humains dans le rapport GLPI S3

Dans l’export hors ligne de GAMMA, terminer un exercice puis ouvrir **Décision humaine**. Sous chaque demande, réponse ou décision, **Revoir l’événement** place le curseur sur la ligne correspondante du journal complet. **Archives de cette étape** ouvre les pièces LAB de la phase. Une demande et sa réponse ont des positions distinctes et partagent les pièces de leur phase.

Le JSON de reprise conserve la position absolue, sans le texte privé. Le lecteur réimporté affiche les explications prédéfinies du LAB. Aucune écriture GLPI ou Mattermost, aucune autorisation et aucun changement du format gamma.s3.bookmark.v1.

Depuis ce répertoire, avec Playwright et Chromium installés, lancer `python test_hitl_replay.py -v`. Le test utilise un rapport synthétique de refus et des images factices à 1440 × 900 et 1920 × 1080. Il vérifie le clavier, les trois positions, les pièces, le JSON et la reprise. La validation du paquet Studio complet reste distincte.

## Synthèse des décisions

Dans le rapport final, choisir **Synthèse des décisions**. La revue apparaît si les deux verdicts archivés correspondent à C001 et à la même référence Evidence du dossier. Les explications sont reconstituées. La concordance ne vérifie ni la signature du reçu ni la cause. Le volet dépliable donne la référence de revue et l’empreinte du reçu.

Le bouton de relecture ouvre le motif dans le journal local ou l’escalade en cas de silence. La synthèse ne recopie pas les champs privés. La santé provient du LAB historique et ne mesure pas un effet de l’exercice.

La CI utilise le paquet GLPI synchronisé 18414051942 et les contrôles du commit 59bbd5dd. Elle vérifie les empreintes, limite les changements HTML au lecteur et à la lecture de la revue, puis contrôle les cinq vidéos et six parcours S3 dans chaque résolution. Aucune nouvelle inférence.

## Copilot dans les vues Grafana et Mattermost

Depuis le rapport, fermer le dossier puis choisir Grafana dans les écrans associés ou Mattermost pour le ticket nº 2. Ouvrir GAMMA Copilot puis **Décisions**, ou saisir `/aiops decision`. **Journal IA** donne accès aux détails de la revue et au fil scénarisé.

La réponse distingue les avis historiques de l’exercice GLPI de cette page. Elle ne reprend ni les motifs libres ni les réponses privées. Elle ne transmet rien aux services. Une autre page ne partage pas le journal local. Le bouton exige un ticket S3 et la synthèse vérifie les références Run, Evidence, candidat et préfixe de revue. Cette vérification de cohérence ne valide pas une signature.

La version Copilot repart de la galerie 18414321618 (235a2727). Les tests hors ligne vérifient les deux accès, les références du dossier, le retour GLPI et la disparition de la réponse en changeant de vue.

## Relais des trois tickets dans Studio NOC

Le paquet GAMMA-Studio-Relais-S3 reprend le NOC 18413578082 et remplace la limitation au nº 2 des versions précédentes. Dans les écrans associés de chaque dossier S3, ouvrir GLPI puis Copilot, demander une revue et choisir **Mattermost →**. Dans le canal du ticket, choisir **Reprendre**, saisir un motif local et simuler le choix. **GLPI →** retrouve le verdict. Le bouton **Décisions** de Grafana sépare la revue Copilot de l’exercice structuré du dossier.

Les deux nouveaux écrans réutilisent les captures de canal du relais LAB. La revue en mémoire est isolée par ticket dans la page. Ni brouillon ni motif libre ne sont recopiés dans la réponse de retour. Le rechargement de la page réinitialise cette simulation. Aucun message réel envoyé.

## Reprise après actualisation · Studio hors ligne

Dans ce paquet, actualiser la page conserve les revues Copilot en attente, validées ou refusées dans le même onglet. Fermer le dossier initial, choisir le ticket concerné puis ouvrir Copilot. La réponse précise si la revue a été restaurée. **Effacer la revue de cet onglet** retire uniquement la revue Copilot du ticket actif. Le journal de l’exercice GLPI reste distinct et ne survit pas à une actualisation.

Le générateur calcule dix empreintes SHA-256 publiques par ticket pour les origines et décisions possibles. La seule valeur enregistrée dans sessionStorage est une empreinte liée à la version, au ticket, à l’incident, au Run, à la preuve, à l’empreinte du dossier et à l’état structuré. Aucun texte libre. Les valeurs inconnues ou étrangères au ticket sont ignorées. Une empreinte valide du même ticket reste substituable. Cette vérification ne prouve aucune identité, fraîcheur ou autorisation.

Si le navigateur bloque le stockage, Copilot signale que la reprise n’est pas garantie. La revue reste utilisable en mémoire. La version native conserve son gestionnaire de session existant. Cette version reprend l’assistant du replay 18415305154 du commit bed89397.
