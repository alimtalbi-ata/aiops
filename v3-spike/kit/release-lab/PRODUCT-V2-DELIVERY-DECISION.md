# V3 Enterprise — décision de livraison LAB et migration BOM V2

## État au 2 décembre 2026

**HOLD L4 / DENY production.** La distribution LAB est installable à froid. Le produit durable n'est pas qualifié. Ce document est une décision de cadrage et non un reçu de qualification.

| Périmètre | Identité exacte | Preuve |
|---|---|---|
| CENTRAL intégré | 55c756c776d07c044393812dce18a936c7ff58da | [OCI post-fusion](https://github.com/alimtalbi-ata/aiops/actions/runs/46978717892) SUCCESS |
| #1031 candidat | head c596c0e2969d6042b8289582cca5155f7b6ebb13, base 55c756c776d07c044393812dce18a936c7ff58da, merge 331b142a0e86ce9158c8c9bde3bbf12e7c1420b1 | [OCI](https://github.com/alimtalbi-ata/aiops/actions/runs/46981053672) SUCCESS; campagne multidomaine initiale FAILURE, relance en cours au relevé |
| Conservation #1031 | 15661886215 | [ZIP originaux](https://github.com/alimtalbi-ata/aiops/actions/runs/46985561121/artifacts/15661886215), expiration 01/01/2027 |
| Audit signature LAB | 9cb1ca564a45a0569719172ebe9b54b988da739c | [Audit](https://github.com/alimtalbi-ata/aiops/actions/runs/46987584873/artifacts/15662436999) SUCCESS, Ed25519 clé LAB, altération rejetée |
| Contrat inventaire V2 | même SHA 9cb1ca5 | [Régression](https://github.com/alimtalbi-ata/aiops/actions/runs/46987584526) SUCCESS |
| Continuité Worker | bd73d743f168b86f946beb53ddcc7fa7779dbbcd | [3 redémarrages](https://github.com/alimtalbi-ata/aiops/actions/runs/46985154428) SUCCESS, défaut intermittent initial non expliqué |
| GAMMA desktop historique E32 | 7d4a51ab95800c8555568b073ceddc34c0623fbf | [5 captures réelles](https://github.com/alimtalbi-ata/aiops/actions/runs/46982948617/artifacts/15658494442), pas intégré à CENTRAL |
| Audit archives Worker/GAMMA | 045d29a7adc10c6bbd68d572e9514cee19fccacd | [Audit hors ligne](https://github.com/alimtalbi-ata/aiops/actions/runs/46986752597/artifacts/15661861679) SUCCESS |

## Décision de topologie

GO de cadrage pour un contrat V2 distinguant les neuf services runtime et dix capacités. HITL est porté par GAMMA, pas une image fictive séparée. E17-target et capacity-client sont réservés aux qualifications. Core porte la migration applicative et Temporal sa migration d'orchestration. Ne pas supprimer le gate V1 tant que la migration de remplacement n'est pas qualifiée.

## Matrice de sortie du HOLD

| Contrôle | État | Condition de clôture | Responsable |
|---|---|---|---|
| Fusion #1031 | HOLD | campagne intégrale verte, audit D du tuple exact, contrôle C parents/arbre | D/C |
| Topologie V2 | candidat statique qualifié | contrat et runtime compose validés sur images durables | C/D |
| Registre durable | NOT_QUALIFIED | namespace approuvé par configuration, accès authentifié, publication et pull par digest sur runner vierge; pas de registre loopback | C |
| Provenance | intégrité locale / signature LAB | identité de signature de confiance indépendante du manifeste, lien source/image/SBOM | C/D |
| Vulnérabilités | NOT_RUN | scan des neuf images exactes, base datée, politique et exceptions explicites | C/D |
| Licences | NOT_QUALIFIED | inventaire par image, examen des obligations et décision de conformité | C |
| Installation durable | NOT_RUN | installation à froid sans checkout/rebuild, upgrade, rollback et restauration testés | C/D |
| GAMMA E32 | LAB source PASS | intégration, test navigateur sur image distribuée; synthèse visible desktop | A/C/D |
| Autonomie E32 | conseil et précontrôle | publication protégée, admission distincte, consommation unique, Worker et Verify indépendants, Learn vérifié | B/D |
| Isolation et restauration | preuves partielles | ACL tenant sur nouvelles routes, reprise durable; atomicité multistore non revendiquée | C/D |

## Règles d'exécution

Les fixtures et archives historiques ne sont jamais transformées en attestations d'une image republiée. L'intégrité des rapports de scan et signature ne prouve ni le résultat du scan ni la confiance de la clé. La clé Ed25519 du LAB n'est pas une racine de confiance externe. Le connecteur n'offre pas d'opération de publication dans un registre; C doit utiliser la CI et une configuration approuvée, sans exposer de secrets ni présumer d'identifiants disponibles. Les preuves exactes sont conservées et vérifiées, mais leurs dates d'expiration restent à surveiller.

Aucune modification de CENTRAL, de #1031 ou de son tuple par ce document. Aucun PASS transféré, aucun GO production. Toute fusion sous contrôle D/C.
