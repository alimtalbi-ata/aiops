# E17 — signed multiconsole reference

Replace the earlier development-source conductor for product demonstrations.
Exact source b0cc99568df55d2bbeb26403e9010f0700d33540, receiver 2d28cc0fca461803cdc47bb99d01a722f1ae308f, run RUN-5668CBAE75E0B727.
[Receiver 48415321660](https://github.com/alimtalbi-ata/aiops/actions/runs/48415321660) SUCCESS, [original archive 16340157939](https://github.com/alimtalbi-ata/aiops/actions/runs/48415321660/artifacts/16340157939).
Independent local audit of both original ZIPs, OpenSSL Ed25519 verification, sealed support, BOM/SBOM, 24 restored images, 10 base/target and seven companion roles, 51 members, nine PNG SHA-256 and chunk CRCs, native Core/PostgreSQL/Temporal crosscheck. See adjacent JSON audit. The original CI archive is the source of all images.

| Scene | Original evidence |
|---|---|
| GAMMA context | gamma-context-1920x1080.png |
| Temporal | temporal-history-1920x1080.png |
| GAMMA Verify | gamma-verify-1920x1080.png |
| GLPI ticket #1 | glpi-e17-ticket-1920x1080.png |
| Grafana history | grafana-retained-1920x1080.png |
| Grafana terminal measured snapshot | grafana-e17-measured-1920x1080.png |
| Prometheus six targets UP | prometheus-e17-targets-1920x1080.png |
| n8n native canvas | n8n-e17-workflow-1920x1080.png |
| PostgreSQL native CSV | postgres-e17-runs.csv |

Baseline 10.535 ms, incident 120.895 ms, recovery 10.517 ms; observed reduction 91.30%, within baseline tolerance. Comparison RUN-87237B2F15B8906A. Core RESOLVED v4, ten Evidence, eleven Temporal events, one activity attempt. GLPI one native ticket; n8n one gateway read and one CLI execution, canvas read-only, no extra execution. The measured dashboard is a terminal snapshot, not historical phase samples. The native CSV is not a GUI screenshot. No human operator browser identity qualification; fixture LAB approval only, root cause UNKNOWN, Learn PENDING, operational DENY, production_authorized=false. Keycloak external; Mattermost and remaining signed roles not exercised. No E32 verdict transfer. Previous video references a different Run and must not be presented as this one.
