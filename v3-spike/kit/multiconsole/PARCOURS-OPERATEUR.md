# AIOPS V3 · Parcours opérateur et preuves de démonstration

Le chapitre opérateur ouvre la vidéo V10 (00:00–01:12). Il se joue sans commenter des écrans d’accueil : **constater, vérifier, décider, savoir quand s’arrêter**. Les images sont des captures natives ; les gros plans et les légendes sont des éléments de montage. Les données sont synthétiques. Aucun accès ni action en production.

## Ce qui peut être montré et les décisions que cela permet

| Temps | Question à poser | Où regarder, et ce qui se passe | Trace exacte |
|---|---|---|---|
| 00:00 | Qu’est-ce qui est tombé ? | GAMMA, ouvrir le dossier vCenter : la cible est un proxy HTTP de gestion isolé, pas un vCenter réel. L’IA appuie une observation ; la cause reste inconnue. | `RUN-F03281064118977D`, `INC-CI-INGEST-31fdae108f3586ebc9471c4597984202`. |
| 00:10 | Le service est-il revenu ou le travail s’est-il seulement terminé ? | Comparer les panneaux Verify : vCenter **5/5 → 0/5 → 5/5**, NAS **5/5 → 0/5 → 0/5**. Les deux reçus déclarent l’action de fixture terminée. Les verdicts divergent. Policy opérationnelle reste `DENY` ; aucun hôte réel modifié. | NAS `RUN-681C32A54C6ECEB4`, `INC-CI-INGEST-f26a757d02fd2ed0bf6212a849a82c91`. Chaque dossier lie son Run original à un Run de comparaison distinct et 4 + 3 Evidence. |
| 00:24 | Que peut-on réutiliser ? | Comparer Learn : une référence **historique et consultative** pour vCenter, aucune référence positive pour NAS. Ne pas clôturer le NAS sur la seule foi du reçu. Le rapport de redémarrage retrouve les verdicts et empreintes Learn/Temporal pour ces Runs ; il n’atteste pas une nouvelle action. | [Archive native, rapport Worker, reçu des captures et rapport de relecture](https://github.com/alimtalbi-ata/aiops/actions/runs/47369546120/artifacts/15860346752), commit `c1e4a4f4b371fcdf7b9ce409b401d99fc668e09d`. |
| 00:36 | Le contrôle marche-t-il pour une autre technologie ? | Deux Runs réseau sur proxy UDP : **5/5 → 0/5 → 5/5** et **5/5 → 0/5 → 0/5**, pas deux phases du même Run. Aucun lien de causalité indépendant établi. | `RUN-425D1871A9163BC0` et `RUN-8700B1254307AA9C`, même archive, deux dossiers séparés. |
| 00:48 | Que voit l’opérateur quand le diagnostic ne justifie pas une action ? | Dans le LAB ChatOps séparé, la réponse native éphémère Mattermost montre deux preuves, `UNKNOWN / DENY` et aucune remédiation. Une lecture complète ne vaut pas autorisation. | `RUN-CI-CONTEXT` · [capture](https://github.com/alimtalbi-ata/aiops/actions/runs/47448150435/artifacts/15900397664) · [reçu](https://github.com/alimtalbi-ata/aiops/actions/runs/47448150435/artifacts/15900712202) · SHA `7682452939718866d43526314e27da71d3a85a6f`. |
| 01:00 | Un signal répété crée-t-il une deuxième intervention ? | Dans le LAB installé distinct, lire le ticket GLPI nº 1 puis vérifier le lien du Run. PostgreSQL confirme ce Run canonique, son incident et le mode DEMO, sans hausse du nombre global de reçus d’exécution. Les deux empreintes concordent entre n8n, GAMMA et GLPI ; ce run de CI ne vérifie pas ces empreintes directement dans PostgreSQL. Le rejeu est refusé avec zéro remédiation. L’exécution native **dans l’UI n8n** n’est pas montrée. | `RUN-78770B43CDDD8FD5` · [capture GLPI](https://github.com/alimtalbi-ata/aiops/actions/runs/47443072930/artifacts/15899047128) · [preuves](https://github.com/alimtalbi-ata/aiops/actions/runs/47443072930/artifacts/15899081942) · SHA `ed1ad76a04c0513e79df5359f92f74596e0d5d8e`. |

Le 5/5 mesure le nombre de sondes réussies, **pas** un taux lié à un parc réel. Le scénario NAS illustre une non-récupération **après** activité de fixture ; le scénario ChatOps illustre une abstention **sans** cette activité. Ne pas fusionner ces preuves ni les projeter sur le candidat #1035.

## Deux extensions qui changent réellement le scénario

1. **Preuve périmée entre diagnostic et action.** Sur le chemin déjà instrumenté, utiliser uniquement les fixtures de fraîcheur et de relecture documentées. À démontrer : décision explicite et horodatée, aucune soumission Worker dans ce Run ; nouveau relevé requis. Montrer GAMMA, puis historique Temporal ou compteur PostgreSQL en lecture seule. Pas de PASS vidéo sans corrélation des identifiants.
2. **Alerte rétablie mais parcours utilisateur toujours en panne.** Variante de dépendance synthétique. La cible de supervision redevient disponible mais la sonde utilisateur reste en échec : l’incident ne doit pas être clos et Learn ne publie aucune référence positive. À démontrer sur un seul Run : mêmes étiquettes et même fenêtre temporelle entre Prometheus/Grafana et GAMMA, et mesure de bout en bout persistée.

Avant d’élargir la recette, priorité au résultat d’exécution n8n visible et à la preuve PostgreSQL/GAMMA du même Run. Le rejeu n8n est maintenant attesté, mais le panneau de sortie manque. Voir [le contrat et l’état du plan n8n](N8N-RESULTAT-PUBLICATION.md). Ne pas relancer le métier ni présenter le canevas comme un résultat. Critère final : une capture réelle annotée par étape, contexte puis détail, sans secrets.

## Carte de décision : trois raisons de ne pas lancer le Worker

Cette séquence enrichit la narration sans inventer d’écran. Elle montre pourquoi une première vérification positive n’est **pas** une autorisation d’agir. Ne pas la présenter comme une recette intégrée, une récupération mesurée en production ni une capture de GAMMA.

```mermaid
flowchart LR
  A["Défaut de dépendance observé dans la fixture"] --> B["Premier contrôle : PREFLIGHT_PASSED<br/>Aucune autorisation d’action"]
  B --> C{"Qu’est-ce qui a changé ?"}
  C -->|"Fraîcheur dépassée pendant la lecture"| D["Arrêt : reprendre une mesure fraîche"]
  C -->|"Sonde rétablie pendant la lecture"| E["Arrêt : ne pas réparer un défaut qui a disparu"]
  C -->|"Cible remplacée avant la lecture"| F["Arrêt : lier de nouvelles preuves à la nouvelle cible"]
  D --> G["ESCALATE · DENY opérationnel<br/>0 tentative dans les tests"]
  E --> G
  F --> G
```

| Bifurcation | Ce que le test exerce | Ce qu’il faut montrer à l’opérateur lors d’une future recette filmée |
| --- | --- | --- |
| Fraîcheur dépassée | L’horloge monotone est simulée juste au-delà de la fenêtre pendant la relecture du reçu. Le contrôle final refuse l’action. | Identifiants identiques et repères temporels vérifiables ; décision ; absence de soumission sur le même Run. |
| Défaut disparu | La fixture cache ou broker rétablit la cible pendant la lecture, même si le contrôleur indique encore `FAULT`. L’action est refusée : ce n’est ni une remédiation ni un Learn réussi. | Mesure initiale et nouvelle sonde corroborées ; distinguer état du contrôleur et état mesuré ; absence d’action. |
| Cible remplacée | Une deuxième cible, d’identifiant différent, arrive avec le reçu de la première. Le contrôle refuse **avant** de lire le reçu persistant et ne touche aucune des deux cibles. | Identités avant/après, trace de refus, aucune tentative pour les deux cibles. Ne pas afficher un secret ou un identifiant client. |

**Preuve existante.** [Recette 47337758407](https://github.com/alimtalbi-ata/aiops/actions/runs/47337758407), SHA `4aafb17d088e6b2d0e95553b024017bed22836ee`, parent exact `bd9c4bd59e762a65184ebc07844cdc13efe40d1f`. L’[archive originale 15842835231](https://github.com/alimtalbi-ata/aiops/actions/runs/47337758407/artifacts/15842835231) contient la révision et les deux journaux. SHA-256 `1f45a281754acb7f417305793bcad38292c29c0376487783791ccfc9ebd24fe8`, CRC contrôlé : **6 cas réussis**, trois par famille cache/broker, répétés en mode Python optimisé (6/6 à nouveau ; pas douze scénarios différents). [Les assertions](https://github.com/alimtalbi-ata/aiops/blob/4aafb17d088e6b2d0e95553b024017bed22836ee/v3-spike/qa/test_e32_preflight_read_boundary.py) imposent `ESCALATE`, zéro tentative permise, aucune autorisation d’action et `DENY` opérationnel. L’archive ne contient ni image ni Run métier intégré ; le schéma est explicatif. Cette preuve ne change pas le HOLD #1035.

## Annexe de projection V11

La vidéo de 8 min 48 s conserve le déroulé V10 et ajoute quatre plans. La narration est sous-titrée en français ; pas de piste Sillage ou Live. Utiliser uniquement les images et les preuves indiquées pour chaque plan.

| À partir de | Plan | Ce qui est montré |
| --- | --- | --- |
| 07:24 | Rejeu n8n | Gros plans du nœud et du bouton, extraits de la vraie capture **avant exécution**. À droite, synthèse des reçus du Run `RUN-7273AD272A973C3D` : 1→2, pas de doublon ni remédiation. Ce n’est pas le panneau de sortie. |
| 07:48 | Preuve expirée | Schéma à trois étapes. Tests cache et broker, pas une capture d’un environnement installé. |
| 08:08 | Sonde rétablie | Schéma : distinguer état du contrôleur et mesure physique ; aucune action à engager. |
| 08:28 | Cible remplacée | Schéma : ne pas réutiliser le reçu d’une autre cible ; aucune tentative. |

[Reçus n8n et règle de publication](N8N-RESULTAT-PUBLICATION.md). Les trois schémas sont étayés par les six tests indiqués ci-dessus ; ils ne changent pas le verdict de convergence.


## Grafana : montrer la décision du même Run, pas seulement la santé globale

[Tableau Grafana importable : relecture de deux scénarios](./AIOPS-V3-Grafana-scenarios-LAB.json), généré par [ce script](./grafana_scenario_replay.py) à partir du [ZIP historique 15860346752](https://github.com/alimtalbi-ata/aiops/actions/runs/47369546120/artifacts/15860346752). Ce sont des comptes de succès issus des **reçus Verify**, vérifiés contre les Run et verdicts GAMMA, pas des valeurs Prometheus live. Aucun nouveau Run ni aucune nouvelle capture. Source historique `c1e4a4f4`, distincte du paquet unifié.

- **vCenter indisponible** : référence 5/5, panne 0/5, après action de test 5/5. Mesure par proxy HTTP ; résultat récupéré et référence Learn historique.
- **Partage NAS inaccessible** : référence 5/5, panne 0/5, après action de test 0/5. Mesure par lecture de partage simulée ; résultat non récupéré, aucune référence Learn. Ne pas confondre échec après action et refus avant action.

Pour le plan final, ouvrir la relecture dans Grafana et le dossier GAMMA du même Run : vérifier visuellement Run, incident, trois phases horodatées et verdict avant de filmer. Montrer les deux verdicts, pas une page d'accueil ni une courbe d'une autre fenêtre. Si la vue est en relecture, son bandeau doit rester dans le cadre. Le dashboard santé et la collecte Prometheus n'autorisent ni l'attribution au Run ni la clôture d'un incident. Ne publier aucune capture si un panneau est vide, incohérent ou illisible. Le format importable utilise les [panneaux Markdown natifs](https://grafana.com/docs/grafana/latest/visualizations/panels-visualizations/visualizations/text/) et ne nécessite pas de nouvelle source de données.


### Rendu Grafana vérifié

[Qualification Playwright 47497971041](https://github.com/alimtalbi-ata/aiops/actions/runs/47497971041) sur `63c9ab2832fda544caf90cb13b77813fb2682aae`, étape de rendu SUCCESS. [Deux captures originales et reçu](https://github.com/alimtalbi-ata/aiops/actions/runs/47497971041/artifacts/15923267565), ZIP SHA-256 `40bfd87936e49b3094c6f4d060f8c8372385b17d87aa1afaa1c7b1baa6fe3d36` et CRC vérifiés. À 1920 × 1080 et 1440 × 900 : mêmes Run ID, bandeau relecture et six valeurs vus dans la fenêtre ; les deux PNG ont été relus. Au format 1440 × 900, le bloc d'explication du bas est hors cadre : utiliser 1920 × 1080 pour l'écran entier et recadrer le haut seulement pour le gros plan avec le bandeau. Grafana LAB jetable seul ; aucun nouveau scénario, aucun accès production, aucune attribution de mesures historiques au paquet unifié ni à la télémétrie live.


## Projection V12 : le contraste vCenter/NAS dans la stack

V12 : **9 min 24 s**, 1920 × 1080, 51 sous-titres français, sans piste audio. SHA-256 `a16f085af3c1a583e5a7e5a5abd6cbe0d404c7dec162c971297660bb16314c29`. Nouveau chapitre après l'ouverture GAMMA (00:36–01:12), puis reprise du déroulé précédent avec +36 s :

| Temps | Plan | Ce que le public doit lire |
| --- | --- | --- |
| 00:36–00:44 | [Grafana natif](https://github.com/alimtalbi-ata/aiops/actions/runs/47497971041/artifacts/15923267565), vue entière avec légende | Même paire de Runs, bandeau de relecture historique, pas de Prometheus live. |
| 00:44–00:58 | Gros plans issus du PNG 1920 × 1080, valeurs agrandies au montage | vCenter 5/5 → 0/5 → 5/5, NAS 5/5 → 0/5 → 0/5. Identifier ce que mesure la sonde, pas un taux global. |
| 00:58–01:12 | Synthèse des [reçus serveur Temporal](https://github.com/alimtalbi-ata/aiops/actions/runs/47369546120/artifacts/15860346752), explicitement **pas** une capture d'UI | Workflow terminé et 1 tentative dans chaque Run ; Verify ne rend pas le même verdict. Même historique retrouvé après redémarrage. |

Le reste ne change pas de périmètre : n8n/GAMMA/GLPI sur leur propre admission, démonstration historique LAB séparée de la qualification du paquet unifié. Décodage vidéo complet réussi, sous-titres relus au décodage et trois plans comparés à leurs images sources.

## Projection V13 : la sortie n8n native remplace l’ancien plan de rejeu

**9 min 24 s**, 1920 × 1080, 53 sous-titres français, sans narration. SHA-256 `92e7cb77a9dbe2357c798f53bbd5b335ba10f5daf9d04631de13949a8f94ece3`. Remplacement strict de **08:00–08:24** de V12, sans rallonger la vidéo. Les autres séquences conservent leurs Runs et leur provenance.

| Temps | Plan | Preuve |
|---|---|---|
| 08:00–08:07 | Gros plans du canevas et du bouton avant l’exécution | Capture native du nouveau LAB, sans prétendre filmer le clic. |
| 08:07–08:16 | Gros plan de la vraie sortie n8n | `RUN-7BBA2865925A7F4D`, incident synthétique vCenter, statut Core `CREATED`. |
| 08:16–08:24 | Synthèse explicitement étiquetée des reçus | 1 avant → 2 après ; mêmes lignes canoniques et aucune remédiation. Ce plan n’est pas une capture de console. |

[Reçus, origine et empreintes des captures n8n](N8N-RESULTAT-PUBLICATION.md#résultat-natif-qualifié-sur-le-nouveau-run). Actions 47563737729, SHA `88b387844493ef264ce2c3c5f958c3e59cbf18a1`. LAB source distinct : pas de preuve du paquet unifié ni de rapprochement avec les Runs vCenter/NAS du chapitre de comparaison. Décodage complet (6 768 images), trois plans vérifiés sur le fichier rendu, sous-titres décodés et comparés. La narration Sillage/Live reste indisponible à l’export ; aucune voix substituée.
