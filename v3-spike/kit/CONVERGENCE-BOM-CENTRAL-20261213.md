# AIOps V3 — Levée du blocage BOM produit

**Verdict : préflight produit en échec, L4 en attente, production non autorisée.**

## Écart vérifié

| Périmètre | Contrat observé | Conséquence |
|---|---|---|
| CENTRAL `d4c0baef` | Le [préflight produit](https://github.com/alimtalbi-ata/aiops/actions/runs/48004698546/job/147267995160) s’arrête sur `product-bom.json` absent. Le manifeste de provenance produit est également absent de l’arbre. | Ne pas relancer ce préflight sans nouveaux intrants. Le [BOM E17 isolé](https://github.com/alimtalbi-ata/aiops/actions/runs/48004698423) ne lève pas ce blocage. |
| [Compose produit CENTRAL](https://github.com/alimtalbi-ata/aiops/blob/d4c0baefad5bb91e816786cbaa1a5f03fece263c/v3-spike/product/docker-compose.yml) | 7 services du socle, plus le profil démo ; HITL séparé, pas de Twin ni des deux PostgreSQL explicites. | Un BOM de la topologie LAB V2 ne peut pas qualifier ce Compose en remplaçant seulement les digests. |
| [Contrat candidat V2 dans `d482ff84`](https://github.com/alimtalbi-ata/aiops/blob/d482ff8405a3acca208f6e854a6483528a4c061a/v3-spike/kit/release-lab/product_topology_candidate.py) | 9 services, HITL dans GAMMA, 2 images QA réservées. Les vérifications croisées existantes laissent `product_bom=NOT_QUALIFIED` et `contract_migration_approved=false`. | Réutiliser les contrôles V2 après arbitrage de topologie. Ne pas traiter les images QA supplémentaires d’un kit LAB comme des services produit. |
| [NovaShop E34](https://github.com/alimtalbi-ata/aiops/actions/runs/49089677954/artifacts/16666002801) | `06f8af93`, Run `RUN-E2F4842C9968A74C` : une intervention Temporal, 5 contrôles client, `RESOLVED` Core et PostgreSQL v3, 3 Evidence. NovaShop signé, AIOps construit depuis les sources de la recette. | Preuve à retenir pour la démonstration ; aucune qualification du candidat OCI Enterprise par transfert. |

## Séquence minimale

1. **CENTRAL** gèle un SHA avec un Compose canonique et un contrat de topologie unique. Choix recommandé à qualifier : V2, pour rendre le Twin, les deux bases et l’emplacement HITL explicites. Le présent relevé ne change aucun contrat.
2. **D** produit le BOM et les preuves de provenance des images exactes pour ce SHA, avec digests, plateforme, licences, sources, reçus de registre, SBOM et vérification de signature indépendante. Les images QA restent séparées. Aucun digest déduit ni emprunté à une autre topologie.
3. **D/C** valident d’abord les contrôles statiques du BOM et du Compose. Puis installation à froid sans checkout et reprise sur un récepteur distinct, selon le contrat retenu ; joindre résultats et périmètre au même SHA. Le contrôle structurel de provenance ne remplace pas l’attestation de registre.
4. **B/C** rejouent uniquement les recettes nécessaires sur le candidat retenu : E32 sur le runtime installé, négatif sans clôture, E17 avec approbation par une personne habilitée sur le même Run et refus sans permission. NovaShop E34 déjà validé sur son périmètre : ne pas relancer ce Run pour documenter.

Critère de sortie : BOM, Compose, réception à froid et qualification fonctionnelle reliés au **même candidat immuable**, avec verdict indépendant de D. Jusqu’alors : démonstrations LAB ciblées, pas de livraison Enterprise.
