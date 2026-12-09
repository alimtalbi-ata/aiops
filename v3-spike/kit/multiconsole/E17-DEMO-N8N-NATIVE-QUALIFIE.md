# E17 — conducteur multiconsole natif qualifié

Référence LAB jetable, hors production. Ne pas mélanger les captures ou reçus de différents Runs. La cause racine n'est pas établie, Learn reste PENDING, décision opérationnelle DENY.

## Preuves originales

- [Runtime 48401423920](https://github.com/alimtalbi-ata/aiops/actions/runs/48401423920/job/148651874803) : SUCCESS, source `fd8b7290ad0ffe899cf1ae8495ecaf7d000d0923`.
- [Archive 16333603090](https://github.com/alimtalbi-ata/aiops/actions/runs/48401423920/artifacts/16333603090) : 1 381 113 octets, 34 membres, CRC OK, SHA-256 `ccefb0bb9795ae389aa8f4b65918fabfe1e443ddf9c070434d3f1e14d4e76c5e`.
- [Audit indépendant 48403262773](https://github.com/alimtalbi-ata/aiops/actions/runs/48403262773/job/148658467840), [rapport 16333986846](https://github.com/alimtalbi-ata/aiops/actions/runs/48403262773/artifacts/16333986846) : NATIVE_CANVAS_CROSSCHECK_PASS ; LIVE_HISTORY_RECEIPT_CROSSCHECK_PASS ; 10 Evidence ; 11 événements Temporal. Les quatre PNG comptés dans verified_png_count concernent GAMMA/Temporal ; les trois autres sont contrôlés par leurs reçus dédiés.

Run `RUN-518B9AD2F37FF5DE`, comparaison `RUN-FA45910C0696F8C4`, incident `INC-CI-INGEST-f641ee4fb307e84e10bb44e92781acb3`, Temporal `01a25c91-f921-7a20-8793-e3540241d95e`.

## Ordre de présentation des captures originales

| Séquence | Fichier natif | Commentaire |
| --- | --- | --- |
| 1 — Contexte | gamma-context-1920x1080.png | Dossier exact, cible et contexte LAB. |
| 2 — Exécution | temporal-history-1920x1080.png | Historique du workflow, pas une nouvelle action. |
| 3 — Vérification | gamma-verify-1920x1080.png | 10,620 / 121,051 / 10,590 ms ; RECOVERED. |
| 4 — Suivi | glpi-e17-ticket-1920x1080.png | Ticket LAB, distinct du statut Core RESOLVED v4. |
| 5 — Observabilité | grafana-retained-1920x1080.png | Historique de collecte agrégé, pas une série historique de latence E17. |
| 6 — Lecture | n8n-e17-workflow-1920x1080.png | Canvas natif du workflow V3E17HANDOFF0001, deux nœuds, aucune seconde exécution. |

Alternative desktop : gamma-verify-1440x900.png. PostgreSQL et Prometheus sont attestés par les reçus natifs ; ne pas présenter leurs reçus comme des captures de leurs interfaces.

## Contrat n8n

`named-n8n-handoff.json` : une exécution CLI, une lecture de la projection. Empreinte SQL avant/après identique `1c8bd509fd49eb260663fbcc9f1e1b08d2877c53b43b5c59d74f2c2755c4e5e1`.

`named-n8n-capture.json` : canvas_only=true, execution_result_visible=false, additional_execution=false, gateway_reads_unchanged=true, canonical_unchanged=true. SHA-256 du PNG `2e05c76fd54c675d2a0103ce651f617fbfade0c16de6806cfe96ad3819f9f0f7`. Ne pas prétendre que le canvas présente le volet de résultat de l'exécution.

## Limites

Le nouveau dashboard de latence n'est pas présent dans cette archive. Sa qualification est distincte : [48402990406](https://github.com/alimtalbi-ata/aiops/actions/runs/48402990406). Ne promouvoir une nouvelle référence qu'après recette et audit correspondant au même Run. Ce conducteur ne qualifie ni remédiation n8n, ni autonomie de production, ni Learn.
