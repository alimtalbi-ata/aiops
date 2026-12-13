# NovaShop E34 — préparation de la clôture dans le kit AIOps signé

Le [co-démarrage vérifié](https://github.com/alimtalbi-ata/aiops/actions/runs/49107397756/job/151059053206) a utilisé les images AIOps signées de `4535904b5c6ae58cb35aa5de2c30f34f0970b873`. Ce SHA ne possède pas les trois modules de clôture E34. Le [PASS Verify → Learn → clôture](https://github.com/alimtalbi-ata/aiops/actions/runs/49105426144/job/151052838147) utilisait NovaShop signé mais les services AIOps issus du code source de la recette. Ce ne sont pas les mêmes preuves.

Ce delta prépare le contexte de l’image Core : les trois blobs privés ci-dessous proviennent sans modification de `e80d1f4a6687eb8c395e1e724f41c1ca55be7ddc`. Le Dockerfile Core copie déjà `core` et `shared`. Le Dockerfile, le point d'entrée Core, le contrat de transition et le Compose canonique sont identiques au donneur ; aucune route ou autorité nouvelle n'est activée par ce delta. Policy diffère entre ces arbres et n'est pas transplanté en bloc.

- `app/core/v3_novashop_s3_reconcile.py` : `d4a0a525594eeb2c96de67c3e3ee6dd576fe8439`
- `app/shared/novashop_s3_closure.py` : `8417245ca0c6094e212ad4f7ab32dc83a474b1bd`
- `app/shared/novashop_s3_contract.py` : `092c66669f7f924173af418d08aa853a8686c8d8`

**Raccord restant (B/C)** : adapter le pont privé de la recette au propriétaire interne de la même installation signée. Remplacer l'amorçage QA du Core source par les lectures natives de Core, Evidence et Temporal, le reçu lié à la cible et une preuve d'identité PostgreSQL. Appeler la transaction seulement après relecture du même Run et de sa version. Aucun endpoint public, payload/ZIP d'une campagne précédente, ordre de remédiation, ou socket Docker dans Core. D vérifiera le contenu du futur artefact Core puis la preuve installée, indépendamment.

Ne pas relancer le co-démarrage ou la campagne Verify/Learn historiques. Pour la prochaine recette, limiter la première étape nouvelle à la présence des trois modules dans le nouveau digest Core et à la validation du pont privé **sans écriture** ; le parcours complet n'a de sens qu'après ce raccord. Ici : source préparée, pas de nouveau build ni de nouveau kit, aucune qualification transférée. Enterprise HOLD.
