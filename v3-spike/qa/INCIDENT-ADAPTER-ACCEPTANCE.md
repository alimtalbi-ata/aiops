# Incident adapter acceptance — proposal V1

Status: proposed, not implemented or qualified. Applies to disposable LAB only.
Do not replace existing HTTP runtime contracts until B/C review.

## Common boundary

Each adapter supplies a versioned incident type, asset reference, tenant and run
identity, immutable evidence references and digests, bounded observation window,
candidate hypothesis, allowlisted action identifier and independent verification
specification. The advisory output is never an authorization. The runtime
resolves action identifiers against a trusted registry, never model-provided commands.

| Adapter | Positive signal | Candidate LAB action | Independent verify |
|---|---|---|---|
| HTTP | sustained measured latency degradation | existing bounded HTTP fixture recovery | new run, measured latency and errors |
| DNS | expected A replies followed by SERVFAIL | RESET_LAB_DNS_FIXTURE, pending runtime admission | new UDP queries, expected A answers |
| Cache | measured timeout or miss anomaly | pending approved disposable fixture action | fresh latency, hit rate and correctness |
| Broker | sustained consumer lag with valid telemetry | pending approved disposable fixture action | fresh lag and delivery correctness |

Cache and broker rows are design targets, not existing capabilities.

## Required acceptance cases per adapter

- Positive: persisted incident, real evidence, bounded real analyst and critic,
  persistent plan, trusted Policy decision, HITL when required, one Worker
  execution, independent before/after runs and Learn receipt.
- Insufficient evidence: UNKNOWN, no action.
- Critic dissent: DISPUTED, no action.
- Policy DENY: no Worker execution even with positive model agreement.
- Verify failure: NOT_RECOVERED; no blind retry.
- Replay/restart: same admission identity, no duplicate execution.
- Cross-tenant or stale evidence: rejected before admission.
- Production target: DENY; no external or host action.

## Evidence and KPI record

For each case store exact source SHA, CI run/job, installation identity, scenario
version, incident and before/after run IDs, evidence digests, model and prompt
versions, invocation counts, provider-reported tokens and latency, Policy/HITL
receipts, Worker count, Verify outcome, elapsed detection/recovery times when
measured, and artifact links. Missing measurements are null, not zero.
Distinguish synthetic unit tests, real LAB measurements and unexecuted designs.

## Ownership

B owns observation/diagnostic adapter and advisory contract. C owns trusted
admission, orchestration and execution. D independently validates evidence.
A presents the same persisted identifiers and states in desktop GAMMA.
CENTRAL approves integration scope. No new PR required for this proposal.
