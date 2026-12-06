# AIOPS V3 Enterprise · Plan de convergence de la démonstration

## Décision de pilotage

Livrer **une version LAB installable, puis deux parcours démontrés de bout en bout**. Une vidéo multilot, une réception à froid et un reçu ChatOps sont des preuves utiles, mais ne doivent pas être additionnés comme un PASS intégré. Reprendre ce qui existe ; ne lancer qu’un contrôle ciblé quand une capacité ou un candidat change.

| Priorité | Propriétaire | Sortie attendue | Ne pas faire |
|---|---|---|---|
| P0, garder les octets | C | Preuve de copie privée des archives exactes, ou blocage d’accès chiffré avant échéance : `15859657056` samedi 17 h 00 ; `15887939508` samedi 22 h 04 ; `15900256320` dimanche 00 h 24, Paris. | Reconstruire pour remplacer l’original ; partager publiquement ; répéter producteur/réception. |
| P0, décider sur le candidat | D ; C seulement après GO | GO LAB/HOLD indépendant sur #1035, head `4a238661`, merge `bd9c4bd5`, arbre `820685ae` et parents ordonnés. Documenter le premier manque décisif avant de demander une CI. | Fusionner sans GO exact ; projeter le PASS de la distribution ou de la vidéo sur #1035. |
| P1, bâtir deux épisodes | B | Choisir dans les dossiers vCenter, NAS et réseau un épisode récupéré et un refus/non-récupération d’une autre famille. Pour chacun : une fiche avec SHA, Run, incident, avant/après, Policy, état Worker/Verify/Learn et relecture après redémarrage si réellement couverte. | Faire passer un Run de comparaison, une simulation ou un autre LAB pour la même exécution. |
| P1, améliorer les plans | A | Une fiche visuelle par action : plan de contexte, gros plan lisible, preuve et limite. Priorité au résultat d’exécution n8n, à la mesure SQL liée et aux vues réellement utiles de GAMMA. Réutiliser GLPI et Mattermost déjà vérifiés. | Maquettes, logos, écrans d’accueil, canvas n8n seul présenté comme exécution, réglages ou secrets visibles. |
| P2, revue et delivery | CENTRAL + PO | Un tableau unique de 3 lots ouverts maximum, un propriétaire par lot, avec preuve, blocage et déclencheur de reprise ; deux guides français et vidéo cohérents avec le candidat. Vérifier la disponibilité de Sillage ou Live pour l’enregistrement ; aucune substitution sans accord. | Compter les rapports ou les images génériques comme livrables terminés. |

## Baselines à garder séparées

- OCI unifié : producteur `8a08bef1 / 47445450016`, récepteur `c4698a3d / 47446807586` : 17 images importées, 13 services démarrés sans sources, 4 images de recette non exécutées. Aucun scan ni PASS métier ajouté.
- Workflow installé n8n → GAMMA/PostgreSQL → GLPI : `ed1ad76a / 47443072930`, `RUN-78770B43CDDD8FD5`, ticket n° 1, deux preuves, rejouage refusé, zéro remédiation. Capture GLPI vérifiée.
- Éditeur n8n natif : `d486f5d8 / 47434890928`, import et affichage sans exécution ; la recette de résultat dans l’UI `47436758033` reste arrêtée sur HTTP 401. Pas de nouveau test complet pour ce défaut d’interface.
- Mattermost : `76824529 / 47448150435`, `RUN-CI-CONTEXT`, réponse native éphémère, deux preuves et décision DENY. Ce LAB source n’est pas le parcours GLPI installé.

## Contrat de capture : une action, une preuve, une limite

Chaque plan comporte : **application et action** ; **qualification du signal** (mesuré, synthétique ou simulé) ; **Run/incident** s’il y en a un ; **SHA/CI + empreinte du PNG** ; **limite visible**. Garder le PNG natif 1920 × 1080 non modifié, puis le recadrer au montage en annonçant « détail du plan ». Laisser le temps de lire : viser un écran de contexte puis 6 à 10 secondes sur la zone qui prouve le résultat. Inspecter le frame exporté. Les identifiants sont du LAB ; ne pas capturer de jetons, secrets, données de tiers ni URL authentifiées.

| Écran | Ce qu’on doit pouvoir lire |
|---|---|
| Portail / GAMMA | Identité, chronologie, provenance de l’hypothèse, décision, état de la vérification et pourquoi Learn a écrit ou non. |
| n8n | Nœud, exécution, statut et sortie portant le Run exact ; indiquer « éditeur seul » si ce résultat n’existe pas. |
| Temporal | Workflow/activité réellement consultés, ID, état et lien vérifié au Run ; distinguer relecture et activité métier. |
| Prometheus → Grafana | Nom de la cible et de la métrique, fenêtre temporelle, valeur avant/après, et attribution à l’incident uniquement si prouvée. |
| PostgreSQL | Résultat d’une lecture bornée et expurgée : Run, incident, mode et compteur de reçus d’exécution. Aucun écran de connexion ni chaîne d’accès. |
| GLPI / Mattermost | Ticket ou message éphémère, Run visible, preuves lisibles, état sans écriture métier ou décision de refus comme vérifié. |

## Mode non bloquant

Les cinq horaires ne changent pas. En complément, le PO reprend à chaque événement GitHub pertinent déjà connecté et au plus toutes les 30 minutes pour le suivi planifié. Le statut utilisateur reste horaire ; messages intermédiaires seulement sur résultat, arbitrage ou échéance utile. Si une CI, une preuve D ou un accès attend : garder le propriétaire, désigner une condition de reprise observable et lancer une action disjointe. Après deux vérifications inchangées, modifier l’approche (découpage, réaffectation ou escalade utile) sans dupliquer les exécutions.

## Relais D : vérifier le candidat exact sans relancer la CI

Lecture du 05/12 à 20 h 50 Paris. Les réponses GitHub brutes `GET /repos/alimtalbi-ata/aiops/git/commits/bd9c4bd59e762a65184ebc07844cdc13efe40d1f` et `GET /repos/alimtalbi-ata/aiops/commits/bd9c4bd59e762a65184ebc07844cdc13efe40d1f` concordent :

| Champ | Identité |
|---|---|
| Parent 1, CENTRAL | `ef8dc21b052416f2e1fdc9e5dba449b464505fe4` |
| Parent 2, tête #1035 | `4a2386612e308a734980e552fe27de1b11e00afd` |
| Merge de recette | `bd9c4bd59e762a65184ebc07844cdc13efe40d1f` |
| Arbre du merge | `820685ae99b245796c523f434a6ac5a8fa652a61` |

Le listing Actions associé à la tête #1035 donne **19 SUCCESS, 3 SKIPPED**. Pour les trois contrôles E32 ci-dessous, le journal du job contient un reçu `V3_CI_CHECKOUT_BINDING` : le **merge** a réellement été checkout, avec les deux parents exacts dans cet ordre. C’est une vérification complémentaire à l'affichage du **head** dans le listing Actions.

- [Campagne Worker E32](https://github.com/alimtalbi-ata/aiops/actions/runs/47154713282/job/144425450666).
- [Revue IA et journal Evidence E32](https://github.com/alimtalbi-ata/aiops/actions/runs/47154713254/job/144425448305).
- [Verify sur service E32](https://github.com/alimtalbi-ata/aiops/actions/runs/47154712860/job/144425449276).

Ce rattachement répond au manque de parents/arbre relevé dans le [HOLD indépendant](https://github.com/alimtalbi-ata/aiops/pull/1035#issuecomment-7420654173). Il ne prouve ni disponibilité durable des originaux OCI ni parcours sur le paquet unifié. D conserve le verdict LAB/L4 et C seul peut fusionner après GO exact. Aucun workflow relancé.

### Preuve de conservation distincte disponible pour D

Le [job 144442014712](https://github.com/alimtalbi-ata/aiops/actions/runs/47159310904/job/144442014712) a terminé les étapes de vérification des octets originaux puis de conservation. Sa [sortie 15753051653](https://github.com/alimtalbi-ata/aiops/actions/runs/47159310904/artifacts/15753051653) était encore listée le 05/12 à 23 h 50 Paris, échéance **02/01/2027 18:10:47 Paris**. La taille et le SHA-256 du ZIP externe concordent entre l’API et le journal d’upload : **493 886 971 octets** et `bded466076a57e6af9afb94adffb4d912ae966c7302747c66869976fedd49246`. Aucun téléchargement de cette archive au présent contrôle.

Le [workflow exact `40a4f2ba`](https://github.com/alimtalbi-ata/aiops/commit/40a4f2ba7a1546b10150d65ea1950e14e0fcb57e) est borné aux trois ZIP E17 **15751487393**, **15749259067** et **15751691767** du run **47154712981**. Ces IDs ne sont ni le lot historique du 05/12 ni le contenu OCI unifié **15900256320**. D peut s’appuyer sur ces originaux précis pour son audit E17, sans refaire un build ni transférer la qualification au paquet unifié. Le verdict #1035 reste HOLD jusqu’à décision de D ; aucune nouvelle CI.

## Reprise minimale du paquet unifié distinct `f4c710de`

1. **C, recette d’installation.** Le [récepteur `bc27938c`](https://github.com/alimtalbi-ata/aiops/actions/runs/47589944996) a échoué avant le reçu final. Réutiliser les deux originaux du [producteur 47588279809](https://github.com/alimtalbi-ata/aiops/actions/runs/47588279809), sans rebuild. Le [correctif ciblé](https://github.com/alimtalbi-ata/aiops/commit/c035b932d31b38909a56c44125cb38bd1ef51cb6) compare les identités et requêtes du tableau servi à celles du tableau signé ; il est vérifié hors runtime, non appliqué au candidat. Il ne faut pas simplement figer le nombre à 12. Reprise observable : nouveau SHA récepteur et reçu final lié aux deux originaux, incluant les contrôles d’observabilité et de non-mutation des compteurs SQL. Un échec conserve le premier contrôle défaillant, sans rejouer la version inchangée.
2. **B avec C, parcours réduit après le reçu.** Distinguer d’emblée le témoin E17 en attente humaine, sans soumission Worker, et le témoin de lecture E32, sans exécution. Le témoin E32 en lecture seule n’établit pas l’autorisation standard ; celle-ci exigera la décision Policy et son reçu Worker/Temporal sur la même installation, puis le résultat Verify. Réutiliser les [préparatifs de raccord](RELAIS-OCI-UNIFIE.md), sans mélanger les reçus historiques ni ouvrir une quatrième PR.
3. **A, en parallèle.** Utiliser les [sources natives déjà liées au même Run](REGIE-DEMO-MULTICONSOLE.md). Un plan historique ne devient pas une preuve du nouvel OCI. Pas de nouvelle capture générique ni de reprise de campagne uniquement pour un écran.
4. **D, indépendance du verdict.** Le tuple #1035 ci-dessus ne change pas. Un reçu stock du nouveau paquet n’est ni le GO de D ni une qualification de ces deux parcours.
