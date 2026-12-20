# NovaShop Redis / API — rapprochement des reçus physiques existants

## Source vérifiée

- GitHub Actions : [run 49023226462](https://github.com/alimtalbi-ata/aiops/actions/runs/49023226462), `completed/success`, SHA source `324946f097ec50954dd1ff62396ec056a86d4f1e`.
- Archive Actions : [artifact 16637143199](https://github.com/alimtalbi-ata/aiops/actions/runs/49023226462/artifacts/16637143199), nom `novashop-physical-lab-49023226462`, 3745 octets, `expired=false` au contrôle du 19 décembre 2026.
- L'API Actions publie le digest `sha256:e99cbd21b38cc375fa214a6b3e646ec7b74c44efb77fdaf5bf22c8072b07266f`. Ce digest est une **métadonnée GitHub** : le ZIP n'a pas été téléchargé ni re-haché lors de cet audit.
- [PR #1043](https://github.com/alimtalbi-ata/aiops/pull/1043) décrit Redis `1→0→1`, la persistance d'une transaction, le remplacement d'une API et la mise à l'échelle `2→3→2`. Ces détails sont **déclarés dans la PR** et ne sont pas ici revalidés par lecture du ZIP.

## Correspondance avec les incidents

| Scénario du registre | Source candidate | Verdict de rapprochement |
| --- | --- | --- |
| `NOVASHOP_REDIS_DOWN` | Run Swarm 49023226462, PR #1043 | `PHYSICAL_RECEIPT_CANDIDATE` ; identité exacte du scénario et reçus à confirmer |
| `NOVASHOP_API_LOSS` | Même run, remplacement API | `PHYSICAL_RECEIPT_CANDIDATE` ; identité exacte et mesures à confirmer |
| `NOVASHOP_HIGH_LOAD` | Même run, échelle 2→3→2 | `NOT_RECONCILED` ; la mise à l'échelle seule ne prouve pas une surcharge |

## Limites / admission

La PR #1043 précise que le workflow physique n'exécute pas la publication `--publish` vers Core/Evidence. Ne pas déduire de ce succès une chaîne complète Detect→Learn, une exécution Worker/Temporal, un Verify indépendant, une capture GAMMA portant le même Run ID, ni une qualification de l'image OCI actuellement distribuée.

**Aucun statut `PLAYABLE_VERIFIED` accordé.** Aucune modification du registre historique, du contrôle Policy ou de l'autorisation de production.

## Travail strictement nécessaire

1. Lire l'archive existante et rapprocher ses identifiants, mesures horodatées et effets aux scénarios exacts.
2. Relier la preuve physique au SHA OCI installé, au Run/Incident Core et aux éventuels reçus Worker/Temporal/Verify.
3. Vérifier une capture GAMMA du même Run et la remise à zéro ; consigner explicitement les maillons absents plutôt que rejouer toute la campagne.

Voir aussi `v3-spike/qa/NOVASHOP-RECEIPT-RECONCILIATION.md` et `v3-spike/qa/NOVASHOP-E34-S3-PHYSICAL-RECEIPT.md`.
