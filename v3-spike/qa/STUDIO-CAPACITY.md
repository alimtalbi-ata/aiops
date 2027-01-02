# Capacité LAB — revue humaine et suivi

Décompresser l’artefact GAMMA-Studio-Twin puis ouvrir index.html et choisir **Capacité LAB**. Le Studio relit les deux campagnes de #1219 en local. Les 18 épisodes et leurs 36 captures GAMMA sont distincts des tickets S3 et des exercices CMDB.

## Rejouer une demande

1. Choisir le passage 2, le quota disque puis **Refus et escalade**.
2. Ouvrir **Revue humaine**. Citer une mesure en défaut et, pour comparer, une référence. Les 64 Kio libres passent à 4 Kio. Analyst propose un candidat, Critic le conteste.
3. Choisir **Demander un complément d’information**. Justifier la question, puis sélectionner **Simuler la réponse**. Pour différer, choisir **Voir le replay et exporter**, exporter en JSON puis utiliser **Reprendre une revue** et **Traiter la demande**.
4. Saisir une réponse fictive ou sélectionner **Aucune réponse**. Justifier la nouvelle orientation et comparer au replay. Sans réponse, seule l’escalade est proposée. La préparation d’une intervention exige un épisode avec accord et rétablissement vérifié ainsi qu’une référence et une mesure en défaut. Elle ne lance rien.
5. Les deux brouillons GLPI et Mattermost distinguent le récit tiré des archives et les annotations locales. **Imprimer avec mon avis** inclut les annotations. **Rapport PDF** conserve le rapport d’origine. Exporter le suivi avant de quitter.

## Contrat de reprise

Le format GAMMA_CAPACITY_REVIEW_V1 reste accepté. GAMMA_CAPACITY_EXCHANGE_V1 ajoute la question du scénario, la réponse déclarative ou son absence et le nouvel avis lié à la même demande. La reprise vérifie les champs et les mesures contre l’archive, sans authentifier l’auteur ni le texte. Ne saisir aucun secret. Taille limite de 32 Kio.

Les tests de studio-pack.yml vérifient 42 choix avec réponse et 18 escalades sans réponse, les substitutions de dossier et d’archive, les droits ajoutés, le scénario disque en Chrome hors ligne, l’impression des rapports d’origine et la reprise JSON. La capture de démonstration se trouve dans capacity/exemple-suivi.png.

Aucune modification de GLPI, Mattermost, du Worker ou des replays. Cause inconnue. L4 HOLD. Production DENY.

## Conserver le rapport annoté

Une fois la comparaison ouverte, choisir **Rapport autonome HTML**. Le document contient les mesures, l’avis local et les captures PNG du seul épisode sélectionné. Les mesures de recontrôle et de santé sont identifiées comme hors exercice. Les références de contexte restent distinguées de celles de l’incident. Le fichier fonctionne hors ligne, sans script. Pour une copie PDF, l’ouvrir dans le navigateur et imprimer au format A4.

Sur le tableau de bord, **Rapport annoté PDF** ouvre un exemple disque avec escalade. Pour le rejouer, enregistrer **JSON à reprendre** puis sélectionner ce fichier dans **Reprendre une revue**. Le texte de la réponse a été saisi pour la démonstration. Les 18 PDF historiques restent indépendants des avis saisis. Un rapport exporté inclut le texte de l’exercice et les captures. Vérifier leur contenu avant de les partager.

## Suivre la décision dans le NOC

Choisir un passage, une famille et une issue. Les quatre boutons **Signal**, **Avis IA**, **Investigation** et **Bilan** permettent de parcourir le dossier. Le cadre turquoise identifie les mesures associées et les paragraphes correspondants dans **Suivi GLPI et Mattermost**. L’avis s’appuie sur les relevés initiaux. Le recontrôle et la mesure de santé restent séparés. Le parcours est une lecture thématique du dossier complet, sans simulation d’horodatage des messages.

Les captures proviennent de GAMMA. Quand aucune vue propre à une étape n’existe, la légende indique la réutilisation de la capture de contexte. Les textes GLPI et Mattermost sont des brouillons locaux. La récidive consultative ne dispose ni de recontrôle ni de preuve de retour à la normale.

## Interroger le dossier

Depuis le NOC, **Assistant du replay** ouvre les extraits de l’étape sélectionnée. Dans le suivi, **Assistant GLPI** et **Assistant Mattermost** ouvrent respectivement les notes et les messages proposés. Choisir un thème ou saisir une question comme « Pourquoi cette décision ? ». **Voir dans le dossier** positionne le lecteur sur le paragraphe source.

La recherche par mots-clés couvre le dossier complet, y compris le bilan. Elle ne sollicite aucun modèle et ne transmet aucune donnée. La rubrique HITL sépare la réponse simulée des observations archivées. Fermer le dialogue efface la conversation. La première pression sur Échap ferme uniquement l’assistant. Aucune action sur les applications natives.

## Depuis le portail du Studio · replays S3

Sur la page d’accueil, choisir un des cinq parcours S3 puis **Grafana**. Dans la visionneuse, **Assistant de la capture** ouvre les lectures de l’incident et leurs références. Pour une lecture lente, comparer les durées au seuil de 500 ms même si les codes HTTP sont à 200. Les séries de contrôle déjà visibles dans les images Grafana sont historiques. Elles ne suffisent pas à établir le rétablissement du parcours choisi.

La recherche utilise le repère de la capture agrandie, même si la vidéo est positionnée plus loin. Échap revient à l’image. Un clic sur l’horaire de la réponse ferme les deux fenêtres et rejoint la scène. L’assistant de la vidéo propose aussi **Grafana** à partir de la première vue du tableau. La mention du bilan dépend du repère atteint dans le parcours sélectionné. Les tableaux et messages restent des archives de démonstration, sans connexion aux services.

## Comparaison GLPI et Mattermost dans le Studio S3

Sur le portail, sélectionner un parcours puis **Grafana → Comparer GLPI et Mattermost**. Depuis la galerie, le même bouton est disponible sur chaque capture. La comparaison ouvre volontairement deux moments distincts du parcours complet, même si la vidéo est en pause avant les messages. Les onglets **Analyst**, **Critic** et **Demande HITL** montrent les captures, les explications et les horaires de chaque côté. Le rattachement se fait par les événements du même enregistrement. La première occurrence est retenue pour éviter les retours sur Analyst en fin de vidéo. Une paire incomplète est omise.

Échap ferme la comparaison sur la capture initiale. **Agrandir** sélectionne un des deux moments sans déplacer la vidéo. **Assistant de la capture** respecte alors le repère choisi. **Voir dans le replay** déplace le lecteur. Les échanges sont simulés et les explications reconstituées.

### Décision et bilan

Le quatrième onglet de **Comparer GLPI et Mattermost** juxtapose le dernier message simulé de coordination et la suite du rapport GLPI. Le fil s’arrête à la demande de décision. Les réponses et les décisions sont lues dans les suivis du ticket. Les horaires UTC ouvrent les repères de la vidéo, qui peuvent correspondre à un changement d’écran. Le bouton **Agrandir** en tête de la colonne GLPI ouvre directement la capture du rapport.

Le parcours sans réponse reste suspendu. Un refus ne déclenche aucune exécution. Une autorisation de simulation peut encore aboutir à un échec au précontrôle. Seuls les deux parcours avec mesures après intervention affichent les résultats de santé historiques. Aucune clôture réelle ni transmission à Mattermost.

## Mesures et santé des parcours S3

Dans **Vue NOC → Mesures et santé**, sélectionner un parcours à gauche ou filtrer par incident en haut. La vue compare les lectures de chaque objet avec une échelle linéaire commune au parcours sélectionné. Les codes HTTP et les durées sont affichés séparément. Le trait vertical indique le seuil de 500 ms du scénario de latence. Pour une erreur HTTP, une durée faible peut simplement indiquer un refus rapide.

Les valeurs de contrôle proviennent uniquement du suivi de santé du parcours sélectionné. Un contrôle absent ne reçoit ni barre ni durée. Le bilan conserve le motif quand une demande reste sans réponse, que le plan est refusé ou que le précontrôle échoue. Les boutons ouvrent les repères vidéo correspondants. Les mesures sont historiques et ne décrivent pas la santé actuelle.

## Avis IA et HITL du NOC S3

Dans **Vue NOC → Avis IA et HITL**, choisir le parcours. La vue rapproche les verdicts Analyst et Critic, la politique, la réponse humaine et le bilan du même enregistrement. Les deux avis portent sur une preuve commune. Leur accord ne confirme pas la cause et ne donne aucun droit d’action. Les justifications sont reconstituées et les échanges sont simulés. En l’absence de réponse, la vue affiche l’attente sans inventer de décision.

Les boutons ouvrent les repères du ticket ou de Mattermost. Basculer entre **Mesures et santé** et **Avis IA et HITL** conserve le parcours même lorsque deux variantes ont le même Run et la même preuve. Le rapport GLPI donne la suite à vérifier.

### Captures du parcours depuis les avis

Dans **Vue NOC → Avis IA et HITL**, choisir **Captures** sous un avis. La visionneuse s’ouvre sur le repère du rôle sélectionné, ou sur la question pour le bloc humain. Le menu présente les images disponibles du parcours complet avec leurs horaires vidéo. Les entrées « Fil » correspondent aux échanges Mattermost simulés. Les images CLI et Décision sont sélectionnées par leur libellé exact dans la vidéo, indépendamment de l’heure de rédaction du suivi. Le parcours sans réponse ne comporte aucune image de décision humaine.

Échap ou **Retour au NOC** conserve le filtre, le parcours et la position du lecteur. **Voir dans le replay** ouvre la vidéo du parcours affiché au repère de la capture. L’affichage ne produit ni approbation ni intervention.

### Parcours complet des captures S3

Les cinq parcours affichent les 111 images archivées dans l’ordre vidéo. Utiliser les flèches gauche et droite pour avancer ou reculer. Cliquer sur l’image pour l’agrandir puis faire défiler le détail. Le zoom se réinitialise à chaque changement de capture.

Les textes de suivi GLPI sont rapprochés par thème. Un horaire indique la position de l’image dans la vidéo et ne constitue pas un horodatage de rédaction du ticket. L’image d’attente garde la question ouverte. La réponse figure avec la proposition, ou le rapport indique l’absence de réponse. Seuls les contrôles effectivement archivés présentent des mesures après action. Un retour à Analyst après le rapport est signalé comme relecture.

## Rapport illustré des replays S3

Sous la vidéo, **Rapport illustré PDF** ouvre le téléchargement du dossier du parcours sélectionné. Les cinq premières pages reprennent le rapport de synthèse. Une page paysage par capture suit dans l’ordre vidéo. Utiliser le zoom du lecteur PDF pour lire les écrans. Les horaires des captures sont relatifs au début de la vidéo. Les suivis sont rapprochés par thème. Les explications sont reconstituées et le fil Mattermost est simulé.

Chaque page illustrée indique le Run, la preuve et l’empreinte SHA-256 du WebP source vérifiée lors de la génération. Le PDF est un rendu de consultation. Les WebP originaux et leurs empreintes restent dans l’archive Studio. Les réponses saisies dans les exercices locaux ne sont pas incluses. Le lien **Rapport PDF** conserve la version courte.
