# AIOps V3 — Bench adapter contract (2026-12-31)

## Status and intent

This document specifies a **metadata-only, offline adapter boundary** for evaluating AIOps V3 RCA outputs against external benchmark task formats. It does not import benchmark code, telemetry, labels, models, or dependencies. It is not a benchmark result and does not qualify an RCA model.

The adapter must remain separate from Enterprise runtime, Policy, Evidence ingestion, Twin mutation, Worker execution, and LIVE authorization. Benchmark execution is offline and read-only.

## Existing AIOps surfaces to reuse

The current V3 tree already contains:
- `v3-spike/vertical/rca_preview.py`: synthetic-only hypothesis preview, `UNKNOWN` root cause by default, no causal claim, `DENY` operational decision.
- `v3-spike/vertical/measured_rca.py`: bounded hypothesis assessment over hash-verified measured lab evidence; it does not establish collector authenticity or causality.
- Existing evidence and run references should remain the provenance boundary. The adapter must not manufacture Evidence IDs or present benchmark labels as operational evidence.

The Bench layer should consume a serialized, explicitly scoped RCA result and produce evaluation records only. It must not call Policy or convert benchmark scores into authorization.

## External benchmark inventory and license boundary

### Microsoft OpenRCA

Repository inspected: [microsoft/OpenRCA](https://github.com/microsoft/OpenRCA) (the connected repository is a fork). Its README describes telemetry tasks over metrics, traces and logs; task files include `query.csv`, `record.csv` and telemetry directories. Its evaluator accepts prediction CSVs with a `prediction` field and compares them to ground-truth query/record files.

The repository code carries an MIT LICENSE. This does **not** by itself establish the redistribution rights or provenance of separately hosted telemetry data. The telemetry is downloaded from an external Google Drive location. Therefore this adapter proposal does not copy or vendor the dataset, archived predictions, or model artifacts.

### RCAEval

Repository inspected: [phamquiluan/RCAEval](https://github.com/phamquiluan/RCAEval) (the connected repository is a fork). Its README describes nine datasets and 735 failure cases, with metrics, and for some suites logs and traces. The current agent workflow exports anonymized task views and separately stores answers; predictions use JSONL records with `case_id` and ranked candidates. Its evaluator reports service- and indicator-level metrics, including AC@k and Avg@k.

The repository code has an MIT LICENSE. The README also documents separately licensed or unlicensed third-party baseline implementations. No baseline code is required or proposed for this adapter. Dataset redistribution and any third-party artifacts require their own provenance/license review; no dataset is copied here.

## Canonical adapter interface

The initial adapter is a pure file-format boundary, not a data loader or model runner.

### Input: blind task

A task record must contain:
- `schema_version`: adapter schema identifier;
- `benchmark`: `openrca` or `rcaeval`;
- `case_id`: opaque, non-label-bearing identifier;
- `task_view_ref`: path or externally managed immutable reference to the blind task;
- `candidate_scope`: optional candidate services/components/indicators supplied by the benchmark;
- `time_window`: optional UTC start/end with explicit timezone;
- `modalities`: declared subset of metrics/logs/traces/events;
- `provenance`: source repository, source commit/tag, dataset release/DOI or external URL, acquisition timestamp, license identifier/status, and content digest where available.

Ground-truth labels, answer files, fault-bearing directory names, and answer-bearing metadata must never enter the task view or model context.

### Output: prediction

A prediction record must contain:
- `schema_version`, `benchmark`, `case_id`;
- `ranks`: ordered candidate identifiers, most likely first;
- `abstained`: boolean;
- `reason_code`: bounded code such as `INSUFFICIENT_EVIDENCE`, `OUT_OF_SCOPE`, or `NO_CANDIDATE`;
- `evidence_refs`: optional references to the run's already persisted evidence, never fabricated IDs;
- `model` and `usage`: optional, measured metadata only;
- `provenance`: adapter version and task digest.

Predictions must not contain ground-truth labels, hidden answer fields, or claims of causal proof unless independently established outside this adapter. A ranking is a benchmark hypothesis, not an operational diagnosis.

### Evaluation result

The evaluator writes a separate report containing:
- benchmark and dataset release identifiers;
- task/prediction digests and adapter version;
- number of eligible, predicted, abstained, malformed, and missing cases;
- metric definitions and denominators;
- per-suite/per-fault breakdowns only when permitted by the benchmark protocol;
- explicit `NOT_RUN` / `INCOMPLETE` states where applicable.

Missing predictions must not be silently dropped. The report must distinguish a miss from an excluded/ineligible case and must record the exact evaluator version and command/configuration.

## Benchmark-specific mapping

| Source | Blind task representation | Prediction mapping | Scoring boundary |
|---|---|---|---|
| OpenRCA | Opaque case ID plus read-only references to query/telemetry task files; never expose `record.csv` or ground-truth answers | Ranked components and required occurrence/component/reason fields serialized into the benchmark's documented prediction format | Use the upstream evaluator only in an isolated offline evaluation step; validate its exact schema before use |
| RCAEval | Reuse its anonymized task-view concept and candidate lists; task files remain external and read-only | Map ranked service/indicator candidates to its JSONL `case_id` + `ranks` contract | Preserve service-level and indicator-level metrics separately; record dataset suite and evaluator version |

No common metric should be inferred across the two benchmarks: their task definitions and scoring semantics differ.

## Required safeguards

1. **No oracle leakage:** task generation and prediction execution cannot read answer files, root-cause-bearing source paths, or labels.
2. **Read-only inputs:** no dataset mutation, upload, or automatic download from the adapter.
3. **No implicit trust:** external task files and model predictions are untrusted data; validate schema, sizes, candidate membership, and duplicate IDs.
4. **No operational side effects:** no Evidence POST, Twin mutation, remediation, connector call, Policy override, or LIVE path.
5. **Explicit abstention:** preserve abstention and malformed/missing states rather than coercing them into a guessed root cause.
6. **Reproducibility:** pin source commit/release, dataset release/DOI, evaluator version, task digest, adapter version, and run configuration.
7. **License gate:** check code, dataset, model, and baseline licenses independently. A repository-level MIT license must not be treated as blanket permission for separately hosted datasets or third-party baselines.
8. **Privacy gate:** do not ingest private telemetry into public benchmark workflows; use only authorized, sanitized exports.

## Acceptance tests required before implementation is considered qualified

- Reject task records containing answer/label keys or answer-bearing file paths.
- Reject duplicate case IDs, duplicate candidate IDs, unknown ranked candidates, malformed JSONL/CSV, oversized inputs, and invalid timestamps.
- Verify deterministic task and prediction digests.
- Verify that missing predictions are counted as misses or explicitly excluded according to the benchmark's published protocol, never silently omitted.
- Verify that OpenRCA and RCAEval mappings are tested independently against small synthetic fixtures with no external dataset download.
- Verify report denominators and metric calculations against hand-computed fixtures.
- Verify no network, connector, Evidence, Twin, Policy, Worker, or LIVE calls occur in adapter tests.

## Decision

Proceed first with a **synthetic-fixture-only adapter and contract tests**. Do not vendor datasets, invoke upstream baselines, install their dependency stacks, or claim benchmark performance in this tranche. Dataset-backed evaluation is a later, separately approved qualification step after provenance, licensing, privacy, and reproducibility checks.

## Implementation conformance snapshot (2026-12-31)

The companion implementation in AIOps PR #1202 is currently a **synthetic-fixture evaluator**, not yet a native OpenRCA/RCAEval adapter. Its actual V1 schema is:

- Task: `schema_version`, `benchmark` (`openrca` or `rcaeval`), `case_id`, `candidate_ids`, `modalities`, and `provenance`; optional `task_view_ref` and `time_window`.
- Prediction: `schema_version`, `benchmark`, `case_id`, `ranks`, `abstained`, `reason_code`, and `provenance`; optional `evidence_refs`, `model`, and `usage`.
- Evaluation: generic `hit_at_k` and `mrr`, computed against a separate evaluator-supplied ground-truth mapping. Missing and abstained cases remain in the denominator.

This differs intentionally from the future benchmark-native mappings described above. In particular, the current task validator does not require `task_view_ref`, uses `candidate_ids` rather than the proposed `candidate_scope`, and does not implement OpenRCA's native prediction fields or RCAEval's AC@k/Avg@k. Therefore the current metrics are **generic synthetic-fixture metrics only** and must not be reported as OpenRCA/RCAEval benchmark results. Native adapters require separate mapping tests against the published schemas and evaluator versions.

The current anti-oracle guard rejects task/prediction keys containing tokens such as `answer`, `label`, `ground`, `truth`, `root`, `cause`, `expected`, and `target`. This is deliberately conservative and can reject otherwise legitimate metadata names containing those tokens; do not weaken it without adversarial tests and a reviewed allowlist strategy.

The current fixture implementation validates record shape and candidate membership, but it does not itself enforce dataset immutability, prove provenance authenticity, load external datasets, or establish that a task reference resolves to a permitted immutable artifact. Those remain integration gates, not capabilities demonstrated by this implementation.

## Integrated synthetic adapter hardening

The integrated V1 synthetic fixture implementation now requires non-empty `source_commit` and `license_status` fields in task provenance, plus an `adapter` identifier in prediction provenance. Provenance objects, task records and prediction records have explicit structural and byte limits. URL/path-like provenance values and task references are checked after repeated URL decoding for answer-bearing paths such as `answers/`, `labels/`, `ground_truth/` and OpenRCA `record.csv`. Optional Evidence references are bounded and deduplicated. These checks reduce accidental oracle leakage but do not authenticate the provenance source or resolve `task_view_ref` against an immutable store.

The evaluator remains a local, offline synthetic-fixture scorer. No external dataset is loaded, no upstream benchmark evaluator is invoked, and its generic Hit@k/MRR values are not OpenRCA/RCAEval benchmark results.
