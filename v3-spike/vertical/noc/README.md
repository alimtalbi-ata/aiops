# Supervision GAMMA en démonstration HD

Dans le Centre de conduite, ouvrir **Tableaux NOC**. Les vues sont des archives en lecture seule. La navigation ne modifie aucun service.

* **Scénarios** utilise la [campagne historique](https://github.com/alimtalbi-ata/aiops/actions/runs/49044515561) pour comparer les phases de Redis et S3. Une phase sans échantillon reste désactivée.
* **Chronologie** rejoue la [campagne isolée 52804505439](https://github.com/alimtalbi-ata/aiops/actions/runs/52804505439). Sélectionner un repère, cliquer sur une courbe ou utiliser le curseur au clavier. Chaque ligne affiche la valeur au même instant. Les trois identifiants Core apparaissent après publication groupée des observations S3. Redis et l’injection d’erreur API sont des expériences distinctes. Les codes HTTP sont les maxima des sondes médias. Le chevauchement temporel ne prouve aucune causalité.
* **Vue Grafana** contient sept captures natives. Les boutons du bas téléchargent les tableaux JSON à importer dans Grafana. Les deux tableaux Prometheus utilisent les données et la période de l’instance de destination. Les captures HD et la chronologie restent fixes.

| Fichier | Type et UID de la source | Panneaux |
|---|---|---:|
| gamma-s3-2.json, gamma-s3-3.json et gamma-s3-4.json | TestData `gamma-archive` | 8 chacun |
| gamma-redis.json | TestData `gamma-archive` | 8 |
| gamma-archive.json | TestData `gamma-archive` | 8 |
| gamma-vcenter.json | TestData `gamma-archive` | 6 |
| gamma-guided.json | TestData `gamma-archive` | 6 |
| gamma-shop-noc.json | Prometheus `novashop-prom` | 22 |
| gamma-core-noc.json | Prometheus `v3-lab-prometheus` | 16 |

## Vérification

L’artefact [live-noc](https://github.com/alimtalbi-ata/aiops/actions/runs/52804505439/artifacts/18262079916) contient les captures et `metrics.json`. SHA-256 du ZIP `7787ccbf8a6d106afea25d9af5cd84eb712c9117ff9a76ad240c549e40ff18e2`. Le [test LAB](https://github.com/alimtalbi-ata/aiops/blob/4b1469ced246e9f2eb7f5e16926edc75c5b60f7c/v3-spike/qa/gamma_live_noc.py) compare les requêtes des tableaux provisionnés aux JSON, interroge Grafana et vérifie la récupération. Les 38 panneaux Prometheus ont fourni des échantillons pour 46 requêtes. Les sept séries embarquées sont les valeurs de `traces`, soit 56 points chacune au pas de trois secondes. La période commence au timestamp Unix 1798652486. Les états sont maintenus jusqu’au point suivant.

Le test Chromium `check_guided_demo.cjs` couvre les captures, la navigation et la remise à zéro du curseur sur la démo HTTP locale avec réponses API simulées. Les images et les JSON servis sont contrôlés par empreinte dans `http_demo.py`. Aucun droit d’action ni de production.

## Lecture guidée

Depuis le catalogue NovaShop, le NOC s’ouvre sur **Avant**. Les deux captures Grafana historiques ouvrent **Incident S3**. Les étapes n8n et GAMMA proviennent d’autres exécutions et ne sont pas reliées à ce Run.

La chronologie associe chaque scénario à un repère de la campagne Prometheus distincte. Redis ouvre +00:24, la panne S3 +00:42, l’objet absent +00:57 et la latence le premier délai dépassé à +01:21. Ce dernier repère est une comparaison avec les lectures lentes HTTP 200 de l’archive. Avant et Après ouvrent le début et la fin de la campagne.

Cliquer sur **Début**, puis **Lire** pour dérouler la campagne en vitesse ×1, ×3 ou ×6. Le bouton Grafana sous les courbes ouvre la capture NovaShop ou Core de la campagne entière. Revenir à **Chronologie** conserve l’instant. Changer de scénario ou de phase réinitialise ce choix. Le lecteur s’arrête en quittant la vue ou en masquant l’onglet.

## VCENTER_API_DOWN

Dans **Tableaux NOC**, choisir **vCenter**. Cliquer sur la carte A ou B pour afficher le dossier correspondant. Le diagnostic historique est une simulation indépendante. Le bouton NOC dans le guide vCenter ouvre la capture sélectionnée. Revenir à NovaShop conserve la position du lecteur en pause.

Les [captures E36](https://github.com/alimtalbi-ata/aiops/actions/runs/52752640208/artifacts/18241377650) documentent deux simulations. Les réponses passent de 5 à 0 sur 5 dans les deux cas, puis restent à 0 dans A et reviennent à 5 dans B. Chaque dossier présente quatre preuves initiales et trois de comparaison. Le graphique utilise des effectifs agrégés par phase, sans extrapolation temporelle ni attribution de cause. Le résultat de B ne confère aucun droit à Learn ou à une action en production.

[Validation Grafana 12.1.1 en LAB isolé](https://github.com/alimtalbi-ata/aiops/actions/runs/52807774500) et [captures Chromium](https://github.com/alimtalbi-ata/aiops/actions/runs/52807774500/artifacts/18265310146). Le JSON utilise la source TestData de l’archive et un UID de tableau indépendant.

## Parcours guidés

Dans **Tableaux NOC → Parcours**, choisir Paiement ralenti, Pic de latence ou Twin NAS_1. Depuis la capture d’une étape, **NOC · Parcours** sélectionne son écran. Le bouton **Comparer dans Grafana** conserve cette étape au retour. La navigation NOC est indépendante du dossier actif.

Les [écrans de la PR #1193](https://github.com/alimtalbi-ata/aiops/actions/runs/52039306350/artifacts/17947716317) sont des simulations. Les diagnostics de paiement et de latence affichent 40 puis 160 ms, soit +120 ms et un facteur 4. Le Twin ne fournit aucune valeur de latence. Les trois diagnostics présentent respectivement 4, 2 et 4 preuves et chacun 3 nœuds potentiellement touchés. Seul le paiement possède les quatre étapes. La capture Vérification ne confirme aucun rétablissement. Le ticket GLPI nº 1 du parcours de latence est [un exemple indépendant](https://github.com/alimtalbi-ata/aiops/actions/runs/52759325327/artifacts/18245096467).

[Validation Grafana 12.1.1](https://github.com/alimtalbi-ata/aiops/actions/runs/52808596819) et [captures HD](https://github.com/alimtalbi-ata/aiops/actions/runs/52808596819/artifacts/18265810451). Les six panneaux TestData sont des archives CSV fixes.

## Intégrations et tickets NovaShop

Dans la phase Incident, le bouton GLPI ouvre le ticket lié au scénario. Dans **Intégrations**, choisir entre GLPI, l’éditeur n8n et les mesures Grafana. Le parcours Keep, indépendant, regroupe le contrôle du brouillon et le catalogue. Le retour à NovaShop conserve la sélection initiale.

| Cas de la campagne 49044515561 | GLPI | Run | Preuve | Références n8n |
|---|---:|---|---|---:|
| Panne S3 | 2 | RUN-AA9E10DF0C1BDAC1 | EVD-C22B5DAF901ED1D5 | 1 |
| Objet absent | 3 | RUN-AA13C79BD7899E99 | EVD-DD01C92922FACC73 | 1 |
| Latence S3 | 4 | RUN-7D7467F3E5D1AB57 | EVD-7FBF4F0DE2791545 | 2 |

Les captures GLPI proviennent du [rejeu isolé](https://github.com/alimtalbi-ata/aiops/actions/runs/52809755289/artifacts/18263963879) du [dossier historique](https://github.com/alimtalbi-ata/aiops/actions/runs/49044515561/artifacts/16647206897). Les dates à l’écran sont celles du rejeu. Le [script de capture](https://github.com/alimtalbi-ata/aiops/blob/7a01c2a2c45ab99336f26e0864c6d974e030fffa/v3-spike/qa/gamma_native_shots.py) vérifie les empreintes des archives, réutilise le client GLPI jetable et compare les trois tickets relus aux originaux. Les reçus n8n historiques confirment quatre références, aucun nouveau Run et aucune intervention soumise. L’éditeur n8n inactif est une illustration distincte. Redis et la chronologie Prometheus de la seconde campagne n’ont aucune liaison avec ces tickets. Le ticket de latence générique nº 1 reste dans Parcours.

[Keep #1162](https://github.com/alimtalbi-ata/aiops/actions/runs/51573391357/artifacts/17762949322) présente trois fournisseurs et trois aperçus locaux. La consultation n’active aucun connecteur.

## Chatbot IA et revue humaine

**Intégrations → S3 → GLPI → Chatbot IA → Revue HITL** ouvre l’avis du dossier sélectionné. Saisir un motif puis choisir la validation simulée ou le refus. **Mattermost** montre le canal LAB du ticket nº 2. Essayer `/aiops evidence` dans le chatbot. Les avis archivés sont issus du registre IA, pas d’une inférence en direct. Voir le [mode d’emploi](../copilot/README.md) et les limites de la simulation.

Les trois avis de [#1042](https://github.com/alimtalbi-ata/aiops/actions/runs/49044515561/artifacts/16647206897) sont comparés aux preuves de chaque ticket par `copilot/check_archive.py`. Le parcours s’inspire des travaux #192, #193 et #444 sans activer de proposition serveur ni de suivi public. Les commandes Mattermost de #871 et #891 restent indépendantes du lecteur de démonstration.

Validation sur applications jetables avec une extension Chromium chargée dans un profil de test. [GLPI 12.0.2, job de validation des trois tickets](https://github.com/alimtalbi-ata/aiops/actions/runs/52811917970/job/163475581720) et [Grafana 12.1.1](https://github.com/alimtalbi-ata/aiops/actions/runs/52811557624). Les avis de démonstration sont en lecture seule. La production reste DENY.

Pour exporter une démo hors ligne depuis v3-spike/vertical avec les images, les tableaux et le widget locaux, lancer `python3 copilot/export_demo.py demo.html`.

[Rejeu Mattermost 12.1.0 et capture du canal](https://github.com/alimtalbi-ata/aiops/actions/runs/52852942369/artifacts/18282554624). Messages synthétiques créés uniquement sur un serveur CI jetable, avec le ticket nº 2, le Run et la preuve de #1042.

## Relais HITL du ticket nº 2

**Revoir le relais HITL** ouvre les trois captures natives du [test Chromium 52860786763](https://github.com/alimtalbi-ata/aiops/actions/runs/52860786763). Sélectionner la demande GLPI, la reprise dans Mattermost puis le résultat dans GLPI. **Retour à la démo** restitue la vue précédente. Le chatbot visible sur une capture est figé. Pour simuler une autre revue, revenir à la démo dans une session neuve.

Le test compare les trois tickets aux enregistrements historiques de la PR #1042 et contrôle les identifiants des messages avant et après la décision. Le brouillon et le motif restent propres à chaque onglet. La décision de simulation survit au rechargement du ticket dans le même profil Chromium. Dans GLPI, Chromium a nécessité une activation DOM des boutons après échec des clics Playwright. Ce test valide la logique et les écrans, sans qualifier la souris sur GLPI natif. Mattermost a reçu les clics Playwright.

Archive native-relay 18285742622 · sha256:49ca2b5a4d635827a3326927e423b100c46b3dc79ac4d1d105e548dbddf1ede1


## Décisions S3 dans un même onglet

Depuis **Intégrations**, choisir **S3 · Objet absent** ou **S3 · Latence**, puis **Revoir la décision HITL** et **Étape suivante**. Le ticket nº 3 illustre un refus après un HTTP 404. Le nº 4 montre une validation de simulation après une mesure de 811 ms. **Retour à la démo** conserve le choix local, même s’il diffère de la capture. Le ticket nº 2 conserve son parcours GLPI → Mattermost → GLPI.

[Qualification Chromium 52863946075](https://github.com/alimtalbi-ata/aiops/actions/runs/52863946075) avec l’extension 1.1.1 et des clics vérifiés par isTrusted. Après authentification, ouvrir un nouvel onglet de travail GLPI dans le même profil et le réutiliser. La séquence 2 → 3 → 4 → 3 → 2 → 4 vérifie les décisions, l’origine, la séparation des Runs et l’absence de motifs à la réouverture. Le contrôle final retrouve les tickets archivés à l’identique. Le premier clic échoue dans l’onglet initial de connexion sur le banc de test.

Les images review-3, review-4, decision-3 et decision-4 proviennent de native-relay 18288126144, SHA-256 6883359e0054e38de31c11c1e4a6a0f1cccfd3acdfb0b181267e1f33449d274a. La revue reste une simulation locale sans exécution.

## Du signal au ticket

Dans **Scénarios**, sélectionner une panne S3, un objet absent ou une latence, puis **Vue Grafana**. Le bouton du ticket rejoint le dossier GLPI correspondant. Dans **Intégrations**, **Grafana** revient à la même capture. Le lien JSON propre à la vue fournit le tableau importable. Créer une source Grafana TestData avec l’UID `gamma-archive` pour lire les données CSV incluses.

Les trois tableaux séparent les codes HTTP des durées des requêtes. Pour le ticket nº 3, seule l’image a été remesurée après l’incident. Les deux autres médias restent sans contrôle. Le refus humain de la simulation est indépendant de cette mesure historique. Pour le nº 4, la sonde de stockage à 811 ms et les requêtes des médias de 812,723 à 812,891 ms proviennent de mesures distinctes. Les chiffres sont des observations de la campagne 49044515561.

[Comparaison Grafana 12.1.1](https://github.com/alimtalbi-ata/aiops/actions/runs/53154968494) · version 2 des trois tableaux et six captures aux deux résolutions HD. Les panneaux Incident et Contrôle séparent les deux relevés. La ligne pointillée du nº 4 indique le seuil de 500 ms. Le chatbot affiche les preuves en lecture seule.

[Anciennes captures Grafana 12.1.1 en LAB](https://github.com/alimtalbi-ata/aiops/actions/runs/52867019531/artifacts/18288981721) · archive SHA-256 51664fce859edecabe8385b9f24e0f3dfd1577e282cca58621253549e946e4e3. Chromium a contrôlé les panneaux, les données provisionnées, la preuve du chatbot et l’absence de commande HITL dans Grafana.

## Redis et continuité des commandes

Ouvrir **Intégrations → Redis · Grafana** ou **Scénarios → Redis · Cache → Vue Grafana**. Le JSON utilise la source TestData d’UID `gamma-archive`. La commande A est créée avant la panne, la B pendant la panne. La création et la relecture sont des opérations distinctes. Les codes 200 et 201 concernent les requêtes observées. Ils ne garantissent pas la disponibilité de tous les services.

Les mesures proviennent de redis.json, artefact 16647206897 de la [campagne 49044515561](https://github.com/alimtalbi-ata/aiops/actions/runs/49044515561), SHA-256 du fichier c6151cad90fe83fce8438a9dac5c0c528ddeac85f47a6216ce059c1049e007a5. [Capture Grafana LAB](https://github.com/alimtalbi-ata/aiops/actions/runs/52940915160/artifacts/18319327617). Le bouton **Chronologie** ouvre le repère +00:24 de la campagne Prometheus distincte 52804505439. Aucun dossier GLPI ni avis Critic associé à Redis.

## Parcours vCenter en six étapes

Dans vCenter, ouvrir un dossier A ou B et choisir **Parcours guidé**. Le lecteur montre les zones correspondantes des captures E36 inchangées. Les phases de référence et d’incident précèdent la lecture des avis IA et de l’intervention simulée. La vérification compare les réponses après intervention. La dernière étape montre les références de preuve. Changer de cas conserve l’étape. **Dossier complet** ouvre la capture source, puis **Vue Grafana** compare les résultats. Le diagnostic historique indépendant reste séparé.

Pour démarrer directement sur la référence du cas A, exporter depuis v3-spike/vertical avec la commande suivante.

    python3 copilot/export_demo.py GAMMA-vCenter.html --vcenter

Sans option, l’export s’ouvre toujours sur le ticket GLPI nº 2. Les boutons du lecteur ne soumettent aucune action. Le chatbot commente les captures et cite la campagne E36 sans relancer de modèle.

## Détails des diagnostics guidés

Dans **Parcours**, choisir Paiement, Pic de latence ou Twin. Les boutons au-dessus de la capture agrandissent les zones du fichier d’origine. **Capture complète** rétablit la vue d’ensemble. **Suivant** change d’étape et **Synthèse Grafana** compare les diagnostics. Le retour depuis Grafana retrouve la dernière étape. L’exemple GLPI nº 1 est indépendant et ses mesures de latence associées au diagnostic restent masquées sur cet écran.

Les six captures GAMMA proviennent de l’artefact 17947716317. La décision UNKNOWN / DENY, la vérification et Learn sont documentés uniquement pour Paiement. Le chatbot cite la source de chaque écran et distingue le diagnostic par règles d’un avis Critic. Les extraits sont en lecture seule.

    python3 copilot/export_demo.py GAMMA-Parcours.html --parcours

## Cycle complet des incidents GLPI

Depuis un dossier GLPI S3, choisir **Dossier GLPI**. Pour ouvrir directement la simulation dans un fichier autonome, utiliser la commande suivante.

    python3 copilot/export_demo.py GAMMA-GLPI-Incidents.html --incidents

Dix étapes relient réception, investigation, collecte locale, hypothèse, demande d’information, proposition, décision humaine, simulation, contrôle de santé et rapport TXT. Les décisions de cette simulation concernent un plan de résolution distinct de la revue de lecture du chatbot. Un refus ou une demande sans réponse ne conduit à aucune exécution. Le rapport distingue le modèle local des contrôles historiques et de la santé actuelle, qui reste à confirmer. Les identités saisies sont déclaratives. Les rapports contiennent les réponses et motifs. Utiliser uniquement des exemples fictifs.

Le [LAB GLPI jetable](https://github.com/alimtalbi-ata/aiops/actions/runs/52984359044) a vérifié la concordance avec les tickets archivés avant de créer sept suivis privés par ticket dans la seule instance de test. L’API a relu 21 identifiants distincts par rattachement, ainsi que le statut ouvert de chaque ticket. **Voir les suivis GLPI** montre la fin du fil natif. Ces captures sont indépendantes des réponses de la simulation. L’archive native-relay 18336989033 porte l’empreinte SHA-256 7754dc8315059993ffb5e3ee75cbf428869906fdd15246e98381d824cb2393b0.

Les données dans copilot/incidents.json reprennent les extraits s3.json et s3-latency.json de l’artefact 16647206897. Le script incident_cli.py vérifie avec --archive les empreintes des mesures, les identifiants liés, les codes, les durées et les critères de santé. La phase after du ticket nº 3 utilise uniquement restored_image et son empreinte comparée à la référence. Elle ne reconstitue pas de série complète. Pour le nº 4, le délai de 800 ms est une injection de test documentée. Aucun incident réel ni lien causal de production ne s’en déduit.
