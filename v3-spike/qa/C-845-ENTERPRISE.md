# C · Enterprise e4e006c · LAB jetable uniquement

**Production DENY · L4 HOLD.** Les deux recettes partagent les mêmes images. Chacune dispose de son propre démon et de son propre dossier de preuves.

## Reproduire sur GitHub Actions

1. Vérifier [le producteur 50549280079](https://github.com/alimtalbi-ata/aiops/actions/runs/50549280079), tentative 1 du SHA `e4e006cff5cd36828135a31c550b767aaad444d3`. Recalculer le [pin](../../.github/lab-pins/full-enterprise-e4e006c.json) depuis les métadonnées des deux ZIP et le manifeste signé. Comparer la clé publique au pin de confiance. Refuser toute divergence, archive expirée ou substitution de paquet.
2. Utiliser uniquement le [workflow C](../../.github/workflows/v3-c-845-unified-two.yml) sur la branche isolée `qa/v3-c-e4e006c-unified-two-20261220` et son premier push de recette. Ne pas relancer si une réception est active. Aucun build, hôte existant, service externe client ou profil de production. Les références du registre local sont vérifiées par digest. BOM `sha256:9ec41497f75002481cbc22dd99b2810cdfbf572fd25320cf1ce008bfdcf37b6c`.
3. Le runner Ubuntu 24.04 GitHub hébergé utilise un compte non root, la racine privée `/tmp/aiops-v3-rootless-ci` et le socket `unix:///run/user/$(id -u)/docker.sock`. Le précontrôle impose un démon rootless différent du producteur, sans conteneur ni volume avant campagne. Contrôler les 24 manifestes, puis la santé Compose. Ne pas confondre import, santé et qualification métier.
4. Le profil signé `unified-two` vise les cibles synthétiques NAS et vCenter. Le navigateur interne consulte GAMMA en lecture seule. La console du runner est bornée à `127.0.0.1:18080`. Aucun tunnel ni accès distant. Vérifier `appliance-campaign-status.json`, les huit rapports et 24 captures attendues. Sur refus, lire `campaign-failure/summary.json` et les statuts par rôle. Ne pas changer les verdicts ni rejouer pour obtenir un accord.
5. Le script signé gère le cycle arrêt/reprise de la campagne et le nettoyage du LAB. Le reset complet consiste à abandonner le runner jetable. Aucun volume existant n'est réutilisé. Un redémarrage ne prouve pas une restauration de sauvegarde en environnement vierge.

## Parcours distinct de paiement lent

[Recette D sur le même produit](https://github.com/alimtalbi-ata/aiops/actions/runs/50577120353/job/156061896408), récepteur `cbc42307127be48cf0ae7f0c66b2051a6e1ddb0e`. Le navigateur ouvre l'adresse locale renvoyée par Compose pour le service gamma sur 18080/tcp. Les 13 services techniques et 6 métier ont démarré. D a vérifié la chronologie, les quatre preuves et le refus sans contexte avant et après redémarrage de PostgreSQL, Evidence, Core et GAMMA. Ce dossier reste en simulation. La campagne NAS/vCenter ne lui fournit ni intervention ni preuve Learn.

Le verdict indépendant D sur la nouvelle réception et l'intégration CENTRAL restent requis. Ne pas transposer les résultats des anciennes PR à ce candidat.
