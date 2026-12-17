# D · Recette GAMMA et E17 · 17 décembre 2026

**HOLD L4.** Référence CENTRAL 138bb53b75fbc7a50d7a7df72713743ea9f41c6f. Le [cahier T1–T8](https://github.com/alimtalbi-ata/aiops/blob/65764295eaffd19d29ef71ec6833e032ab01ee09/v3-spike/qa/independent_20261216/TESTBOOK.md) reste applicable à ce SHA. Le présent contrôle est isolé sur le candidat de la PR #1056, parent aa864274c3414175214bed2188d727a32d145c27.

| Épreuve | Mesure indépendante | Limite |
|---|---|---|
| T1/T2 · [OCI Enterprise](https://github.com/alimtalbi-ata/aiops/actions/runs/49902671769/job/153793782532) | 52744d285ce4ae4368ada38488d78fd0f3ebec94, ZIP 17047332866 vérifié. Réception des 2 originaux et extraction, puis échec du pull du registre épinglé à l’étape 7. | Motif précis masqué par la capture stderr du sous-processus. Aucun démarrage ni navigateur validé par ce run. |
| T3/T4 · Analyse | Aucun nouveau signal client ni appel de modèle dans cette recette. | Pas de transfert du diagnostic d’une branche à l’autre. |
| T5 · [Précontrôle](https://github.com/alimtalbi-ata/aiops/actions/runs/49912705406/job/153829947739) | L’ancien test supposait un script unique. Désormais trois programmes contrôlés par Node individuellement et ensemble, deux familles Learn contrôlées dans le JSON séparé. Sept altérations rejetées localement. | Test statique, sans autorité d’exécution. |
| T5/T6 · [Navigateur E17](https://github.com/alimtalbi-ata/aiops/actions/runs/49912705406/job/153829947583) | Checkout de2f2e9839a1c7b152b28d340f9149662f13081c, archive 17052736190 vérifiée. RUN-7426F46BC2171F0C, médianes LAB en ms 10,388 → 120,485 → 10,617. L’assertion sur le libellé anglais expirait. | Mesure réelle sur cible synthétique. Manifeste Chromium INCOMPLETE. Revalider identifiant, empreintes, ouverture visible, rejet de paire étrangère et réponse tardive, uniquement en GET. |
| T7 · Reprise | Redémarrage hors périmètre de la preuve visuelle. | Restauration complète non qualifiée. |
| T8 · Traçabilité | Recouper le SHA du push avec les manifestes des workflows source et navigateur. | Le candidat ne modifie ni CENTRAL ni les images signées. |

La feuille CSS externe de #1056 exige une route serveur. La surcouche HTML seule du récepteur précédent ne suffit pas pour déployer cette branche sur l’image signée. Conserver le verrou de livraison jusqu’au contrôle OCI correspondant. Les écrans historiques ne constituent pas une preuve d’exécution en direct.
