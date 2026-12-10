# Convergence LAB : quatre brouillons, deux PR à suivre activement

Contrôle direct GitHub du 10/12. **Limite WIP : 3**. Cette classification ne ferme pas de PR, ne modifie aucune branche et ne transfère aucun verdict.

| File | Référence exacte | Décision |
| --- | --- | --- |
| Intégration E32 | [#1038](https://github.com/alimtalbi-ata/aiops/pull/1038), `107287a5` sur CENTRAL `d4c0baef` | Suivi actif, HOLD. Le rouge Compose et l’absence de GO indépendant sur ce SHA restent bloquants. |
| Successeur ciblé | [#1039](https://github.com/alimtalbi-ata/aiops/pull/1039), `65ddc15a` sur `107287a5` | Suivi actif, lié à #1038. Ne pas traiter ses preuves comme une recette de #1038. |
| Donneur GAMMA | [#1036](https://github.com/alimtalbi-ata/aiops/pull/1036), `15ececfc` | Référence en lecture seule : pas de train parallèle, pas de relance. |
| Donneur Verify | [#1037](https://github.com/alimtalbi-ata/aiops/pull/1037), `5c854149` | Référence en lecture seule : pas de train parallèle, pas de relance. |
| E17 navigateur privé | `b9958718`, candidat de travail sans PR | Réserver la troisième place au lot E17 dès qu'A/B livrent le raccord autorisé et que C confirme la session privée. |

## Preuve de recouvrement par les arbres exacts

- **#1036** : `operator.html` et `test_gamma_http.py` reproduits à l’octet dans #1039. Les 13 lignes de création de scénario modélisé de `http_demo.py` sont présentes textuellement dans #1038 et #1039 (le blob entier diffère). Le workflow #1039 reprend les trois filtres de branches du donneur, plus celui du successeur.
- **#1037** : les trois fichiers d’implémentation et de test Verify sont identiques à #1039. Le workflow successeur vérifie les empreintes des trois blobs puis exécute les mêmes tests normal et optimisé. Les deux YML donneurs ne sont pas repris à l’identique : l’un est propre à l’ancienne branche, l’autre modifie les déclencheurs, le choix des modèles et la relecture historique pour la branche donneuse. Garder cette différence explicite ; elle ne vaut pas qualification Worker du successeur.
- Les arbres retournés ne sont pas tronqués. Portée limitée aux chemins donneurs et aux ajouts inspectés, pas une équivalence globale des PR, ni preuve du produit signé actuel.

| Donneur | Chemin | Blob donneur | Blob #1038 | Blob #1039 |
| --- | --- | --- | --- | --- |
| #1036 | `.github/workflows/v3-gamma-http.yml` | `a73f3b374cdf5137bde3fbba1a0bc5e15bdad54f` | `5c1d1443ea5926a2d0fc1d5066e6c1c8c38afaf9` | `85e6e7fdaa7d534b95cdaebaa49d768dce6e0e7d` |
| #1036 | `v3-spike/vertical/http_demo.py` | `9cde90db052b45294741af7bf89d88ee18fdb04b` | `0366243866dfe2750a2b669a3e330d3d85081297` | `0366243866dfe2750a2b669a3e330d3d85081297` |
| #1036 | `v3-spike/vertical/operator.html` | `4d25c54a4c56f43517acdeda95d3d9fbf876df08` | `4c66d02f6ee8f6605cd06d8830bc531d2b8fcafa` | `4d25c54a4c56f43517acdeda95d3d9fbf876df08` |
| #1036 | `v3-spike/vertical/test_gamma_http.py` | `d602e57f2700434baa563873c7b2b55f4568ad5d` | `ebda48641294a060246c12b3e66de809983cd626` | `d602e57f2700434baa563873c7b2b55f4568ad5d` |
| #1037 | `.github/workflows/v3-e32-local-verify-monotonic.yml` | `da41d4bdc7cfa46ee1ef33dd95eccf1dd0d1ed7a` | absent | absent |
| #1037 | `.github/workflows/v3-e32-product-worker.yml` | `5a36f6eaa080dc0b5b6c41faaef4d35efb76b143` | `5326086829101c5bfc10fbed1e0a86df852c6d20` | `5326086829101c5bfc10fbed1e0a86df852c6d20` |
| #1037 | `v3-spike/vertical/dependency_admission_journal.py` | `060dfd8d50e1b893142374217bf4539952a8269a` | `1a0755a0571746208ddea9dd94d624306a1dff52` | `060dfd8d50e1b893142374217bf4539952a8269a` |
| #1037 | `v3-spike/vertical/recovery_verify.py` | `28e5960617a80c035fc406c88ad26f1f9215d0d0` | `29002cebddf1f5b24213c6294faaf0731560385a` | `28e5960617a80c035fc406c88ad26f1f9215d0d0` |
| #1037 | `v3-spike/vertical/test_dependency_policy_preflight.py` | `91c927ec5d6096b15dfd587f12c33f85cdef16e5` | `bbabe982fc791e8f02358a5b2bfd41222374a24b` | `91c927ec5d6096b15dfd587f12c33f85cdef16e5` |

**Reprise** : C/CENTRAL ne réactivent un donneur que si un delta absent est requis par le candidat exact ; D atteste ce candidat indépendamment. Aucun relancement historique, fermeture de PR, fusion ou déploiement par ce relais.
