# Inventaire signé du candidat LAB d482ff84

Contrôle hors ligne sur l'[archive de preuve du producteur](https://github.com/alimtalbi-ata/aiops/actions/runs/48977570435/artifacts/16618139186) et les [pins du récepteur E32](https://github.com/alimtalbi-ata/aiops/blob/0d713cc9dfb4f8bc164d502b524db54e223a0c68/.github/lab-pins/common-oci-d482ff84.json). Utiliser ces fichiers originaux, pas des valeurs déduites. L'audit recalcule le SHA-256 de la ZIP, vérifie la signature Ed25519 à partir de la clé épinglée, contrôle les empreintes des index et des 24 SPDX, puis applique la validation Compose V2 existante au Compose exact scellé (profil schéma E17 nommé).

```sh
python3 -O v3-spike/kit/release-lab/audit_common_signed_inventory.py producer.zip reviewed-pins.json
```

Le [résultat](common-d482ff84-lab-inventory.json) compte **9 images runtime**, **2 images de qualification V2**, **2 images QA LAB supplémentaires** et **11 images de consoles et services complémentaires LAB**. Les 24 SPDX totalisent 8 139 entrées de paquets ; il ne s'agit pas d'un décompte de paquets uniques. Le Compose de base comporte un seul port loopback GAMMA et trois volumes d'état. Le résultat est déterministe ; substitution des pins et altération d'un octet de l'archive refusées.

**Pas un BOM produit.** Cet audit de métadonnées ne relit pas les couches OCI, n'atteste pas un registre, ne lance pas un scan de vulnérabilités et n'approuve pas la migration de topologie CENTRAL. Ne pas copier ce résultat dans `product-bom.json`. La recette `d482ff84` et le préflight CENTRAL restent deux périmètres distincts. Il reste à arrêter le contrat du candidat produit, puis à produire le BOM et la provenance pour ce SHA et à obtenir le verdict indépendant de D.
