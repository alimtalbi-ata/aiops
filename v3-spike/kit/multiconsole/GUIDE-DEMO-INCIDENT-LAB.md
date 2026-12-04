# AIOPS V3 · Démontrer un incident partagé dans le LAB

Fiche d’architecture et mode opératoire pour la démonstration. Cette fiche documente des preuves existantes, ne crée aucun test et n’autorise aucune opération de production. Elle complète les guides d’architecture et d’utilisation ; elle ne remplace ni leur contenu ni la recette indépendante.

## 1. Architecture réellement démontrée

```mermaid
flowchart LR
    N["n8n natif<br/>admission LAB"] --> C["Core<br/>incident et Run canoniques"]
    C --> P[("PostgreSQL<br/>preuve persistée")]
    C --> G["GAMMA<br/>contexte + 2 Evidence"]
    G --> L["GLPI<br/>ticket 1, aperçu non publié"]
    G --> M["Mattermost<br/>réponse éphémère"]
    G -. "Relecture qualifiée sur le second Run" .-> T["Temporal<br/>lecture du contexte et de Policy"]
```

Le diagramme montre les échanges métier prouvés en LAB source, pas les connexions réseau directes entre applications. GAMMA fournit le contexte canonique au pont GLPI et au relais privé Mattermost. Le Run et l’incident identifient le même objet logique ; un nom de scénario, une heure proche ou un écran de connexion n’établissent pas cette identité.

| Couche | Preuve à montrer | Limite à annoncer |
|---|---|---|
| n8n | Admission native et reçu associé au Run du tableau ci-dessous ; répétition sans seconde publication | Un reçu API ne qualifie pas la capture du navigateur. |
| Core/PostgreSQL | Identifiants canoniques, deux Evidence avec empreintes ; six tables inchangées lors des consultations | L’égalité avant/après porte sur les consultations, pas sur l’admission initiale. |
| GAMMA | Contexte dynamique du même Run et mêmes Evidence | Réponse API qualifiée ; aucune nouvelle capture de ce Run dans cette recette. |
| GLPI | Ticket synthétique n° 1 et aperçu contextualisé | Aperçu uniquement, sans publication de suivi. |
| Mattermost | Réponse éphémère native, contexte et Evidence | Le reçu de transport n’est pas une capture de conversation. |
| Temporal | Sur le second Run, montrer la relecture du même contexte canonique | Un workflow terminé ne prouve ni remédiation ni rétablissement. |

### Référence immuable pour le parcours à quatre applications

- Commit : `0cf70ba8ddd7586bb88cc03c52da2fd4fe8c3fe3`, [recette 47417895008](https://github.com/alimtalbi-ata/aiops/actions/runs/47417895008), job `145338379245`.
- Run : `RUN-B4FFB90A5DDFFCCE` ; incident : `INC-CI-INGEST-58bec6232ad66e4a21dc8c4cc55b9615`.
- [Reçu d’origine 15885369669](https://github.com/alimtalbi-ata/aiops/actions/runs/47417895008/artifacts/15885369669) ; SHA-256 `edb0fb90c7889cf90be5f8c90a405164a4a382901701f37e971a38fd526dda79`.
- Deux Evidence synthétiques concordantes ; aucune exécution soumise ; ce Run n’atteste ni inférence réelle ni Learn. N’utiliser que le profil source LAB de ce commit pour une reproduction ; ne pas présenter cette preuve comme une qualification du paquet OCI Enterprise.

### Extension qualifiée : cinq applications sur le même Run

**Utiliser cette référence pour montrer Temporal.** C’est une exécution distincte du Run à quatre applications ci-dessus, même si l’identifiant d’incident de la fixture est identique.

- `7921789022c32557e5ae1ee140a427cb0092f060`, [recette 47419226703](https://github.com/alimtalbi-ata/aiops/actions/runs/47419226703), job `145343056574` : PASS. Le journal de CI rapporte le Run `RUN-5D9116094C10BB90` et deux Evidence synthétiques communes à n8n, GAMMA, GLPI, Mattermost et Temporal en relecture.
- [Reçu 15886446307](https://github.com/alimtalbi-ata/aiops/actions/runs/47419226703/artifacts/15886446307), SHA-256 déclaré par GitHub `0edba6981ababc154ba0ea2945a2fd4015604bd01a29e59da4eedec9b167616f`.
- **Temporal : relecture seulement.** Aucune exécution métier ni soumission de remédiation. Les captures n8n et Mattermost ne sont pas incluses dans cette preuve.

### Parcours sur le LAB installé : preuve distincte

```mermaid
flowchart LR
    A["Archive OCI technique<br/>signature LAB vérifiée"] --> S["13 conteneurs techniques<br/>chargés sans compilation"]
    E["7 images complémentaires<br/>épinglées par digest"] --> S2["n8n + passerelle, GLPI + MariaDB,<br/>Mattermost + PostgreSQL + callback"]
    S --> G["GAMMA installé<br/>admission du scénario synthétique"]
    G --> R[("Core / PostgreSQL<br/>même Run et même incident")]
    G --> V["Evidence<br/>2 paires ID / empreinte vérifiées"]
    S2 -. "co-démarrage prouvé ; aucun lien métier dans ce reçu" .-> G
```

[Recette installée 47438510584](https://github.com/alimtalbi-ata/aiops/actions/runs/47438510584), commit `d59aed4cf3535a3ca51a7d55d2d18e982b5c5734`. Elle prouve deux choses différentes : le démarrage de **13 + 7 services** sans recompilation du socle signé, puis une admission effectuée **dans GAMMA** et relue dans PostgreSQL avec deux preuves. Les sept images complémentaires sont vérifiées par digest ; cette preuve ne constitue pas un paquet signé unique couvrant les vingt services.

| Élément à montrer | Reçu vérifié | Ne pas en déduire |
|---|---|---|
| Démarrage | `business-startup.json` : 13 identités d’origine inchangées, 7 compléments démarrés | Les workflows métier de tous les compléments sont testés. |
| Admission et relecture | `installed-incident.json` : `RUN-41C3FF301655091F`, `INC-CI-INGEST-522e4cf9d8e3380740802d13873ec460` | L’incident est parti de n8n ou a été projeté dans GLPI, Mattermost ou Temporal. |
| Preuves | `EVD-83B4E38D3B9BC9C2` et `EVD-BC99A48701BB4A4D` | L’incident a déclenché une action ou démontré un rétablissement. |

[Archive de reçus 15897550261](https://github.com/alimtalbi-ata/aiops/actions/runs/47438510584/artifacts/15897550261), SHA-256 et intégrité ZIP vérifiés : `f6a9dc6b40dc9b372031b923779e08cf3d0ef54fd5c4f962181800268bd72e02`. Aucune action soumise, aucune autorisation de production.

**Pour la vidéo**, ouvrir ce chapitre par « LAB installé, admission GAMMA, relecture PostgreSQL ». Le distinguer du chapitre « LAB source, admission n8n et cinq applications ». N’incruster ni une capture d’un autre Run ni une image simulée comme si elle prouvait l’exécution installée. Les reçus sont des preuves techniques, pas des captures d’écran.

### Extension installée vérifiée : n8n → GAMMA → PostgreSQL

[Recette 47439819600](https://github.com/alimtalbi-ata/aiops/actions/runs/47439819600), commit `0fcfba42c953ac4d1cd6ae5be0f0d5ce563c5ace` : le workflow natif n8n initie un seul incident ; GAMMA relit les deux empreintes et PostgreSQL contient le même Run en mode DEMO. Une seconde tentative est refusée. Run `RUN-84A70426F5E258BF`, distinct de l’admission GAMMA documentée juste au-dessus.

[Reçus 15897011346](https://github.com/alimtalbi-ata/aiops/actions/runs/47439819600/artifacts/15897011346), SHA-256 `ecc3d41ddcab5b26500f475e63262324180a401a3a86067491c612c15fd35181`. L’audit hors ligne vérifie le ZIP, les empreintes des deux preuves, le refus du rejeu et la cohérence des trois reçus. Ce dossier ne contient ni capture n8n de ce Run ni preuve GLPI, Mattermost ou Temporal sur ce même incident.

### Extension installée vérifiée : ticket GLPI natif

[Recette 47440870304](https://github.com/alimtalbi-ata/aiops/actions/runs/47440870304), SHA `9a3787937ab2f5f474c3cfc91bb63de130a590dd` : n8n crée `RUN-8AF976F8C0843DDC`, GAMMA et PostgreSQL confirment l’identité, puis le ticket GLPI LAB n° 1 expose le même incident et les deux empreintes `EVD-3DCB2220E00D0310` et `EVD-EE6A867AFB0CBCC4`. La relecture REST ne change pas le ticket. Le ticket et le suivi privé sont des données de démonstration ; aucun suivi Copilot n’est publié et aucune action de remédiation n’est soumise.

[Reçus 15896927929](https://github.com/alimtalbi-ata/aiops/actions/runs/47440870304/artifacts/15896927929), SHA-256 `5c3f30e11740ad641f5c3dcf553af7549c64f3eb45b85ad46d5082ef21e4449b`. Ce chapitre atteste la lecture REST de GLPI, pas une capture du ticket dans le navigateur. Les captures doivent rester liées à leur propre Run et à leur propre reçu d’origine.

### Capture installée GLPI : plan natif qualifié

[Recette 47443072930](https://github.com/alimtalbi-ata/aiops/actions/runs/47443072930), commit `ed1ad76a04c0513e79df5359f92f74596e0d5d8e`. La [capture native 1920 × 1080](https://github.com/alimtalbi-ata/aiops/actions/runs/47443072930/artifacts/15899047128) montre le ticket synthétique n° 1 du Run `RUN-78770B43CDDD8FD5` et les deux empreintes `EVD-0308BFBE8AD5BC43` et `EVD-16F70917294704AB`. SHA-256 du PNG : `5b3a4c7da8742f7880c41887050c1178b31d9f92303f98438a4f58725b3972aa`.

Les [reçus métier du même passage](https://github.com/alimtalbi-ata/aiops/actions/runs/47443072930/artifacts/15899081942) confirment l’identité partagée n8n, GAMMA, PostgreSQL et GLPI. Deux requêtes locales non autorisées ont été bloquées par le navigateur ; aucune écriture métier n’a été transmise, et la relecture REST après capture a confirmé le ticket inchangé. Ce Run est distinct des deux preuves REST précédentes. N’y associer ni une capture n8n d’un autre lot ni une exécution Temporal.

## 2. Mode opératoire : montrer le résultat sans rejouer la recette

1. **Avant la présentation** : ouvrir le résumé CI et le reçu, vérifier le SHA et préparer le carton d’introduction « LAB source, données synthétiques ». Ne montrer aucun jeton, secret, accès ou identifiant de connexion.
2. **Admission** : montrer le reçu n8n et pointer le Run. Si le montage affiche un canvas provenant d’un autre environnement, afficher « illustration de l’interface, Run distinct » et ne pas le monter comme une exécution de ce Run.
3. **Vérification** : afficher ce même Run dans le contexte GAMMA, puis montrer les deux références Evidence et leur concordance dans le reçu. En relecture SQL, n’afficher que Run, incident, statut et nombre d’exécutions ; ne pas afficher de chaînes de connexion.
4. **Opérations** : expliquer l’aperçu GLPI et la réponse éphémère Mattermost. Afficher ce qui n’a pas eu lieu : aucune publication GLPI et aucune soumission de remédiation. Une capture native d’un autre Run doit être légendée comme telle.
5. **Supervision** : [capture Alertmanager 15880521388](https://github.com/alimtalbi-ata/aiops/actions/runs/47407830116/artifacts/15880521388), `e77d5f02`, 1920 × 1080 : alerte active dans un LAB distinct ; la disparition est attestée par le reçu, pas par une seconde image. Grafana/Prometheus peuvent illustrer leurs métriques globales, mais un compteur global n’est pas la trace individuelle du Run.
6. **Fin du chapitre** : « Sur le second Run, cinq applications partagent le même incident ; Temporal ne fait que relire, aucune action n’a été exécutée. » Ne pas juxtaposer un écran Worker ou Learn d’un autre incident sans une coupure et une légende explicites.

### Raccord au montage V5 : chapitre installé de 43 secondes

Le montage V5 dure 5 min 04 s et termine sur le reçu Temporal du LAB source. Ajouter à cette coupe les [sous-titres français 32 à 35](https://github.com/alimtalbi-ata/aiops/blob/ec749ed0fb78bc8ca54ae323f4327626097a232d/v3-spike/kit/multiconsole/demo-v5-suite-lab-installe.fr.srt) ; durée prévue 5 min 47 s. Ce fichier est une piste texte, pas une narration enregistrée ni un nouvel export vidéo.

| Temps | Plan à monter |
|---|---|
| 05:04–05:14 | Carton « autre exécution : LAB installé », puis schéma des 13 + 7 services. |
| 05:14–05:25 | Reçu natif n8n et relecture GAMMA/PostgreSQL du même Run. Carton « reçu » si aucune capture native équivalente. |
| 05:25–05:36 | Capture GLPI entière seulement une fois qualifiée ; afficher le Run inscrit sur la capture. Sans PNG audité, utiliser le reçu GLPI légendé « preuve REST », jamais une image de substitution. |
| 05:36–05:47 | Carton « rejeu refusé, aucune remédiation soumise ». |

Pour un montage sur le Run réellement capturé, prendre toutes les preuves du même ZIP de recette, même si ce Run diffère du Run REST de référence. Narration française : Sillage ou Live uniquement après confirmation qu’un export est disponible. La piste texte peut être utilisée sans modifier la voix approuvée.

### Plan natif n8n disponible : éditeur seul sur un LAB distinct

La [recette 47434890928](https://github.com/alimtalbi-ata/aiops/actions/runs/47434890928) sur `d486f5d878e854c9979b6eb586dcd90b7d3244a5` a capturé l’éditeur natif n8n en 1920 × 1080 après avoir importé le workflow `V3N8NBOOTSTRAP01`. [PNG original et reçu](https://github.com/alimtalbi-ata/aiops/actions/runs/47434890928/artifacts/15895431698) ; SHA-256 du PNG `2513de47f848736d80d91c4a64ff6fcbf13f68dd1c68f6d3880580bb47692708`. Aucun service métier n’était présent, aucune exécution n’a été soumise. Le nœud d’admission affiche un avertissement dans cet éditeur isolé : ne pas masquer cet avertissement ni le présenter comme un incident produit.

Dans V7, ce plan est isolé en fin de montage et porte la mention « LAB distinct, affichage uniquement ». Il ne représente pas `RUN-78770B43CDDD8FD5`. La recette navigateur avec exécution [47436758033](https://github.com/alimtalbi-ata/aiops/actions/runs/47436758033) s’arrête encore sur HTTP 401 en lisant le workflow ; elle ne retire pas la preuve métier déjà acquise sur l’installation.

### Plan Mattermost disponible : canal natif avant envoi

La [recette 47447572668](https://github.com/alimtalbi-ata/aiops/actions/runs/47447572668), SHA `4419e895f03dd4d7bc2deb76303395645fdb01a4`, confirme la connexion native, l’ouverture du canal Incident lab et son champ de saisie. [Capture 1920 × 1080 et diagnostic](https://github.com/alimtalbi-ata/aiops/actions/runs/47447572668/artifacts/15900312267), SHA-256 du PNG `00251cd5ad66c3d5cb1db8a1da4d0954426389459ed1d77c6ed494208f3a5c79`. Aucune commande navigateur n’a été transmise sur ce plan. Le [reçu API distinct](https://github.com/alimtalbi-ata/aiops/actions/runs/47447572668/artifacts/15900851554) atteste une réponse éphémère, mais pas son affichage dans le canal. Ne pas monter ce canal vide comme une preuve de réponse ChatOps.

### Réponse Mattermost native : capture qualifiée

La [recette 47448150435](https://github.com/alimtalbi-ata/aiops/actions/runs/47448150435) sur `7682452939718866d43526314e27da71d3a85a6f` a soumis une seule commande navigateur dans le LAB source. [Capture 1920 × 1080](https://github.com/alimtalbi-ata/aiops/actions/runs/47448150435/artifacts/15900397664) : réponse éphémère visible pour l’opérateur, `RUN-CI-CONTEXT`, `INC-CI-CONTEXT`, deux preuves, cause `UNKNOWN` et décision `DENY`. SHA-256 du PNG : `01317bb5511f6135a9e341ea29bea02841a84a6c7857b8bd9cdc588faa1acf31`.

Le [reçu API du même candidat](https://github.com/alimtalbi-ata/aiops/actions/runs/47448150435/artifacts/15900712202) et le reçu du PNG ont été comparés hors ligne. Cette capture est distincte du ticket GLPI du LAB installé. Elle démontre une consultation ChatOps, pas une remédiation. Dans V8, le carton démarre à 5:55, et la réponse native apparaît à 6:01.

## 3. Prochaine recette minimale : un incrément, un verdict

- **Temporal est qualifié en relecture.** Ne rejouer ni ce contrôle ni le démarrage de référence à 19 conteneurs pour illustrer le chapitre. Pour une capture du même Run, vérifier visuellement Run, incident, deux paires ID/empreinte, décision Policy et absence de soumission d’action.
- **Captures exploitables** : partir du Playwright du dépôt. Pour chaque plan ajouté, consigner le SHA ou digest, le run CI et le Run métier s’il existe, la résolution, le caractère synthétique et le hash du PNG. La [recette n8n](https://github.com/alimtalbi-ata/aiops/actions/runs/47422303429) échoue au repérage de « Manual LAB trigger » après le démarrage, et [Mattermost](https://github.com/alimtalbi-ata/aiops/actions/runs/47422098279) au repérage du champ d’identifiant avant la commande. Ces échecs historiques n’annulent ni les reçus métier ni le plan éditeur n8n qualifié séparément.
- **Reproduction complète** : le [socle source commun](https://github.com/alimtalbi-ata/aiops/actions/runs/47413316731) et la [distribution OCI Enterprise](https://github.com/alimtalbi-ata/aiops/actions/runs/47369546120) sont deux qualifications distinctes. Ne déclarer le profil multiconsole installable depuis le paquet qu’après preuve sur l’installation du candidat exact, sans construire depuis les sources.
