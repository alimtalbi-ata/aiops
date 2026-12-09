# E17 demo / signed distribution — immutable image crosswalk

Comparison of actual archives:
- Demo: [16336856624](https://github.com/alimtalbi-ata/aiops/actions/runs/48407855919/artifacts/16336856624), source 5a3e8c625e87ff3734d4add450c8b44c3f30d6df, RUN-BD454F1229FFBEA0, ZIP SHA256 c08f87f9ae99801e6bc3711dd8175e47484a8587cae0b7e8c6958bc93edd737c.
- Signed producer: [16339375232](https://github.com/alimtalbi-ata/aiops/actions/runs/48410245342/artifacts/16339375232), source b0cc99568df55d2bbeb26403e9010f0700d33540, ZIP SHA256 96e4dffcbeb7424879b2f52b99fbae3e352513603a2b0618746bd02c5055e94b.
- Both original ZIP digests recomputed before comparison.

## Direct comparison, not a runtime test

| Role | Manifest digest identical | Engine identity identical | Config digest identical |
|---|---|---|---|
| core | No | No | No |
| e17-target | No | No | No |
| evidence | No | No | No |
| gamma | No | No | No |
| policy | No | No | No |
| postgres | Yes | Yes | Yes |
| temporal | Yes | Yes | Yes |
| temporal-postgres | Yes | Yes | Yes |
| twin | No | No | No |
| worker | No | No | No |
| glpi | No | Not reported | Not reported |
| glpi-db | No | Not reported | Not reported |
| grafana | No | No | Not reported |
| prometheus | No | No | Not reported |
| n8n | No | No | Not reported |
| temporal-ui | No | Not reported | Not reported |
| enterprise-browser | Not reported | No | Not reported |

The first ten rows compare source and signed BOM entries. Seven companion rows compare available native receipts against the corresponding signed BOM role; external registry digest mismatch is not by itself proof of a change in executable contents (mirroring can change manifest representation). Do not silently substitute a matching tag for an immutable identity.

Counts: 17 roles compared; 3/16 manifest coordinates equal, 3/14 engine coordinates equal, 3/10 config coordinates equal. Seven signed roles lack a corresponding identity in the exact demonstration: alertmanager, capacity-client, enterprise-owner, mattermost, mattermost-callback, mattermost-db, n8n-intake. This is a crosswalk only, not a new verdict.

## Acceptance and coordination

CENTRAL: keep the exact [receiver 48412494031](https://github.com/alimtalbi-ata/aiops/actions/runs/48412494031) as the current critical path; no rebuild unless a precise failure requires it.
C: own the installed named E17 scope from restored images; no transfer of the earlier runtime PASS.
D: independently inspect actual receiver receipts and compare signature, BOM, daemon and Run. Do not start a parallel cold restore.
B: after the installed E17 result, select only a necessary functional companion integration on signed images, using the existing native adapters. Keep Keycloak external dependency and console identity differences explicit.
A: maintain the already-audited demo conductor; identify it as a different source from signed distribution. Do not present old screenshots as evidence of new installed image identities.

No production authorization, no fully offline installation claim, no claim of signed companion runtime qualification. This document does not modify scheduled-task settings.
