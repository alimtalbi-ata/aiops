# B · Paiement #845 et recevabilité des preuves Learn · 20 décembre 2026

**L4 HOLD · production DENY.** Le [contrôle](verify_845_learn_scope.py) relit quatre archives épinglées hors ligne. Il ne soumet aucune décision et n'exécute aucun modèle. Le positif, le contrôle sans preuve et les numéros à transmettre à A/C/D restent ceux du [paiement mesuré](B-845-MEASURED.md).

| Archive GitHub | Observation bornée |
|---|---|
| [17358182218](https://github.com/alimtalbi-ata/aiops/actions/runs/50606241605/artifacts/17358182218) | Paiement synthétique sur Enterprise `e4e006c`, dossier `RUN-E00A26B303A9E72E` et comparaison `RUN-5946D1D90A4B532C`. Mesures HTTP 10,578 → 120,953 → 10,702 ms. La relecture sans preuve reste UNKNOWN / DENY à règles. |
| [17346567410](https://github.com/alimtalbi-ata/aiops/actions/runs/50578186834/artifacts/17346567410) | Même produit. vCenter, deux appels validés, SELECT_CANDIDATE et CHALLENGE_CANDIDATE. Le [contrôle avant préparation](https://github.com/alimtalbi-ata/aiops/blob/3d06ba2e2276a5c30fa73ee3cc1aeb6f1215396d/v3-spike/qa/enterprise_proxy_product_worker_campaign.py#L193-L207) refuse le désaccord. Le résumé ne donne ni motif du Critic ni reçu d'escalade. NAS atteint HISTORICAL. |
| [17371613760](https://github.com/alimtalbi-ata/aiops/actions/runs/50640330916/artifacts/17371613760) | Même produit, récepteur `94651868`, six consoles sur `RUN-636A6156A9694FCB` et comparaison `RUN-B635AD8C9FB0D5F6`. Identités distinctes du paiement, Learn non qualifié. |
| [17377569396](https://github.com/alimtalbi-ata/aiops/actions/runs/50654416811/artifacts/17377569396) | CI source `2c1eccced86a98290c2aeac2715367a85838b5ee`, job 156302961996, cibles Capacity synthétiques, modèles réels. Trois références conservées après redémarrage, trois contestations escaladées et trois récurrences consultatives. Ce contrôle diffère du [producteur OCI du même SHA](https://github.com/alimtalbi-ata/aiops/actions/runs/50654416833). |

Les trois cas négatifs source réutilisent chacun une référence Learn du même type. Analyst la juge applicable et Critic non applicable. La relecture vérifie le désaccord, zéro tentative et zéro soumission au Worker. Pour les trois récurrences, les deux rôles jugent la référence applicable, également sans déclenchement. Ce contraste n'explique pas le refus vCenter.

Pour reproduire, placer les ZIP originaux dans un répertoire sous les noms numériques ci-dessus suivis de `.zip`. Exécuter depuis la racine du dépôt les commandes suivantes.

```sh
python3 v3-spike/qa/check_payment_845_negative.py DOSSIER/17358182218.zip -v
python3 v3-spike/qa/check_845_learn_scope.py DOSSIER -v
python3 -O v3-spike/qa/verify_845_learn_scope.py DOSSIER
```

La prochaine recette du paiement doit conserver les avis et les citations liés au Run initial, le refus ou l'escalade sans Worker en cas de désaccord et la référence Learn relue après redémarrage sur le même dossier en cas de succès. Les essais historiques E34 NovaShop et les trois références Capacity restent séparés.
