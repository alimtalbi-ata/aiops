# GAMMA P0.13 — Comparative qualification

Baseline: 98cc7ce9f42219f58a2dc85f283ecc180903e455; RCA workflow 52384117668 passed 16 unit tests. This is contract regression, not independent incident accuracy.

## Existing interfaces
- A: enterprise_observation_correlation.review_window: threshold dispositions.
- B: correlate_observations and enterprise_correlation.preview: topology and temporal correlation; legacy review for unsupported metrics.
- C: review_modeled_projection and dual_model_advisory.review: bounded analyst/critic candidate selection with exact citation sets.
- D: RAG augmentation: interface and corpus provenance must be verified before implementation. Do not equate C with D.

The modeled advisory only establishes threshold compatibility, not root cause. The dual-model interface does not attest model independence. Do not count agreement as causal confirmation.

## Paired evaluation
Freeze identical public inputs, topology revision, expected labels and scoring version. Keep expected labels outside all engine inputs, prompts and retrieval corpus. Use the existing 59-case catalog, SQL/HTTP/ESXi differential and six service contexts for regression; separate independent expert-labeled incidents for accuracy. Include nominal, missing, stale, contradictory, unrelated and concurrent observations. Do not count fixtures as independent incidents.

Record per case and arm: input digest, topology digest, expected and actual resource/mechanism, hypothesis vs confirmed vs unknown, cited evidence and hashes, candidate coverage, impact precision/recall, recommendation validity, unsupported claims, abstention, provider availability, model and prompt version, retrieval document versions where applicable.

Report denominators separately for eligible, attempted, completed, rejected and unavailable cases. Compare only matched cases and identical output semantics; report missing results separately. Never convert a provider outage to a correct abstention. Report detection and candidate selection separately from root-cause accuracy. No fabricated model results.

## Gates
1. Existing RCA and browser CI remain green.
2. Offline replay verifies public context and evidence binding.
3. Explicit LAB provider configuration and invocation receipts for actual model calls.
4. RAG provenance, leakage and prompt injection tests before RAG comparison.
5. Independent expert labels and paired metrics before any accuracy improvement claim.
6. LAB only, PROD DENY, L4 HOLD, CENTRAL unchanged. No merge or deployment.
