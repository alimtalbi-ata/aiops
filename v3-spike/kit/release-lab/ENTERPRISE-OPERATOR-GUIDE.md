# AIOPS V3 Enterprise — Guide de recette et démonstration LAB

**Statut : guide de préparation, pas un certificat de livraison. LAB synthétique isolé uniquement.**

Révision produit de référence : `c1e4a4f4b371fcdf7b9ce409b401d99fc668e09d`.
[Qualification associée](https://github.com/alimtalbi-ata/aiops/actions/runs/47369546120).
Le producteur et l'import indépendant des 13 images sont PASS au relevé du 04/12/2026 ; la campagne fonctionnelle est encore en cours. Les preuves attendues ci-dessous ne sont pas déclarées acquises.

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

La campagne exacte parcourt trois familles de proxies, chacune avec une récupération attendue et une non-récupération attendue. Ces cas synthétiques ne sont pas des interventions sur équipements fournisseurs réels.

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

| Preuve prévue | Vérification | Statut initial |
|---|---|---|
| enterprise-worker-report.json | 6 épisodes terminaux, 12 Runs, reçus Worker et historiques Temporal | En cours |
| enterprise-restart-report.json | Identité des services et readback après restart | A confirmer |
| enterprise-gamma-captures/receipt.json | 72 PNG uniques, 6 dossiers x 4 viewports x 3 vues, empreintes et Learn | A confirmer |
| enterprise-gamma-installed-image.json | Image du BOM, UID nonroot, réseau et montages | A confirmer |
| enterprise-gamma-installed-readback.json | Catalogue 12 Runs, 6 dossiers, Learn positif/négatif, refus | A confirmer |
| enterprise-gamma-installed-db-hashes.json | 19 empreintes identiques à la recette navigateur | A confirmer |
| enterprise-cold-runtime-status.json | Verdict global lié aux preuves exactes | A confirmer |

### Storyboard vidéo à constituer après disponibilité des vraies captures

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
