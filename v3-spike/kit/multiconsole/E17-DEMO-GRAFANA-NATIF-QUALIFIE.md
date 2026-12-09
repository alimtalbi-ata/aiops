# E17 — conducteur multiconsole avec latence physique qualifiée

Référence du parcours LAB uniquement. Ce conducteur succède à E17-DEMO-N8N-NATIVE-QUALIFIE.md ; ne pas réutiliser les PNG de l'ancien Run dans ce montage.

- [Runtime 48402990406](https://github.com/alimtalbi-ata/aiops/actions/runs/48402990406/job/148657498915) : SUCCESS, source `1abb1ffd255471be69780e46adb74c5014f89b92`.
- [Archive originale 16334896682](https://github.com/alimtalbi-ata/aiops/actions/runs/48402990406/artifacts/16334896682) : 1 445 121 octets, 38 membres, CRC OK, SHA-256 `7317344a60cba0427ece157c46665dc0dc803753790adb77d2f2ce345073717b`.
- [Audit indépendant 48404895592](https://github.com/alimtalbi-ata/aiops/actions/runs/48404895592/job/148664339545), [rapport 16336490283](https://github.com/alimtalbi-ata/aiops/actions/runs/48404895592/artifacts/16336490283) : NATIVE_SNAPSHOT_CAPTURE_CROSSCHECK_PASS, NATIVE_CANVAS_CROSSCHECK_PASS, LIVE_HISTORY_RECEIPT_CROSSCHECK_PASS.

Run `RUN-12AA6A51528E05A1`, comparaison `RUN-C073206BFD8163D2`, incident `INC-CI-INGEST-bbd2739c8f30cc688cfc6d2e413d6783`, Temporal `01a25c99-f535-7032-9a69-a677daa9a976`. 10 Evidence, 11 événements Temporal. Core RESOLVED v4, Verify RECOVERED, ticket GLPI LAB #1.

## Montage : sept séquences desktop

| Séquence | PNG original | Narration |
|---|---|---|
| 1 | gamma-context-1920x1080.png | Contexte de l'incident E17 et environnement LAB. |
| 2 | temporal-history-1920x1080.png | Exécution ordonnancée du workflow existant et historique natif. |
| 3 | gamma-verify-1920x1080.png | Verify mesure le rétablissement du composant. |
| 4 | glpi-e17-ticket-1920x1080.png | Ticket de suivi distinct de la clôture du dossier Core. |
| 5 | grafana-retained-1920x1080.png | Historique de collecte agrégé pendant l'épisode. |
| 6 | grafana-e17-measured-1920x1080.png | Les trois médianes de Verify sont collectées et affichées dans Grafana natif : 10,508 / 120,746 / 10,497 ms. |
| 7 | n8n-e17-workflow-1920x1080.png | Lecture native du dossier clôturé ; canvas, pas de résultat d'exécution dans l'éditeur. |

Alternative : gamma-verify-1440x900.png. Ne pas cliquer Execute. La réduction mesurée de 91,31 % ne démontre pas à elle seule une causalité racine. Le dashboard mesuré est un instantané terminal, pas une série historique des trois phases.

## Chaîne de preuves

- Prometheus : `named-e17-measured-prometheus.json` ; six cibles, dont v3-e17-verified-snapshot ; empreinte métriques `76c819ab28c9944622e60cf7b347c2931f9df56ad86616d63839254ed38fca24`.
- Grafana : `named-e17-measured-grafana.json` ; même empreinte métriques et mêmes médianes ; PNG SHA-256 `4b6b4115911d33240e7df4b25ee23ded3a420c3ac0a8a765e8f7cfea698a088d`.
- n8n : `named-n8n-handoff.json` et `named-n8n-capture.json` ; une lecture CLI, aucune exécution supplémentaire, empreinte SQL avant/après `801a81da71f83a8eece3f4bf5005b425d55ed96b457cf7eb3daf2029ed6b5509` ; PNG SHA-256 `4a7ede23ae916d98ad2ecb9b99d147f7764903cdc45b178e529903c562082e35`.

## Frontières

Cause racine UNKNOWN ; Learn PENDING ; décision opérationnelle DENY ; aucune autorisation de production. Les interfaces natives PostgreSQL et Prometheus ne sont pas capturées dans cette archive ; leurs données sont vérifiées par les reçus natifs. La [qualification suivante 48405129545](https://github.com/alimtalbi-ata/aiops/actions/runs/48405129545) vise la capture Prometheus. Ne remplacer cette référence qu'après validation exacte du nouveau Run.
