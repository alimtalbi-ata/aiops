# E32 : lecture indépendante de Policy sur le cache Paiements

**Lecture seule validée ; remédiation E32 non qualifiée.** Ce n’est ni le paquet E17 ni un GO L4.

- Produit signé LAB `8641caade2ed06182c8043b8dc81659a5c88421f`, [producteur 47696152027](https://github.com/alimtalbi-ata/aiops/actions/runs/47696152027).
- [Récepteur 47698016874](https://github.com/alimtalbi-ata/aiops/actions/runs/47698016874), harnais `aa147f1d16959b7afd2f992e6070f01e4ae0b707`, daemon dédié distinct. Installation à froid : 17 images, 13 services, sans reconstruction ni récupération du code du produit. Ensuite, six imports vérifiés sur Policy, Evidence et enterprise-owner.
- [Archive de preuve originale 16008610504](https://github.com/alimtalbi-ata/aiops/actions/runs/47698016874/artifacts/16008610504) : 11 935 octets, SHA-256 `a1e77d51ee7dcc709db40a61ef494efbadc6e41761949164c19624741a9def7e` recalculé, douze fichiers CRC valides.
- Scénario existant `CACHE_CONNECTION_FAILURE`, actif `NODE-CI-ENT-CACHE-PAY`, Run `RUN-3E4323A10A01BDB5`, incident `INC-CI-INGEST-d6e53ebe6489dfeaf2d0e60c5cd7bd70`, plan `b1fee9f28f215f27ac68b1ba9f71ca57fb97a60c724758606eb9b993ac3c6605`. Deux appels modèles réels. Recontrôle de la cible après relecture des données canoniques.
- `PASS_POLICY_READBACK_ONLY`, décision `DENY`, aucun droit délivré, zéro tentative autorisée, zéro exécution Worker ou Temporal dans le témoin. Aucune conclusion de récupération / Verify ou Learn, aucune capture de ce Run. Le reçu OCI est distinct du reçu métier.

**Condition de reprise :** B spécifie le changement standard cache à partir du workflow existant et sa règle d’admission indépendante pour le LAB. Elle doit lier Run, actif, cible et plan à une seule autorisation à durée bornée, refuser les preuves périmées, un défaut disparu, les substitutions et le rejeu, et garder le refus par défaut. C conserve les archives privées originales et prépare le prochain tuple signé seulement quand cette règle est implémentée. Aucune répétition de la lecture à froid pour prouver le même point. Le verdict indépendant et l’approbation humaine réelle E17 restent distincts.
