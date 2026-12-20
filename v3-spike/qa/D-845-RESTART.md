# D · Recette #845 du 20 décembre 2026

**LAB synthétique · L4 HOLD · Production DENY**. Aucun build. Le [producteur 50549280079](https://github.com/alimtalbi-ata/aiops/actions/runs/50549280079) fournit les images de `e4e006cff5cd36828135a31c550b767aaad444d3`. La recette part du récepteur `2872aa50c70ff0f7957167e192e3c88c6e84d890`. Le SHA de la PR #1114 est distinct.

| Critère | Vérification D sur runner GitHub isolé | Limite |
|---|---|---|
| T1 | Admission signée et import à froid rootless | Refus rootful et racine configurable à qualifier |
| T2 | Identité des images, conteneurs et santé | Campagne NAS/vCenter non exécutée ici |
| T3 | Deux métriques, log et événement vers un dossier. Comparer les compteurs SQL | Données synthétiques |
| T4 | Citations, cause inconnue et refus HTTP 503 CONTEXT_UNVERIFIED / DENY sur Run absent | Aucun avis de modèle déduit |
| T5 | Sept captures Chromium HD avec chronologie et empreintes | Vérifier le Run de cette exécution |
| T6 | SIMULATE et DENY, aucun envoi Worker | Nonce et ACL intertenant à qualifier |
| T7 | Redémarrer PostgreSQL puis Evidence, Core et GAMMA. Vérifier dates de démarrage, mêmes conteneurs, santé, compteurs, dossier, quatre empreintes et refus | Contrôle PostgreSQL séparé ci-dessous |
| T8 | [Workflow](../../.github/workflows/v3-d-845-pg-restore.yml), logs UTC, XML de reprise, PNG et reçus du même SHA | Un succès de ce contrôle partiel ne donne aucun GO |

Lire `latency-845/report.json`, `d-restart.json` et `d-845.xml` ensemble. Un résultat absent reste non démontré. Les horodatages du redémarrage ne prouvent ni restauration ni rétablissement de la latence. Ne pas transférer la preuve NAS d'un autre paquet.

## T7 · Contrôle supplémentaire sur le même paquet

Le récepteur dérive de `cbc42307127be48cf0ae7f0c66b2051a6e1ddb0e`. Seul le workflow dédié à cette branche de recette lance la restauration après le parcours. La mention NOT_RUN dans d-restart.json porte sur l'étape de redémarrage seule. Lire ensuite `d-restore.xml` et `d-restore.json` liés au même Run. Une preuve absente ou incomplète ne vaut pas PASS.

Les services applicatifs sont arrêtés dans le LAB jetable avant le dump logique. Le PostgreSQL source est ensuite arrêté. Le contrôle utilise la même image par digest, un volume neuf sur le même démon rootless, sans réseau ni port publié. La sauvegarde reste en mémoire. Le test compare les colonnes, contraintes, index et empreintes des lignes des 20 tables du schéma aiops, puis le Run DEMO et les quatre preuves. Il doit refuser un mauvais digest et une seconde restauration par-dessus les données. Le conteneur et le volume temporaires sont supprimés avant PASS.

Ce contrôle ne restaure ni les rôles et privilèges globaux, ni Temporal, ni Learn. Il ne valide pas le service applicatif complet sur un hôte vierge.
