# AIOPS V3 — qualification DNS readback (2026-11-29)

## Exact scope and status

- Branch: `v3-spike/qa-incident-adapter-boundary-20261129`; last code commit tested with local equivalent mocks: `ff290aa12dce2a047d3275f144d776ac81c9d1f0`.
- Product runtime / true Core/PostgreSQL / real LLM / real Temporal Worker: **NOT_RUN** in this local test.
- GitHub Actions `v3-dns-adapter-isolated-qa.yml`: **NOT_ATTESTED**. The available GitHub commit-run listing includes PR-triggered runs, not necessarily pushes; absence of returned status must not be interpreted as success or failure.
- No production actions, ports, credentials, or host changes.

## Reproduced local results

Python **3.13.5**, isolated container, no network/Worker actions.

| Suite | Result | Grounding |
|---|---:|---|
| `test_dns_gate_diagnostics` + `test_dns_gate_diagnostics_v2` | **22/22 PASS** | Local files matched GitHub blob of gate `6b9dc69ba8faf9b680250e3e52e68127c09f0681`, tests source frozen from prior branch |
| Isolated DNS adapter 14 tests + local readback-equivalent 9 tests | **23/23 PASS** | `test_dns_incident_adapter` and `test_dns_readback_local` use scoped fake Core/Graph and mock validators; NOT source-byte-identical to the GitHub real-module suite |
| `test_dns_incident_adapter_real_modules.py` | **NOT_RUN** | Requires original upstream production modules and CI/runner |
| `test_dns_incident_readback.py` on real modules | **NOT_RUN** | Requires original upstream production modules and CI/runner |
| End-to-end DNS remediation | **NOT_RUN** | No admission, Worker, Verify, persistence, real LLM positive outcome |

Commands used for local evidence:

```bash
cd /mnt/data
python -m unittest -q test_dns_gate_diagnostics test_dns_gate_diagnostics_v2
cd /mnt/data/aiops_dns_bridge
python -m unittest -q test_dns_incident_adapter test_dns_readback_local
```

These `/mnt/data` paths describe the temporary local test container, **not repository paths or CI steps**.

## Concrete correction from local reproduction

An isolated mock `candidate_for_policy` lacked `operational_decision=DENY`. The updated readback helper rightly refused to accept its incomplete handoff (two local test errors). Updated mock now mirrors the strict V1 deny-only handoff, committing `ff290aa` to `v3-spike/qa/test_dns_incident_adapter.py`; local isolated readback reproduction then passed 23/23. This is a **test-double contract correction**, not a runtime fix.

## Remaining release blockers

1. **D**: run complete source-level tests in GitHub CI, record exact SHA/job/artifacts, including real modules and negatives.
2. **C**: validate trustworthy tenant/Run scope and canonical Core/Evidence readers; implement an atomic Policy/HITL admission check. Double readback is not atomic and does not prevent an A→B→A change.
3. **B**: obtain positive DNS Analyst/Critic inference on actual E29 evidence without forcing model agreement; abstention is a valid safety result and a capability negative.
4. **C/D**: validate one-time LAB Worker, post-action independent DNS probe, RECOVERED/NOT_RECOVERED, restart/replay with no duplicate action, and a complete GAMMA desktop journey.

## Trust boundaries

Digest equality proves integrity against accidental mutation in this test, **not** source provenance, tenant authorization or durable atomicity. `candidate_for_policy` is read-only and always returns `action_authorized=false`, `operational_decision=DENY`, `worker_submission=null`. This suite cannot establish operational maturity L4.
