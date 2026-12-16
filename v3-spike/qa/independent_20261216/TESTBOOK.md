# Recette indépendante D · 16 décembre 2026

**HOLD L4.** Produit CENTRAL [138bb53b75fbc7a50d7a7df72713743ea9f41c6f](https://github.com/alimtalbi-ata/aiops/commit/138bb53b75fbc7a50d7a7df72713743ea9f41c6f). La CI D distingue le SHA du produit du SHA du banc de test. Une CI verte confirme les contrôles ci-dessous, y compris le constat de l’échec E32 historique. Aucune fusion ni autorisation de production.

La campagne complète le [cahier antérieur](../TESTBOOK-CLIENT-CONSOLIDATED-46611171280.md) pour [#845](https://github.com/alimtalbi-ata/aiops/issues/845). Les résultats de branches distinctes ne sont pas cumulés pour qualifier CENTRAL.

| Test | Verdict sur CENTRAL | Vérification et limite |
|---|---|---|
| T1 | NOT_RUN | Installation Ubuntu vierge, racine configurable, socket, DockerRootDir, montages et refus du mode rootful à démontrer ensemble. |
| T2 | NOT_RUN | Aucun démarrage OCI complet sur ce SHA dans cette recette. Les contrôles du récepteur externe figurent ci-dessous. |
| T3 | PASS synthétique | D01, ressource demo-node, tenant synthetic-demo, métrique de supervision, log applicatif, événement de changement et doublon. Attendu et obtenu 4 entrées → 3 signaux uniques → 1 incident, 3 empreintes distinctes. Même résultat en ordre inverse. D02 conflit d’identité, D03 mélange de tenants et D04 fausse récupération rejetés. Aucun adaptateur réel attesté. |
| T4 | PARTIEL | Analyse et critique déterministes, références invalides, preuves vides, doublons. RCA UNKNOWN pour D01. Aucune causalité ou inférence réelle qualifiée sur ce produit. |
| T5 | PARTIEL | [Navigateur CENTRAL](https://github.com/alimtalbi-ata/aiops/actions/runs/49146102198/job/151182024106), 25 PNG dont 18 avec SHA individuel. Vérification simulée RECOVERED et UNKNOWN, commandes simulées. Aucune preuve de Worker réel par ces captures. |
| T6 | PASS composants | Simulation seule après approbation, refus par défaut, approbation à usage unique, concurrence, réouverture et contrôle intertenant synthétique. Isolation réseau de bout en bout à qualifier. |
| T7 | PARTIEL | Sauvegarde et réouverture du registre de démonstration, refus du rejeu après restauration, tests de lecture d’archives et de schéma Temporal. Aucune restauration complète sur machine vierge. |
| T8 | PARTIEL | JUnit, journaux, horodatage UTC, pins et verdict produits par le workflow D. Il manque la chaîne complète avec images, IA et navigateur sur un seul SHA. |

## Périmètres externes

- [PR #1042](https://github.com/alimtalbi-ata/aiops/pull/1042) · 22 succès, 7 ignorés, 1 échec sur 30. [Publication E32](https://github.com/alimtalbi-ata/aiops/actions/runs/49106636475/job/151056762511) sur le checkout de fusion 63606ba994a23940bdbc22999018bbef0d156262. Trois paires sur quatre. Le premier cache est incomplet. Le motif d’invocation manque. Le passage isolé ultérieur ne corrige pas rétroactivement ce résultat.
- [Cache seul](https://github.com/alimtalbi-ata/aiops/actions/runs/49892194186) · RUN-172962AFB90641D5, deux modèles validés, 591 tokens déclarés, trois preuves, aucune admission ni exécution. Le [contrôle d’escalade](https://github.com/alimtalbi-ata/aiops/actions/runs/49896772754) utilise des réponses simulées.
- [Récepteur](https://github.com/alimtalbi-ata/aiops/actions/runs/49890415148) · source des images b35854e1bca2193b76a65e4ad06cbcb92ab09750, 24 images, 13 services techniques redémarrés, empreinte du jeu synthétique inchangée, 6 services métier démarrés ensuite. Aucun taux de restauration globale déduit.
- [GAMMA](https://github.com/alimtalbi-ata/aiops/actions/runs/49899114531) · six captures historiques, deux tailles, quatre Runs, refus des entrées inconnues et altérées. Index identique à la [recette Learn](https://github.com/alimtalbi-ata/aiops/actions/runs/49897801614). Aucune nouvelle panne ni inférence.
- MTTR, taux de récupération autonome, faux positifs et coût IA non calculables avec ces échantillons.

## Reproduction

Le [workflow D](../../../.github/workflows/v3-d-central-receipts.yml) exécute les 64 tests des neuf modules indiqués dans accept.py et les quatre tests D. Les deux checkouts sont distincts. Les résultats JUnit et les SHA sont dans l’artefact D. Les [neuf archives originales](pins.json) sont contrôlées par SHA-256 et CRC avant lecture. Le test négatif modifie une copie temporaire. Après expiration des originaux, le contrôle exige des copies de même empreinte. Ne pas remplacer un fichier manquant par une autre campagne.

Prochain critère de sortie pour C et D — qualifier le candidat commun sur un SHA figé avec installation, chaîne E32 complète, restauration à froid et parcours GAMMA relié à ce même runtime.
