# NovaShop — evidence-to-playability reconciliation (2026-12-19)

## Purpose and immutable baseline

This is a **read-only evidence inventory**, not an incident execution, new qualification, or change in action authority. Baseline: Enterprise merge `de4a57e6a3a5c5a018b8ea420eea2b171dd70fa4` (PR #1108). PR #1108 CI: [quality gates 50508436126](https://github.com/alimtalbi-ata/aiops/actions/runs/50508436126) SUCCESS; [source kit 50508436207](https://github.com/alimtalbi-ata/aiops/actions/runs/50508436207) SUCCESS. These validate the PR and kit workflow, **not each NovaShop incident**.

## Catalog to evidence mapping (no inferred pass)

| Scenario | Existing entry point / candidate evidence | Evidence status for complete end-to-end playability |
| --- | --- | --- |
| NOVASHOP_API_LOSS | `v3-spike/vertical/novashop_lab.py`; `v3-spike/qa/novashop_swarm_campaign.py` | NOT YET RECONCILED |
| NOVASHOP_LATENCY | `v3-spike/vertical/novashop_lab.py`; `v3-spike/qa/novashop_native_campaign.py` | NOT YET RECONCILED |
| NOVASHOP_HTTP_5XX | `v3-spike/vertical/novashop_lab.py`; `v3-spike/qa/novashop_native_campaign.py` | NOT YET RECONCILED |
| NOVASHOP_HIGH_LOAD | `v3-spike/vertical/novashop_lab.py`; `v3-spike/qa/novashop_swarm_campaign.py` | NOT YET RECONCILED |
| NOVASHOP_REDIS_DOWN | `v3-spike/qa/novashop_redis_campaign.py`; `v3-spike/qa/novashop_redis_recovery.py` | NOT YET RECONCILED |
| NOVASHOP_POSTGRES_DOWN | `v3-spike/qa/novashop_temporal_campaign.py` (hosted QA Temporal history only); **no physical PostgreSQL fault injector verified in these pointers**. `novashop_e34_physical.py` is an S3 fault, not PostgreSQL. | NOT YET RECONCILED |
| NOVASHOP_GATEWAY_DOWN | `v3-spike/qa/novashop_native_campaign.py`; `v3-spike/qa/novashop_n8n_campaign.py` | NOT YET RECONCILED |
| NOVASHOP_S3_DOWN | `v3-spike/qa/novashop_s3_campaign.py`; `v3-spike/qa/novashop_s3_verify.py` | NOT YET RECONCILED |
| NOVASHOP_S3_LATENCY | `v3-spike/qa/novashop_s3_latency_campaign.py` (source confirms 800 ms proxy injection, observed media latency >=650 ms, S3 healthy and rollback; original Actions receipt not yet matched) | SOURCE_PATH_VERIFIED / PHYSICAL_RECEIPT_NOT_RECONCILED |
| NOVASHOP_S3_MEDIA_MISSING | `v3-spike/qa/novashop_s3_campaign.py`; `v3-spike/qa/novashop_s3_verify_evidence.py` | NOT YET RECONCILED |

The paths are **candidate investigation pointers**, not proof that each script injects, repairs, or verifies the named fault. A script's existence, a successful generic CI run, or a modeled result is insufficient for `PLAYABLE_VERIFIED`.

## Physical receipt review contract

For each scenario, fill the following fields from **one reproducible installed LAB run** (or an explicitly linked original/comparison pair): `scenario_id`, source commit, installed OCI digest, exact GitHub Actions run/artifact URL, artifact SHA256, incident/run/admission/review/target IDs, baseline and failure measurements with timestamps, Core/Evidence/Twin references, Analyst/Critic result or abstention, Policy decision, Worker/Temporal actual execution or refusal, independent Verify measurements, closure outcome, GAMMA desktop screenshot with same Run ID, reset/replay, and Learn/RAG receipt if eligible.

Never synthesize missing IDs, durations, screenshots or hashes. Keep independent Verify separate from synthetic comparison events. In particular `novashop_s3_verify_evidence.py` explicitly calls its published record a **comparison, not a new live fault**, with `action_authorized=False` and `learn_eligible=False`. `enterprise_receipt_links.py` is a **proxy fixture consistency gate**, requires `executed_on_host=False`, and does not attest physical remediation.

## Reconciliation decision

- **Verified here:** PR #1108 quality and kit CI SUCCESS; source catalog contains ten NovaShop scenario IDs and candidate campaign code.
- **Not established here:** any of those ten scenarios has a complete, independently linked physical Detect→Verify→Learn receipt chain. Status is **NOT YET RECONCILED**, not an assertion that physical campaigns never ran.
- **Next bounded step:** inspect existing physical campaign artifacts and run receipts first, populate a per-scenario evidence manifest only with verified exact IDs/hashes/links, then promote individual scenarios to `PLAYABLE_VERIFIED` after independent readback. Do not rerun an already qualified campaign or mutate `scenario-matrix.csv` merely to make a dashboard green.

Related baseline: [incident playability audit](INCIDENT-PLAYABILITY-AUDIT.md), [NovaShop LAB scenarios](novashop-lab-scenarios.md). This inventory does not grant production authorization.

## Source audit correction (2026-12-19)

- `novashop_e34_physical.py`: `scale(sid,0)` acts on `checked_service()` imported from the S3 campaign; `wait_state("NOVASHOP_S3_DOWN",True)` confirms the fault; `collect("NOVASHOP_POSTGRES_DOWN")` is only a context check. Its `finally` scales the S3 service back to 1, and its own header explicitly disclaims product Worker effect. Do **not** count this script as a PostgreSQL outage campaign.
- `novashop_temporal_campaign.py` explicitly identifies its history as hosted QA, with `product_worker_executed=False`. It is not proof of a physical PostgreSQL outage or product Worker remediation.
- `novashop_s3_latency_campaign.py`: checks API and proxy identities, redirects `S3_ENDPOINT` from direct to delayed, observes `NOVASHOP_S3_LATENCY=True` while `NOVASHOP_S3_DOWN=False`, verifies all three media latencies >=650 ms and stable SHA256, then restores the direct endpoint and rechecks media and order replay. Its output explicitly records `aiops_worker_executed=False` and `aiops_verify_attested=False`.
- **Decision:** code path exists for S3 latency, but no original workflow run, artifact bytes, installed OCI digest, or same-run GAMMA/Worker/Verify evidence was verified in this source-only audit. PostgreSQL physical campaign remains unverified. No scenario promoted to `PLAYABLE_VERIFIED`.
