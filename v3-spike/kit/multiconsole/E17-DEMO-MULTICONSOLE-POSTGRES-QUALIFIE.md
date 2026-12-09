# E17 — conducteur multiconsole complet, preuves natives auditées

Référence LAB : RUN-BD454F1229FFBEA0, source `5a3e8c625e87ff3734d4add450c8b44c3f30d6df`.
Ce conducteur remplace E17-DEMO-GRAFANA-NATIF-QUALIFIE.md pour le montage. Ne pas mélanger les Runs.

- [Runtime 48407855919](https://github.com/alimtalbi-ata/aiops/actions/runs/48407855919) : SUCCESS.
- [Archive originale 16336856624](https://github.com/alimtalbi-ata/aiops/actions/runs/48407855919/artifacts/16336856624) : 42 membres, CRC OK, SHA-256 `c08f87f9ae99801e6bc3711dd8175e47484a8587cae0b7e8c6958bc93edd737c`.
- [Audit indépendant 48410012816](https://github.com/alimtalbi-ata/aiops/actions/runs/48410012816/artifacts/16338275432) : SUCCESS, NATIVE_PSQL_CONSOLE_CROSSCHECK_PASS, NATIVE_TARGETS_CAPTURE_CROSSCHECK_PASS, NATIVE_SNAPSHOT_CAPTURE_CROSSCHECK_PASS, NATIVE_CANVAS_CROSSCHECK_PASS.
- Comparaison : RUN-1D56EA5FC2562B4F ; incident : INC-CI-INGEST-9d3de785d969304a0a3809db78b7f29a ; 10 Evidence, 11 événements Temporal.

## Montage desktop 1920 × 1080

| Début | Source exacte | Présentation |
|---|---|---|
| 00:00 | gamma-context-1920x1080.png | Dossier LAB |
| 00:14 | temporal-history-1920x1080.png | Historique du workflow |
| 00:28 | gamma-verify-1920x1080.png | Verify RECOVERED |
| 00:43 | glpi-e17-ticket-1920x1080.png | Ticket natif #1 |
| 00:55 | grafana-retained-1920x1080.png | Collecte historique agrégée |
| 01:09 | grafana-e17-measured-1920x1080.png | 10,453 / 120,739 / 10,469 ms |
| 01:24 | prometheus-e17-targets-1920x1080.png | Six cibles UP |
| 01:38 | n8n-e17-workflow-1920x1080.png | Canvas de lecture, sans exécution supplémentaire |
| 01:51 | postgres-e17-runs.csv | Présentation du CSV natif (pas de fausse capture PostgreSQL) |

Fin 02:06. Alternative : gamma-verify-1440x900.png. Neuf PNG originaux, huit utilisés dans le montage principal. Le montage MP4 local, non publié dans GitHub, est identifié par SHA-256 `17b82cd3fe0184f249ee1a80a8a6454cb3b52a216b931b1c44bf94161213ec41`, 3 005 631 octets, sous-titres français intégrés, sans narration audio. Les originaux restent dans l'archive CI.

## Frontières et lecture du CSV

RUN-BD454F1229FFBEA0 : RESOLVED v4, 4 Evidence, Policy PASS/SIMULATE.
RUN-1D56EA5FC2562B4F : CREATED v1, 6 Evidence, Policy PASS/SIMULATE.
CSV SHA-256 `ac6da32cdc83ffccf39acacae4bf5e57bee95dc8d07fd531c01da0df2eb7edf5`.
La réduction de latence est 91,33 % ; instantané terminal et non série historique des trois phases. Aucune causalité racine établie. Ne pas cliquer Execute dans n8n. Policy SIMULATE ne vaut pas autorisation opérationnelle de production (DENY).

## Distribution distincte

[Producteur signé 48410245342](https://github.com/alimtalbi-ata/aiops/actions/runs/48410245342), source b0cc99568df55d2bbeb26403e9010f0700d33540 : actif au moment de ce document. Aucun transfert de verdict de l'archive E17 au producteur. Réception à froid et qualification fonctionnelle signée restent distinctes.
