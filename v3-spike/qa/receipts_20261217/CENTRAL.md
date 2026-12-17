# CENTRAL · Revue du 17 décembre 2026 · [#845](https://github.com/alimtalbi-ata/aiops/issues/845)

**HOLD L4.** La correspondance de GAMMA est établie sur [4eebac4902c82f55daf48148df9f13d1cffe03ad](https://github.com/alimtalbi-ata/aiops/commit/4eebac4902c82f55daf48148df9f13d1cffe03ad). La branche de contrôle ajoute uniquement des vérifications et cette note. Elle n’est pas un nouveau runtime qualifié.

## Deux comparaisons reproductibles

Les [cinq archives du candidat](installed-pins.json) proviennent du [navigateur](https://github.com/alimtalbi-ata/aiops/actions/runs/49995699904) et du [récepteur](https://github.com/alimtalbi-ata/aiops/actions/runs/49995699918). Le HTML et le CSS des deux campagnes concordent. Les cinq fichiers livrés sont identiques au dépôt. L’extension reste distincte de la signature OCI. Les cinq raccourcis ont déplacé le focus sans appel réseau. Les 24 vues du catalogue sont synthétiques. Les neuf captures du récepteur concernent le parcours installé en LAB. Le Run synthétique RUN-E5977BC66E15B395 a quatre preuves. Le reçu PostgreSQL recense 20 tables et 110 lignes. Aucune inférence ni intervention Worker sur ce parcours.

Le [cahier D](TESTBOOK.md) documente la version antérieure. Les [six anciennes archives](journey-pins.json) restent un test négatif. Depuis ce répertoire avec les ZIP nommés par ID, exécuter `python3 -O audit_installed.py originals` puis `python3 -O audit_journey.py originals --require-installed`. Le premier doit réussir et le second doit refuser le mélange historique. La CI restitue les deux rapports et la cause du refus. Aucun de ces contrôles ne réexécute les services.

## Travaux à coordonner

| Rôle | Prochaine preuve attendue |
|---|---|
| A | Maintenir le parcours clavier et les cinq fichiers vérifiés. Distinguer les compteurs d’observation des résultats de Verify. |
| B | Rejouer les trois familles Capacity avec Analyst/Critic, refus Policy, escalade, récurrences et relecture Learn sur le runtime candidat. Les traces 5d8e23fc restent historiques. |
| C | Vérifier les bases Temporal et l’autorité du collecteur après restauration isolée avec l’historique lié au reçu d’action. Seul C fusionne après qualification complète. |
| D | Refaire la recette indépendante T1–T8 sur le SHA de livraison exact et vérifier la concordance des archives. Le présent audit CENTRAL ne vaut pas validation D. |

## Chemins modifiés par les deux PR

Base observée 138bb53b75fbc7a50d7a7df72713743ea9f41c6f. [#1038](https://github.com/alimtalbi-ata/aiops/pull/1038) au SHA 107287a5e85be0cc2aaf7cee838cf4a03210333e et [#1042](https://github.com/alimtalbi-ata/aiops/pull/1042) au SHA e80d1f4a6687eb8c395e1e724f41c1ca55be7ddc. Les empreintes Git différentes appellent une revue du contenu. Elles ne suffisent pas à établir un conflit de fusion.

| Fichier | Blob #1038 | Blob #1042 |
|---|---|---|
| app/worker/v3_boundary.py | 9442b713f8e2 | 477d5c1bab74 |
| app/worker/v3_boundary_workflow.py | cca57e9ecee6 | f29c3af5fba8 |
| v3-spike/kit/poc-image-bom.py | 39d1e0423d0e | 27dc7ff5bd9b |
| v3-spike/kit/release-lab/distribution_manifest.py | 2c508cc6c22d | b64a3b17509f |
| v3-spike/kit/release-lab/oci_envelope.py | ff1b05c45bd8 | 5924c5e58de8 |
| v3-spike/kit/release-lab/oci_transport.py | 137ede332bbe | a6a1961a6141 |
| v3-spike/kit/release-lab/stage-e17-target.py | c955c1d671c6 | 901784b06984 |
| v3-spike/vertical/ai_invocation_ledger.py | 915b3abcff46 | b4ce9600e050 |

Revoir ensemble le Worker et son workflow, puis le registre IA et les fichiers de distribution. Conserver la vérification des octets signés et contrôler les SHA à nouveau avant toute intégration. Aucune autorisation de production.
