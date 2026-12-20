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
| T7 | Redémarrer PostgreSQL puis Evidence, Core et GAMMA. Vérifier dates de démarrage, mêmes conteneurs, santé, compteurs, dossier, quatre empreintes et refus | Restauration vierge non exécutée |
| T8 | [Workflow](../../.github/workflows/v3-d-845-restart.yml), logs UTC, XML de reprise, PNG et reçus du même SHA | Un succès de ce contrôle partiel ne donne aucun GO |

Lire `latency-845/report.json`, `d-restart.json` et `d-845.xml` ensemble. Un résultat absent reste non démontré. Les horodatages du redémarrage ne prouvent ni restauration ni rétablissement de la latence. Ne pas transférer la preuve NAS d'un autre paquet.
