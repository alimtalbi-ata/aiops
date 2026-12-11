# Remettre en état le récepteur OCI V2 depuis une copie conservée

Périmètre : récepteur LAB neuf, hors ligne pour la préparation. Aucun conteneur lancé par la commande ci-dessous ; ce n’est ni une qualification produit ni un changement du kit signé.

1. Récupérer le ZIP de support intact et les deux parties de l’archive des images depuis le stockage autorisé. Vérifier `SHA256SUMS.txt` à la réception. Réassembler les parties dans l'ordre 1 puis 2, sans extraction ni recompression.
2. Préparer deux répertoires absolus distincts, privés (`chmod 700`). Dans le premier, nommer les deux ZIP originaux `v3-full-enterprise-release-signed-producer.zip` et `v3-full-enterprise-release-oci-content.zip`. Le second doit être neuf et ne rien contenir de déployé.
3. Depuis le dépôt de recette, exécuter :

```sh
python3 v3-spike/kit/release-lab/stage_gamma_v2_retained.py \
  .github/lab-pins/gamma-status-v2-8fd050c6.json \
  /chemin/prive/originaux /chemin/prive/recepteur --authorized-lab
```

Le contrôle recalcule les tailles et SHA-256 des ZIP, refuse un autre producteur, puis vérifie la signature de support et la nomenclature signée, la fermeture des 24 SBOM et l’empreinte du TAR extrait. Il ne consulte pas GitHub Actions et ne transforme pas l'échéance d'un artefact en nouvelle preuve : seules les empreintes déjà revues sont acceptées. L'état `SIGNED_RECEIVER_STAGED_WITHOUT_DOCKER` indique que la préparation a réussi ; restauration Docker et qualification restent des étapes séparées.
