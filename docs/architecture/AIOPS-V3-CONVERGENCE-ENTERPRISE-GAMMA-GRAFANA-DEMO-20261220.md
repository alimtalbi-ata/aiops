# AIOps V3 — plan de convergence Enterprise / GAMMA / Grafana / Demo (20 décembre 2026)

## Portée et état des preuves

Ce document est un **plan d'intégration**, pas une preuve de qualification ni une autorisation de fusion. État observé des PR : #1138 (GAMMA, draft), #1134 (Grafana, draft), #1130 (Enterprise convergence, draft), #1136 (Demo, draft), #1137 (ADR, draft). #1133 est fusionnée.

## Matrice de recouvrement constatée dans les fichiers des PR

| Fichier | PR concernées | Arbitrage |
| --- | --- | --- |
| `v3-spike/kit/release-lab/console-release-ci.sh` | #1138, #1130 | Intégrer le reçu SHA HTML GAMMA et conserver intégralement les pins/gates du producteur Enterprise. |
| `.github/workflows/v3-full-enterprise-release.yml` | #1134, #1130 | Préserver le contrôle du dashboard signé ET les contrôles d'admission/recette Enterprise. |
| `v3-spike/kit/release-lab/enterprise_oci_campaign.sh` | #1138 seulement dans ce groupe | Conserver la comparaison récepteur du SHA HTML installé au reçu producteur. |
| `v3-spike/kit/observability/grafana-dashboard.json` | #1134 seulement | Qualifier les octets du dashboard réellement embarqué, pas seulement la source. |
| `v3-spike/vertical/operator.html` | #1138 seulement | Vérifier les captures et la navigation sur l'image installée. |
| `v3-spike/kit/san-sim/*` et layout NovaShop | #1136 seulement | Adapter Demo à Enterprise, sans changement ni redéploiement du coeur. |

Les recouvrements sont établis par les listes de fichiers modifiés, **pas** par une simulation de merge : les conflits effectifs restent à tester.

## Ordre de convergence sans double travail

1. **CENTRAL** : figer les SHA des candidats #1130, #1138, #1134, #1136 ; vérifier base et écarts, et choisir une seule branche d'intégration autorisée.
2. **C / D** : intégrer #1130 avec #1138, en conservant les deux ensembles de vérifications producteur/récepteur et le SHA HTML GAMMA. Ne jamais modifier les reçus historiques.
3. **D / observabilité** : intégrer #1134 ; contrôler que le support manifest signé couvre le dashboard et que le récepteur lit les mêmes octets. Un PASS source-kit ne vaut pas PASS OCI signé.
4. **A** : exécuter le parcours GAMMA réel (Run, Evidence, IA, Policy/HITL, Verify, Learn), sur le candidat intégré ; conserver les états UNKNOWN/DENY lorsqu'aucune preuve serveur ne justifie mieux.
5. **C / Demo** : qualifier #1136 comme extension facultative, avec préflight de compatibilité versionné. Installer/désinstaller Demo sans changement d'image, volume, réseau ou configuration Enterprise ; refuser une version incompatible.
6. **D indépendant** : vérifier bundle signé, cold install, readback des octets GAMMA et Grafana, signatures, manifestes, preuves de scénarios et échec fermé sur altération. Réutiliser les recettes existantes et ne relancer que les vérifications invalidées par l'intégration.
7. **CENTRAL** : fusion uniquement si la preuve CI et les reçus correspondent au SHA exact de la branche candidate ; publier limites et statut dans les PR concernées.

## Conditions bloquantes

- Enterprise doit fonctionner sans OCI Demo ; aucune dépendance au simulateur ni redéploiement du coeur.
- Ne pas confondre captures de fixtures Chromium, exécution backend réelle, et preuve de distribution signée.
- Ne pas transformer une décision IA, un état Core RESOLVED ou une simulation en preuve de remédiation effective.
- Ne pas assouplir les protections d'admission LAB, ni autoriser la production par simple passage des tests LAB.
- Aucun merge automatique de branches divergentes sans inspection des différences sur les fichiers partagés.

## Critères d'acceptation minimaux

- SHA exact source / merge CI / bundle / installation traçable.
- HTML GAMMA installé égal au reçu du producteur ; mismatch rejeté.
- Dashboard Grafana installé égal à l'actif du support manifest signé ; mismatch rejeté.
- Un Run E17 réel RECOVERED et un NOT_RECOVERED avec Evidence/Verify et captures cohérentes.
- Demo optionnelle compatible, et Enterprise inchangée avant/après installation et retrait de Demo.
- Résultats et limites documentés sur GitHub ; aucune promotion de statut sans preuve.

## Vérification de divergence (GitHub compare, 20/12)

Comparaisons directes avec `main` (HEAD observé `779daff6ab7e16742d29c478d3eecc14a78c2de5`) :

| Candidat | SHA exact | GitHub compare vs main | Ahead | Behind |
| --- | --- | --- | ---: | ---: |
| #1130 | `a48a29d7c80db905f512878a5e6bb3006b78b3fe` | diverged | 2502 | 17 |
| #1138 | `6ecdd10d88a9fc1215a324987ed141c3daa271f8` | diverged | 2509 | 17 |
| #1134 | `dbc80b11e47371f65f177f112f18cbc0259c2132` | diverged | 2515 | 17 |

**Conséquence** : ne pas lancer de fusion mécanique de ces branches sur `main`. Les compteurs portent sur l'historique Git complet, pas sur le nombre de modifications métier utiles. Déterminer le merge-base et les commits pertinents, comparer les arbres des chemins critiques, puis construire un train de convergence minimal sur une base commune. Aucun conflit de merge n'a été simulé ni résolu par ce constat.

## Comparaison directe des trains — décision de base commune

Comparaison GitHub des SHA figés ci-dessus :

- `#1130...#1134` : **ahead 13 / behind 0**, merge-base **égal au HEAD #1130** `a48a29d7c80db905f512878a5e6bb3006b78b3fe`. Le candidat Grafana #1134 est déjà descendant du candidat Enterprise #1130. **Ne pas réintégrer #1130 dans #1134** ; retenir le HEAD #1134 comme base candidate, sous réserve d'une nouvelle vérification si les branches avancent.
- `#1130...#1138` : **diverged, ahead 67 / behind 60**, merge-base `e4e006cff5cd36828135a31c550b767aaad444d3`. Ce train GAMMA exige une réconciliation sélective, pas un fast-forward.

Chemins critiques identifiés par la comparaison directe :

1. `v3-spike/kit/release-lab/console-release-ci.sh` : vérifier les deux contrôles producteur et conserver l'empreinte GAMMA.
2. `.github/workflows/v3-full-enterprise-release.yml` : le HEAD #1134 porte déjà les modifications Enterprise et Grafana ; ne pas remplacer ce workflow par celui de #1138 sans revue de chaque hunk.
3. `v3-spike/vertical/operator.html` : intégrer la présentation GAMMA, préserver les IDs et API, vérifier les octets installés.
4. `v3-spike/kit/observability/grafana-dashboard.json` : conserver les 16 panneaux et la preuve du support manifest signé.

**Étape d'exécution** : figer le HEAD #1134, comparer les fichiers critiques à #1138 et appliquer uniquement les changements manquants sur une branche dédiée. Les tests de source et les preuves de distribution doivent porter sur le nouvel arbre, jamais sur les SHA historiques. Aucun merge ni CI de cet arbre n'a été exécuté dans cette analyse.
