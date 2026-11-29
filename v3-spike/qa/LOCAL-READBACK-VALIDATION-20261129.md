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

## E29_V2 DNS Analyst/Critic prompt experiment — subsequent isolated lot

- Candidate product patch `v3-spike/vertical/dual_model_advisory.py`, commit `90925eb915cdbddfbd648a65a0b41852da6cf203` on this branch. E29_V1 remains the result from run 46301848198; E29_V2 is **NOT RELEASED / NOT QUALIFIED**.
- Regression tests `v3-spike/qa/test_dns_e29v2_prompt.py` commit `df0f7299100fde2fe4792305a667fdfb8774e277`: nine unit tests for role-specific prompts, strict model response JSON, distinct analyst/critic roles, abstention, dissent, invalid references, bounded mock transport, and non-DNS prompt unchanged.
- Exact-SHA workflow scope amended by `25845a5923b2722e0d110b40ec178204aa770f1e` to include prompt source and tests; **CI NOT ATTESTED** (GitHub combined statuses returned no entries).
- Local syntax/surface check (not complete module test): reproduced the role-specific prompt expression under Python; both Analyst and Critic strings built successfully and retained ABSTAIN, independent Critic and no-execution boundary.
- Real previous E28 receipt source: run `46301848198`, artifact `15326293709`, source SHA `c28d5ce6d909144a832e528bc4ada01e9ef44825`. DNS measurements: nominal failure 0%, incident SERVFAIL 100%; Analyst `qwen2.5:0.5b-instruct` reported `ABSTAIN`, 203 total tokens, 2295.734ms, Critic not invoked, Worker=0, controller restoration=0. This is safe abstention but **not** positive AI DNS capability.
- E29_V2 reframes evidence selection as *observational consistency*, explicitly not cause, remediation or authorization; no relaxation of schema validation, no retry/fallback, and ABSTAIN remains valid. It **must not** be promoted without independent positive/negative measurements with the real two models and exact Evidence bindings.
- **B**: run bounded, pinned-model A/B E29_V1 vs V2 positive and negative DNS cases with exact tokens/latency/citations; do not programmatically force selection.
- **D**: verify no regression to abstention, disagreement, corrupt evidence or invalid JSON and report exact GA SHA/CI run.
- **C**: integrate only via approved candidate, and do not infer Worker or Verify qualification from a prompt-only gate.
