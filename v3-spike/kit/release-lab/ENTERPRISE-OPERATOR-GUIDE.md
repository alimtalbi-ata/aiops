# AIOPS V3 Enterprise — Guide de recette et démonstration LAB

**Statut : recette intégrée LAB réussie sur le SHA indiqué. Pas un certificat de production ni un GO indépendant D.**

Révision produit de référence : `c1e4a4f4b371fcdf7b9ce409b401d99fc668e09d`.
[Qualification associée](https://github.com/alimtalbi-ata/aiops/actions/runs/47369546120).
Le run 47369546120 est SUCCESS le 04/12/2026. Le reçu final atteste runtime_qualified=true et installed_gamma_historical_profile_qualified=true, l4_ready=false, production_authorized=false. Contrôle PO hors ligne de l'archive originale 15860346752 : SHA256 b67a1676ae4d2deb0aa899d40c1add80e5659b99ceffd38f7482a7b2a36415e5, 98 membres uniques, CRC correct, 89 contrôles PASS, dont 72 PNG décodés et empreintes exactes, 8 rapports liés au reçu final. Ce contrôle ne remplace pas D.

## 1. Architecture réellement conditionnée

```mermaid
flowchart LR
  Seed[Inventaire synthétique CMDB] --> Twin[Twin]
  Owner[Appliance owner LAB] --> Core[Core / incidents et Runs]
  Twin --> Core
  Core --> Evidence[Evidence]
  Owner --> Models[Analyst et Critic]
  Models --> Owner
  Owner --> Policy[Policy]
  Policy --> Worker[Worker]
  Worker --> Temporal[Temporal]
  Temporal --> Worker
  Worker --> Target[Cibles proxy synthétiques]
  Target --> Owner
  Owner --> Verify[Comparaison persistée]
  Verify --> Learn[Résolution memory]
  Core --> PG[(PostgreSQL)]
  Twin --> PG
  Evidence --> PG
  Temporal --> TPG[(Temporal PostgreSQL)]
  Verify --> State[(Journaux owner)]
  Learn --> State
  State --> Gamma[GAMMA historique]
  Core --> Gamma
  Evidence --> Gamma
  Twin --> Gamma
  Browser[Appliance navigateur] --> State
```

Schéma logique : les flèches représentent les échanges fonctionnels et non des ports ou une autorisation d'écriture. La lecture historique GAMMA est une phase distincte, après arrêt des processus d'action et des modèles. Les 13 images de distribution ne correspondent pas à 13 services métier simultanés.

| Brique | Rôle observable | Référence |
|---|---|---|
| Core / Twin / Evidence | Runs, contexte topologique, preuves et comparaison | compose et seed du kit |
| Policy / Worker | Admission bornée et exécution orchestrée | campagne owner |
| Temporal + PostgreSQL | Workflows, historique et stockage | rapport Worker, rapport de reprise |
| GAMMA | Vue opérateur desktop ; HITL du profil normal ; lecture seule logique du profil historique | overlay historique |
| Owner et navigateur | Appliances de qualification du LAB | distribution Enterprise signée |
| Analyst et Critic | Deux modèles réels, téléchargés séparément du payload OCI | script de campagne |

Les intégrations Grafana, Prometheus, n8n et les consoles fournisseurs ne sont pas attestées par cette recette. Ne pas les présenter comme des composants déployés ou connectés sur la base de cette seule preuve.

## 2. Installation et frontières

Utiliser exclusivement le workflow existant `.github/workflows/v3-e17-target-bom-ci.yml` et le script `enterprise_oci_campaign.sh` sur runner GitHub-hosted isolé. Le script est un outil de recette, pas un installateur générique pour un poste client.

```mermaid
flowchart TD
  A[Production des images et BOM] --> B[Inventaires SPDX et signature LAB]
  B --> C[Transfert OCI et support allowlist]
  C --> D[Daemon indépendant rootless]
  D --> E[Verification et cold pull des 13 digests]
  E --> F[Assemblage Compose sans build]
  F --> G[Postgres, Core, Twin, Evidence, Policy]
  G --> H[Seeds synthétiques]
  H --> I[Temporal, Worker, modèles isolés]
  I --> J[Six épisodes]
  J --> K[Restart et comparaison readback]
  K --> L[Captures desktop]
  L --> M[GAMMA historique réellement installé]
  M --> N[Reçus et verdict]
```

- Vérifier le SHA produit, la signature, le BOM, les digest OCI, le support autorisé et l'identité du daemon.
- Les modèles sont préparés avant les actions puis isolés du réseau de téléchargement.
- Aucun checkout source dans le runner froid ; aucun rebuild du produit.
- Aucun secret dans la documentation, aucune exécution sur hôte client, aucune autorisation de production.
- Un inventaire SPDX n'est pas un audit CVE. Signature éphémère LAB, pas une chaîne de confiance de production.
- La distribution de démonstration n'est pas une installation client qualifiée. Les conteneurs et volumes de recette sont nettoyés en fin de job.

## 3. Parcours opérateur multidomaine

La campagne exacte parcourt trois familles de proxies, chacune avec une récupération attendue et une non-récupération attendue. Ces cas synthétiques ne sont pas des interventions sur équipements fournisseurs réels. Les six verdicts attendus sont confirmés : trois récupérations, trois non-récupérations. 6 reçus Worker, 6 historiques Temporal, 12 Runs distincts, 42 Evidence distinctes. Les rapports indiquent que la causalité indépendante et l'éligibilité Learn de production ne sont pas attestées.

| Famille | Episode positif | Episode négatif |
|---|---|---|
| VCENTER_API_DOWN | RECOVERED attendu | NOT_RECOVERED attendu |
| NAS_PROTOCOL_UNAVAILABLE | RECOVERED attendu | NOT_RECOVERED attendu |
| NETWORK_PACKET_LOSS | RECOVERED attendu | NOT_RECOVERED attendu |

Pour chaque épisode, montrer le même identifiant de Run à travers les vues disponibles :
1. Catalogue et contexte incident : asset, dépendances Twin et Evidence.
2. Diagnostic : revue IA et justification, avec références originales.
3. Décision : admission Policy, reçu d'exécution Worker et historique Temporal.
4. Verify : comparaison originale et fraîche, verdict et preuves associées. Ne pas assimiler un verdict composant à une causalité indépendante attestée.
5. Learn : entrée de mémoire si récupération éligible, absence d'entrée pour le négatif.
6. Readback : même dossier après redémarrage, sans nouvelle inférence, soumission ou action.

Dans GAMMA historique, ne pas déclencher une intervention : les routes d'action doivent refuser. Le profil normal et le profil historique ont des périmètres différents.

## 4. Mode historique et lecture

Le profil décrit dans [README.md](README.md) réutilise le même conteneur GAMMA et l'overlay [compose.gamma-history-lab.yml](../compose.gamma-history-lab.yml). Il requiert un volume owner existant, le SHA exact de la campagne et les stores d'origine. Le script de recette stoppe Worker, owner et modèles avant démarrage du lecteur. Accès local uniquement sur le port 18080. Aucune commande de provisionnement de volume ni de relecture sur une autre révision.

Les routes autorisées servent le catalogue, le contexte dynamique, le dossier historique et la mémoire de résolution. Le POST dossier est une lecture logique ; le volume SQLite permet les verrous nécessaires et n'est pas un montage physiquement read-only. Ne pas exposer ce profil au réseau public.

## 5. Cahier de recette et supports de démonstration

| Preuve prévue | Vérification | Verdict sur ce SHA |
|---|---|---|
| enterprise-worker-report.json | 6 épisodes terminaux, 12 Runs, reçus Worker et historiques Temporal | PASS archive auditée |
| enterprise-restart-report.json | Identité des services et readback après restart | PASS archive auditée |
| enterprise-gamma-captures/receipt.json | 72 PNG uniques, 6 dossiers x 4 viewports x 3 vues, empreintes et Learn | PASS archive auditée |
| enterprise-gamma-installed-image.json | Image du BOM, UID nonroot, réseau et montages | PASS archive auditée |
| enterprise-gamma-installed-readback.json | Catalogue 12 Runs, 6 dossiers, Learn positif/négatif, refus | PASS archive auditée |
| enterprise-gamma-installed-db-hashes.json | 19 empreintes identiques à la recette navigateur | PASS archive auditée |
| enterprise-cold-runtime-status.json | Verdict global lié aux preuves exactes | PASS archive auditée |

### Storyboard vidéo à réaliser à partir des captures authentiques

| Séquence | Ecran / preuve | Narration |
|---|---|---|
| 1 | Vue d'ensemble architecture | Présenter le LAB synthétique et ses limites |
| 2 | Catalogue et Twin | Sélectionner les trois familles et expliquer les dépendances |
| 3 | Dossier IA / Worker | Montrer preuves, revue et reçu d'action pour un positif |
| 4 | Verify / Learn | Comparer avant-après et le négatif sans apprentissage |
| 5 | Redémarrage / relecture | Montrer mêmes identifiants et conservation |
| 6 | GAMMA installé | Distinguer consultation historique et intervention |
| 7 | Conclusion | Limites et prochaine extension multidomaine |

Utiliser les PNG Playwright originaux, jamais une capture inventée. Les écrans Temporal, Grafana, Prometheus, n8n et DB nécessitent leurs propres captures authentiques avant inclusion. Aucune vidéo ni capture nouvelle n'est produite par ce guide. MTTD/MTTR non mesurés dans les preuves lues ; ne pas inventer de KPI.

## 6. Conservation et décision de livraison

Conserver le kit original et les reçus liés au SHA dans un espace privé autorisé, avec contrôle des empreintes et politique de rétention. Ne pas republier les archives ou données de diagnostic dans un dépôt public. L'expiration des artefacts de transfert n'est pas une preuve de conservation.

Le GO LAB, la qualification L4 et l'autorisation de production sont des décisions distinctes. Le guide ne remplace ni le verdict indépendant D ni la recette réelle. Aucun transfert de PASS à une autre révision.

Sources code : [campagne OCI](enterprise_oci_campaign.sh), [assembleur](assemble.py), [campagne Worker](../../qa/enterprise_proxy_product_worker_campaign.py), [navigateur](../../qa/enterprise_proxy_gamma_product_browser.py), [contrat de convergence](../../qa/enterprise-unification-contract.md).

## 7. KPI et index des preuves mesurées le 04/12/2026

| Mesure | Analyst qwen2.5:0.5b-instruct | Critic qwen2.5:7b-instruct |
|---|---:|---:|
| Appels VALIDATED | 6 | 6 |
| Tokens totaux rapportés | 1600 | 2020 |
| Latence moyenne (ms) | 1322.29 | 15239.38 |
| Min/max (ms) | 960.78 / 2142.33 | 9045.735 / 35034.657 |

Total 3620 tokens, 12 appels. Mesures de cette seule campagne synthétique, pas SLA, pas MTTD/MTTR. Les métriques proviennent des invocations enregistrées et non d'un benchmark indépendant.

[Archive originale des preuves](https://github.com/alimtalbi-ata/aiops/actions/runs/47369546120/artifacts/15860346752), expiration 18/12/2026. Quatre viewports 1366x768, 1440x900, 1600x1000, 1920x1080, 18 PNG par viewport (6 épisodes x overview/dossier/learn). Les overview sont des captures de viewport, les deux autres sont des captures d'éléments, pas des PNG plein écran. Les 72 SHA256 sont conformes et distincts. Six dossiers GAMMA concordent avec les quatre viewports, 3 entrées Learn positives et aucune négative, 3 routes refusées. Huit services redémarrés sans changement d'identité ; les 19 empreintes DB rapportées sont identiques et les deux documents replay sont identiques octet pour octet. Zéro nouvelle action, soumission ou inférence dans les rapports de relecture. Le ZIP n'inclut pas les 19 bases brutes : leurs empreintes sont recoupées entre reçus, pas recalculées depuis les bases elles-mêmes. L'audit PO ne rejoue aucune campagne, ne remplace pas D et ne transfère aucun PASS à CENTRAL. Les captures brutes ne sont pas republiées dans ce dépôt public.

## 8. Montage de démonstration produit hors ligne

Version française V1 : MP4 H.264 1920x1080, 182 secondes, 22 séquences, 18 captures originales du viewport 1920x1080 (6 épisodes x overview/dossier/learn), quatre écrans de présentation. Sous-titres français intégrés et fichier SRT séparé. Aucun audio, pas de voix Sillage/Live disponible pour ce montage. Pas de vidéo interactive ni de capture ajoutée de Temporal, Grafana, Prometheus, n8n ou DB. Source run 47369546120, artefact 15860346752, empreintes des 18 PNG contrôlées avant composition. SHA256 du MP4 livré localement : `1e64e91f004906db6068da0017ef1ccbcc0e60a9230a21ae8a8b3ed6b9f95155` (7 701 879 octets). Aucun binaire vidéo ni capture brute republié dans le dépôt public.

| Temps | Séquence |
|---|---|
| 00:00–00:08 | Introduction |
| 00:08–00:17 | Architecture logique |
| 00:17–00:41 | vCenter récupéré |
| 00:41–01:05 | vCenter non récupéré |
| 01:05–01:29 | NAS récupéré |
| 01:29–01:53 | NAS non récupéré |
| 01:53–02:17 | Réseau récupéré |
| 02:17–02:41 | Réseau non récupéré |
| 02:41–02:51 | Persistance et reprise |
| 02:51–03:02 | Verdict et limites |

La version complète suivante nécessite des captures authentiques supplémentaires des consoles et un parcours interactif qualifié ; ne pas inventer d'écrans ni relancer la campagne déjà réussie pour le seul montage. L4 HOLD, production DENY.

## 9. Extension multiconsole : preuves récupérées et capture Temporal ciblée

Lot distinct `39265404f8097224e9c5250c7755408a150c0c63`, [run 47350445525](https://github.com/alimtalbi-ata/aiops/actions/runs/47350445525), quatre jobs PASS. Archive [15850214381](https://github.com/alimtalbi-ata/aiops/actions/runs/47350445525/artifacts/15850214381) téléchargée : SHA256 31811ffb9bd41f6ee6d0ef7a779b3e48fd29136e55ccf556cfb0288c539d4dc8 conforme, CRC OK, 48 membres dont 13 PNG GAMMA/L4. Aucun PNG de la console Temporal elle-même. Reçus temporal-ui.json et temporal-ui-replay.json identiques en octets, SHA256 a3bd91c70fb6882bb693851465d0a53bac4d260cf248f77ca8b15195974e26c0, 17 événements et deux activités terminées, workflow transport COMPLETED / état métier BLOCKED. Image UI identifiée par digest 6cd528352cbb5cc298c8f308010f6e34dcd6fe3512c7ccab1d165133c9fc3de9. Aucune preuve transférée au candidat Enterprise.

Nouvel outil [poc-temporal-ui-capture.py](../poc-temporal-ui-capture.py) : capture Full HD ciblée sur un workflow synthétique de frontière déjà terminé, à partir du reçu de lecture existant, historique vérifié avant et après. Réservé au runner GitHub-hosted nonroot avec URL loopback, contrôle des requêtes GET/HEAD de même origine, aucun nouveau workflow. Réutilise Playwright 1.51.0. Après obtention de temporal-ui-replay.json dans le LAB source existant et disponibilité de Chromium, créer un dossier de sortie vide et invoquer le script avec l'origine locale, le reçu et ce dossier. Conserver le PNG et le reçu uniquement après succès. Aucun déclencheur CI ajouté. Syntaxe Python et refus d'exécution locale contrôlés ; navigateur réel non exécuté dans ce cycle, route et sélecteur à valider au prochain LAB déjà démarré. Ne pas annoncer une capture Temporal avant cette validation.

| Console | Périmètre existant | Écart V3 |
|---|---|---|
| Temporal UI | Profil orchestration source, image 2.56.4, actions UI désactivées | Absent du BOM Enterprise 13 images ; capture à obtenir sur profil existant |
| PostgreSQL | Deux bases du runtime V3 | Pas de console graphique dans le BOM ; privilégier requêtes de lecture et preuve de même Run |
| Prometheus | config/prometheus/prometheus.yml : cibles aiops2-* | Vérifier /metrics, identités et réseau V3 avant adaptation |
| Grafana | Provisioning et dashboard ACME existants AIOPS2 | Adapter datasource et métriques V3, sans afficher de valeurs fictives |
| n8n | integration/n8n/incident-to-run.json et README | Import contrôlé, credentials propres LAB, API canonique seulement, aucun accès direct aux tables métier |

Pas de reprise aveugle du Compose racine AIOPS2 ni d'ajout de services au candidat qualifié. Les captures historiques restent distinctes par SHA, les consoles complémentaires ne sont pas déclarées intégrées. Aucun secret ni PNG brut republié.

## 10. Observabilité source LAB — qualification réussie

Source 15ae13b81afba4f9c8d942f2fdf37e68ada8d6f1, [run 47383900067](https://github.com/alimtalbi-ata/aiops/actions/runs/47383900067) SUCCESS, artefact [15866536325](https://github.com/alimtalbi-ata/aiops/actions/runs/47383900067/artifacts/15866536325) téléchargé et audité : SHA256 2f016240c95c6b62b8455fa3d487b8f4663b93240fd7638eb626fc1ca1f3871c, CRC OK, deux PNG 1920x1080 ouverts et hashés, reçu PASS. Prometheus 5/5 cibles UP ; Grafana et Prometheus 10 séries concordantes, comptages SQL inchangés avant/après. LAB source : 1 Run, 34 nœuds Twin, 2 Evidence ; ne pas assimiler ces valeurs aux six épisodes Enterprise du run 47369546120. Grafana capture montre les six indicateurs et le graphique de scrape (légende visible de quatre séries à l'instant de capture, contrôle API des cinq services séparé). Images effectivement utilisées : grafana/grafana@sha256:ac461fb352abc50da10a51c7d02462e9c05488f11f53f14b3ad79a8145f638a0 et prom/prometheus@sha256:5ce7540c3c00ef4ab0c9d2c995c6a5b9c421f44b4a115d97a2c7af3b1c21cbb0. Aucune campagne métier rejouée. Ce lot ne qualifie pas le BOM Enterprise, aucune autorisation production.

Captures originales dans le ZIP : prometheus-targets.png (65ad6a6b9a4a9935bf4102a615f91355b81de7933781b9d0de90f8ded190d4de), grafana-command-center.png (9dfeeb1e5e5cac5e19631045f98375360cf77141baf2c85e1d8c413be386e419). Pour la vidéo, identifier ces écrans comme un LAB source distinct, pas un enregistrement synchronisé des six épisodes.

n8n : preuve SQL déjà acquise ; commit d88f3727 propose une preuve de réception par quatre invocations CLI réelles et séquence cumulative de reçus de la passerelle, confrontée aux trois Runs PostgreSQL. Pas d'affirmation sur l'historique interne CLI ; qualification en cours. Aucun blocage pour le candidat Enterprise qualifié.

## 11. n8n réel et vidéo de démonstration V2

Source d88f37272df4b1ce78294ac8dae19f80641034af, [run 47385062406](https://github.com/alimtalbi-ata/aiops/actions/runs/47385062406) SUCCESS. Reçu [15867701130](https://github.com/alimtalbi-ata/aiops/actions/runs/47385062406/artifacts/15867701130) SHA256 740c70d5a0bf4e18f833459269610615f31c26bc689c5a2fb26cfe728e9c6978 et contre-preuve SQL [15868035482](https://github.com/alimtalbi-ata/aiops/actions/runs/47385062406/artifacts/15868035482) SHA256 ed114fff4bbb531ce55fe26a838282aef0f3d96263b1b89b472a742dcbbd8682, téléchargés, CRC et SHA conformes. 4 invocations CLI réussies, 4 reçus gateway séquentiels, 3 incidents et Runs DEMO distincts, répétition réutilisant le Run, 0 reçu d'exécution. vCenter RUN-F12E905367507B4E, NAS RUN-5FDEEEACC759E257, réseau RUN-591274F48965E480. Identités SQL/reçu concordantes. Qualification d'admission source seulement ; historique interne CLI, atomicité multistore, remédiation et BOM enrichi non qualifiés.

Vidéo V2 produite dans le LAB de travail : enterprise-demo-v2.mp4, 7 973 238 octets, SHA256 04a703aad3a69686deddc531a90dded25b7a136209af28b706ea53a33f754a14, 218 secondes, H264 1920x1080 12fps, piste sous-titres français, sans audio. 25 séquences : 22 précédentes conservées, 03:02 Prometheus (12s), 03:14 Grafana (12s), 03:26 synthèse du reçu n8n (12s). 20 captures originales utilisées, trois LAB distincts signalés ; pas d'enregistrement interactif ni capture console n8n. Fichier vidéo non republié sur le dépôt public.

Conservation urgente distribution Enterprise run 47369546120 : ZIP 15860115620 (5 016 662 octets, SHA256 6ad0c4595112d1bbca5cf12c5f00d1b4acbdeeb57027744ebba931538d5a6609) et support 15859950227 (115 669 octets, SHA256 1e6c44c62a07cd5adabaceab0ea831d3e2cb5790fd3555bea01a84cc10f56dde) téléchargés et CRC conformes dans espace de travail. Payload original [15859657056](https://github.com/alimtalbi-ata/aiops/actions/runs/47369546120/artifacts/15859657056) 1 516 032 158 octets SHA256 3bf8a56eaa3ddba055e1b83fb3312621e111b47c997984e8846caf04fb3497e2, expiration 05/12/2026 16:00:48 UTC. Téléchargement connecteur refusé car limite 536 870 912 octets. Non sauvegardé localement : télécharger original depuis GitHub et conserver avec distribution et support dans stockage privé autorisé. Pas de nouveau build ni de nouvelle campagne pour conservation ; pas de garantie de sauvegarde pérenne des fichiers de travail.
