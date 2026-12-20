# C · Paiement lent #845 · Restauration et raccordement E17

**LAB synthétique · L4 HOLD · production DENY.** [Producteur signé](https://github.com/alimtalbi-ata/aiops/actions/runs/50549280079) `e4e006cff5cd36828135a31c550b767aaad444d3`. [Pin exact](../../.github/lab-pins/full-enterprise-e4e006c.json). Le [job de D](https://github.com/alimtalbi-ata/aiops/actions/runs/50603767952/job/156144363512) teste le récepteur `0962563c77c2398701dc13e82aaeb6b9dffd2a75`. Ce contrôle C ne reconstruit aucune image.

## Reproduire sur runner GitHub jetable

1. Suivre la [recette D](D-845-RESTART.md) et le [workflow de restauration](../../.github/workflows/v3-d-845-pg-restore.yml). Utiliser exclusivement le runner GitHub hébergé prévu, non root, Docker rootless, socket utilisateur et répertoire privé. Les deux ZIP et leur signature sont vérifiés avant le démarrage. Contrôler les 24 manifestes, puis la santé du profil technique et les contrôles métier. D a démarré 13 services techniques et 6 métier.
2. Le navigateur du runner utilise l’adresse de boucle locale retournée par Compose pour GAMMA 18080/tcp. Créer un dossier modélisé et lire les sept vues. La chronologie contient quatre signaux synthétiques. Le Run `RUN-42F7E6671BEAD0BF` est propre à cette exécution. Le contexte absent doit rester refusé avant et après redémarrage de PostgreSQL, Evidence, Core et GAMMA.
3. La [sonde](../kit/release-lab/d_845_restore.py) arrête les services qui écrivent, sauvegarde le schéma aiops en mémoire et arrête PostgreSQL. Restaurer uniquement dans le conteneur neuf de la recette, même digest, volume neuf, réseau désactivé. Refuser un mauvais digest et un deuxième chargement. Contrôler l’égalité des 20 tables, 110 lignes, du dossier et des quatre empreintes. Le nettoyage supprime la destination et le runner est jetable. Aucun dump n’est publié.
4. Le [ZIP D](https://github.com/alimtalbi-ata/aiops/actions/runs/50603767952/artifacts/17357391615) contient les captures avant reprise, les deux XML et les reçus distincts. Aucune preuve de remise en ligne de l’API cible, des privilèges globaux, de Temporal ou de Learn sur stockage vierge.

## Prochain test sans confusion de dossier

Exécuter hors ligne `python3 v3-spike/kit/release-lab/check_845_named_support.py 17334203676.zip 17357391615.zip` avec PyYAML et OpenSSL. Le contrôle lie les dix services du profil privé aux images importées et vérifie quatre sources du contexte de construction signé. Zéro port publié. La cible E17 existe dans le paquet. Le profil privé n’a pas été démarré.

Le dossier restauré ne contient aucune ligne dans les tables de propriété E17, des deux types de droits ni des reçus d’exécution. Ne pas lui ajouter de droits rétroactifs. La [recette de mesure existante](../../app/portal/e17_measured_episode.py) crée son propre incident à partir de la référence et de la panne, puis un Run de comparaison distinct avec le reçu Worker. Vérifier les deux identités, le même tenant, les 15 sondes HTTP et les empreintes des preuves.

C doit qualifier un profil explicitement lié à ce producteur. Le [lanceur signé existant](../kit/release-lab/named_e17_runtime_ci.py) reste épinglé à l’ancien couple ab91c2c / 48478999083. Conserver ses contrôles et la séparation de l’opérateur. Le profil requiert son IdP de LAB isolé et un droit synthétique explicite. B vérifie le lien des mesures avant/après, A présente les deux Run et D valide indépendamment. Ces étapes restent NOT_RUN. La campagne NAS/vCenter est distincte.
