# GAMMA LAB — single local Qwen 3.5 9B fallback

The DGX Nemotron primary and the existing circuit breaker remain unchanged. For the isolated routed GAMMA RAG, modeled and dependency reviews, opt in:

```text
AIOPS_V3_GAMMA_CONTAINER_LAB=1
AIOPS_V3_GAMMA_DGX_LAB=1
AIOPS_V3_GAMMA_DGX_FALLBACK_LAB=1
AIOPS_V3_GAMMA_DGX_LOCAL_PROFILE=qwen35-9b-shared
```

Both roles route to the exact existing llm-critic:11434/v1/chat/completions endpoint with model qwen3.5:9b. Reuse its Ollama service; do not start a second local model for this profile. Before activation verify Ollama supports the model; record the local installed model ID/digest, memory and latency, strict JSON output, and separate Analyst and Critic verdicts/receipts. No model download or installation is performed by these changes. Role-specific prompts and the Critic decision remain mandatory; no model independence is attested. One bounded local inference slot is shared; a timed-out worker retains that slot until it exits. Busy/invalid results fail closed. DGX timeout 60 s, breaker 3 consecutive failures then 60 s pause and one probe; local timeout up to 120 s per role.

The default legacy profile is preserved for existing deployments/rollback; an unknown profile fails configuration. The new shared provider is confined to the routed LAB path. Direct Enterprise provider validation is unchanged; do not stop the old local services or delete weights until the remaining paths have been inventoried and qualified. Historical routed records remain readable. Switching profiles requires a controlled LAB GAMMA restart; removing the profile restores the legacy local pair. Setting the fallback flag to zero restores configured non-routed providers (DGX-only if so configured). No production activation, L4 permission or live failover is asserted.

Validate the source with `python3 -m unittest discover -s tests -p 'test_dgx_*.py' -v` from v3-spike/vertical. Run live tests on an isolated candidate with the installed model, verify capacity, timeout, breaker, challenge/abstention, persisted receipts and rollback; then use the existing signed GAMMA delta producer (no full Enterprise rebuild).

## E36.1 LAB

The same opt-in router serves RAG, modeled alerts and archived dependencies. All three share the process breaker. A rejected response, abstention or Critic challenge ends that attempt without another model vote. E30 and E31 retain their own prompt and citation checks. The ledger separates direct, legacy fallback and shared fallback replay keys. Read by review ID to inspect a historical receipt after switching profiles. No model independence or operational authority is asserted.

From v3-spike/vertical run `python3 -B -m unittest discover -s tests -p 'test_dgx_*.py'` and `python3 -B -m unittest test_dependency_ai_review test_dependency_ai_ledger test_ai_runtime test_e35_sre_rag test_e36_ledger test_e36_model_integration`. Transport is simulated. Live provider and installed OCI validation remain separate.
