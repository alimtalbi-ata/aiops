# AIOps V3 Enterprise — Incident scenario playability audit

## Scope and baseline

- Baseline: Enterprise convergence merge `7e94f530e0083b17825e700ca93b39f07db125a9`.
- Audit PR: #1106.
- Source of truth for the initial gate: `v3-spike/qa/scenario-matrix.csv`.
- The matrix currently contains 32 entries: 16 historical modeled scenarios and 16 expanded Enterprise modeled scenarios. The separate datacenter campaign contains 8 modeled scenarios; NovaShop has its own campaigns. **Neither campaign is counted as physically qualified by the 32-row matrix.**
- The matrix is a historical qualification record; newer physical campaigns must be reconciled by Run ID and independent evidence, rather than overwritten or ignored.

## Evidence classification and limitations

- `PASS_MODELED_UNIT` and `PASS_MODELED_PERSISTENCE` prove modeled behavior only, not a physical incident or remediation.
- `NOT_IMPLEMENTED_FOR_THIS_SCENARIO` and `DOCUMENTED_ONLY` cannot be advertised as playable end to end.
- Even an entry with `PHYSICAL_LAB`, `RECOVERED`, duration and source is reported as `EVIDENCE_REVIEW_REQUIRED`, **not** automatically qualified. An operator must check the actual receipt chain.
- No workflow in this PR injects incidents or grants Worker/Policy authority. No OCI rebuild is needed.

## Commands

```bash
python3 -m unittest discover -s v3-spike/qa -p 'test_audit_incident_playability.py' -v
python3 v3-spike/qa/audit_incident_playability.py
python3 v3-spike/qa/audit_incident_playability.py --strict
```

The `--strict` command intentionally exits nonzero while any scenario lacks reviewable physical evidence. Do not treat this expected exit code as a regression of the modeled campaign.

## Required acceptance evidence for EACH playable scenario

1. Scenario selectable and injection command reproducible on the installed Enterprise LAB runtime; record source commit and exact OCI image digest.
2. Measured baseline, independent failure signal, timestamp, target and fault scope.
3. Ingest/Core/Evidence IDs, Twin dependency correlation and real Analyst/Critic output (or explicit abstention).
4. Policy decision, bounded Worker/Temporal execution or explicit refusal, and immutable execution receipt.
5. Fresh independent Verify measurements, before/after KPI, incident closure and Learn/RAG receipt when eligible.
6. GAMMA desktop readback and screenshot tied to the same Run ID; rollback/reset and replay results.
7. Record GitHub Actions run/artifact URL, SHA256 and outcome. Missing evidence is `NOT_PROVEN_END_TO_END`.

## Initial backlog

- **E10 (16)**: modeled-unit-only; physical injection and closure receipts absent from the matrix.
- **Enterprise V2 (16)**: modeled-persistence-only; documented candidate actions do not establish physical remediation.
- **Datacenter V3 (8)**: modeled scenario definitions; check separate vendor/physical campaign evidence before qualification.
- **NovaShop**: physical campaign scripts exist for API, Redis, PostgreSQL, S3, n8n, GLPI and Temporal; reconcile the newer run receipts and browser replay independently. The older `novashop-lab-scenarios.md` does not claim complete E2E qualification.
- **Cross-cutting**: scenario catalog must not conflate `MODEL_GENERATED` with `MEASURED` or auto-authorize actions.

## CI / change log

- Commit `19bcf39f7997c584d5b74d7bb0cbecfda39b3958`: read-only audit tool.
- Commit `3b19adb913b25c447fd4577c3e8e58f05aa0fe95`: three focused tests.
- AIOps quality gates run [50506624328](https://github.com/alimtalbi-ata/aiops/actions/runs/50506624328): **SUCCESS**.
- V3 source POC kit static run [50506624326](https://github.com/alimtalbi-ata/aiops/actions/runs/50506624326): **IN PROGRESS at documentation creation**; update after final conclusion.
- No assertion that all incident scenarios are physically playable.

## Next steps

1. Complete PR #1106 CI and merge only after success.
2. Reconcile NovaShop physical receipts and the E34 PostgreSQL/Temporal/S3 stack with the Enterprise install, preserving source SHA and run identity.
3. Add a machine-readable per-scenario receipt manifest with evidence URLs and independent Verify result; avoid duplicate scenario execution already qualified.
4. Produce a final GAMMA demo catalog with statuses `PLAYABLE_VERIFIED`, `MODEL_ONLY`, `BLOCKED`, and `NOT_TESTED` backed by receipts.

## Post-merge evidence validation hardening (2026-12-19)

- PR #1106 was merged as commit `2cf4d97abb9f38b8bbafd1e48aa8871773fad38b` after both final workflows passed: [quality gates 50506800278](https://github.com/alimtalbi-ata/aiops/actions/runs/50506800278) and [source POC kit 50506800261](https://github.com/alimtalbi-ata/aiops/actions/runs/50506800261).
- This follow-up rejects negative, non-numeric, NaN and infinite recovery durations, placeholder evidence sources and empty/modeled evidence classes before flagging a row for independent review.
- It **does not** convert any modeled-only scenario to physically playable, infer independent Verify, or alter the 32 historical rows.
- Targeted regression command: `python3 -m unittest discover -s v3-spike/qa -p 'test_audit_incident_playability.py' -v`. CI status for this follow-up must be recorded separately; no success is claimed before its run completes.
