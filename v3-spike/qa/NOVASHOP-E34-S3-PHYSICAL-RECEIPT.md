# NovaShop E34 S3 — physical receipt traceability (2026-12-19)

## Verified GitHub observations

- Existing [PR #1060](https://github.com/alimtalbi-ata/aiops/pull/1060) is **open, not merged**. Its description reports a LAB E34 physical NovaShop S3 run, not independent causality qualification.
- [GitHub Actions run 50042682782](https://github.com/alimtalbi-ata/aiops/actions/runs/50042682782) is **completed / SUCCESS** at source commit `c560e1410f466e4c17df62dd28693c5d0cea7c6b` (confirmed via Actions API).
- [Artifact 17110502223](https://github.com/alimtalbi-ata/aiops/actions/runs/50042682782/artifacts/17110502223), `novashop-e34-closure-learn-50042682782`, is listed as **not expired**, 22,926 bytes (confirmed via Actions API). Its payload was **not independently downloaded and rehashed in this audit**.
- PR #1060 reports artifact SHA256 `425103025ed30f3b69e54e06f3f02ff0e43706ce331534e50bafc62a73a1de8f`, receipt `RUN-4D25F55E0F06F27E`, S3 replicas 0→1 without operator restore, five passing Verify checks, linked Learn/Core/PostgreSQL evidence, two real model calls and a +10.473-second measurement. These are **PR-author-reported facts**, not independently replayed or inspected artifact contents here.
- The PR explicitly says `causality_established=false` and `production_authorized=false`; independent causal review is still required.

## Scenario mapping and gate

This receipt is a **candidate** for the `NOVASHOP_S3_DOWN` family. Exact incident ID in the downloaded artifact, installed OCI digest, independent causality, screenshot linkage and reset/replay have **not** been established in this audit. Do not equate the E34 S3-replica restoration with a verified run of `NOVASHOP_S3_DOWN` without inspecting the receipt payload and confirming the injected failure.

**Status: PHYSICAL_RECEIPT_CANDIDATE — NOT PLAYABLE_VERIFIED.** No production admission or Policy/Worker permission changes.

## Minimal next review

1. Download the existing artifact, verify SHA256 against the PR-reported hash, and inspect its run/incident identifiers and independent Verify evidence.
2. Check exact scenario fault injection, OCI digest, GAMMA screenshot identity, baseline/failure/after timestamps, reset and replay against the [receipt contract](NOVASHOP-RECEIPT-RECONCILIATION.md).
3. Establish or explicitly reject independent causal attribution; only then consider a per-scenario qualification. Do **not** rerun a qualified physical campaign or alter the historical scenario matrix to force a green result.

Source evidence: [PR #1060](https://github.com/alimtalbi-ata/aiops/pull/1060), [Actions run](https://github.com/alimtalbi-ata/aiops/actions/runs/50042682782), [artifact](https://github.com/alimtalbi-ata/aiops/actions/runs/50042682782/artifacts/17110502223).

## Independent original ZIP content readback (2026-12-19)

Unlike the earlier metadata-only inventory, this review downloaded original [artifact 17110502223](https://github.com/alimtalbi-ata/aiops/actions/runs/50042682782/artifacts/17110502223) from [successful run 50042682782](https://github.com/alimtalbi-ata/aiops/actions/runs/50042682782) and independently SHA-256 hashed its **22,926 ZIP bytes**. Result: `425103025ed30f3b69e54e06f3f02ff0e43706ce331534e50bafc62a73a1de8f`, matching both GitHub artifact API digest and PR #1060. The archive members are `e34.json`, `e34.sqlite3`, `import-receipt.json`, `model-a.log`, `model-c.log`, `services.txt`, `tasks.txt`, `sha.txt`. This verifies archive integrity, not the independence of the causal verdict.

Read directly from original `e34.json` (source SHA `c560e1410f466e4c17df62dd28693c5d0cea7c6b`):

| Receipt field | Exact observed value / scope |
| --- | --- |
| Campaign classification | `NOVASHOP_E34_PHYSICAL_WORKER_LAB`; `result=PASS` |
| Physical fault | `NOVASHOP_S3_DOWN` (not PostgreSQL Down or S3 Latency) |
| Run / Temporal workflow | `RUN-4D25F55E0F06F27E` |
| Incident | `INC-CI-INGEST-4f370104d52a08875220ca7cfa1cb3b4` |
| Admission | `LAB-c0c2efccb22645889613734322e421c4` |
| Worker submission | `V3_NOVASHOP_S3_WORKER_SUBMITTED`, `executor=temporal` |
| Campaign Worker flag | `aiops_worker_executed=true` |
| Private Verify | `status=RECOVERED`; five checks true; `private_verify_attested=true` |
| Generic AIOps Verify flag | `aiops_verify_attested=false` — **not interchangeable with private Verify** |
| Core / PostgreSQL run readback | `RESOLVED` / `RESOLVED` (Core persistence, **not** PostgreSQL outage) |
| Temporal history SHA | `e47384d47fc68a75e496b75d48947f4613eb7e7186c571f3342a6cc531bb20cf` |
| Private effect SHA | `76665d9f3122f7fe89afa7addf6d69709486abaae0bf4e2bfd629d5c5de18b52` |
| Private Verify SHA | `6f61a63dd76bd424ea47071b2e055fccd12c8b1673346b632bb6e9af9f1b2b88` |
| Learn / causality | `learn_eligible=false`, `causality_established=false` |
| Production | `production_authorized=false` |

The original `e34.json` contains same-run links among the Worker submission, Temporal history, private effect, private Verify and terminal Core reconciliation. The terminal reconciliation repeats the history/effect/Verify hashes above. **This is stronger than the previous PR-author narrative:** the original ZIP and its internal receipts were actually inspected. The archive has **no GAMMA screenshot member**, and the retained Learn reference explicitly does **not** establish independent causality. Its private effect receipt retains `worker_action_verified=false`, while the campaign-level Worker flag is true: preserve both scopes rather than flattening them.

**Updated verdict:** `NOVASHOP_S3_DOWN` has an independently hashed historical physical campaign artifact and internally cross-linked Worker/Temporal/Core/private Verify receipts. **Do not yet label `PLAYABLE_VERIFIED`**: independently establish causal attribution, match installed GAMMA screenshot to the exact Run, and close remaining end-to-end admission checks. No new fault replay or authority change was performed.
