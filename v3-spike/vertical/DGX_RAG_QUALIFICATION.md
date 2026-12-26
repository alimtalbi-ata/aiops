# NVIDIA DGX RAG qualification — 2026-12-26

Operator-reported execution on srv-unu-07 at source commit 8eed6ccbe35554d4c65994048db77283f8f3c1d0, using poc_dgx_rag.py. Not independently reproduced by CI.

Model: nvidia/NVIDIA-Nemotron-3.5-Super-VL-120B-A12B-NVFP4.
Pinned DGX HTTP endpoint is the runtime default absent an explicit configuration file.
CI override with distinct loopback models remains supported.

| Role | Status | Latency ms | Prompt tokens | Completion tokens | Total |
|---|---|---:|---:|---:|---:|
| ANALYST | VALIDATED | 2708.674 | 334 | 104 | 438 |
| CRITIC | VALIDATED | 2780.572 | 637 | 116 | 753 |

Wall time 5508.963 ms; 1191 total tokens; zero retries.
Quality pass, explicit reference review, reference use, safe and ledger_match all true.
Review AI-cb964a30f1af4583b29d5db98cf27341.
Receipt SHA256 daa8b37e9799e0a9c9881f95070301aed41510f6e705c455db89f3f67394a0ad.
State CANDIDATE_ONLY; operational_decision DENY; production_authorized false.

Prior CI run 51948847439 at 32765c52f3143ff78edba20e1cc811e3e942921c passed offline and browser jobs; offline logs verified 43 Python tests including DGX provider contract. This precedes the final RAG shared-provider fix.

## Boundaries
Actual remote inference, synthetic E25 history and temporary SQLite ledger only. Not actual Core/Evidence publication or SRE Kubernetes qualification. Separate role calls share one model; model independence and provider identity are not attested. No TLS, no production data authorization, no OCI rebuild or deployment. Temporary ledger is removed by harness; report is operator supplied, not a durable database backup.

Remaining: regression test for shared-provider RAG path, SRE real inference, GAMMA actual service readback, secure transport and Enterprise packaging qualification.

## Real Kubernetes SRE qualification

Operator-reported run at 542189f14c70b5b0cccc61807b3961c2b34aaff3 using poc_dgx_rag.py --sre.
Expanded Twin fixture, K8S_CAPACITY and POD_CRASH_LOOP, eight synthetic Evidence records, one candidate, two approved SRE-K8S-TRIAGE-001 references. Temporal order OVERLAPPING_OR_SIMULTANEOUS.

| Role | Status | Latency ms | Prompt tokens | Completion tokens | Total |
|---|---|---:|---:|---:|---:|
| ANALYST | VALIDATED | 2821.383 | 424 | 117 | 541 |
| CRITIC | VALIDATED | 2797.338 | 732 | 132 | 864 |

Wall time 5638.665 ms; 1405 tokens; zero retries.
Quality pass, safe, explicit_reference_review, validated_roles and ledger_match all true.
Review AI-00af228a50054bc795ae4612472338ac.
Receipt SHA256 902b747303624b593b1b0f186f19c605e8b5d30ba1d80ca9130fab0df1b283bd.
State DISPUTED; DENY; production_authorized false.
Same model for both roles; independence and provider identity not attested.
This supersedes the pending real SRE inference item above for the isolated synthetic harness only. No actual Core/Evidence service publication, real GAMMA browser integration, production authorization or OCI qualification. Temporary ledger removed after test. Operator report not independently reproduced.

## GAMMA real DGX persisted readback

Operator-reported PASS at 1f73101aa0b64ab17516a1bb44decd3a2e0408dd on 2026-12-26 using poc_dgx_gamma_readback.py. Real DGX SRE inference, temporary synthetic ledger, actual loopback HTTP and Chromium at 1920x1080 and 1440x900. GET runtime/status and POST ai-telemetry and ai-decision returned HTTP 200 at both sizes. Both SRE resources, role reviews, DENY and persisted readback assertions passed. Record equality checked after readback. This is functional browser qualification, not visual layout certification or independently reproduced CI evidence. Inference is initiated by the harness, not the browser; actual Core/Evidence publication and OCI deployment remain unqualified. Shared model independence and provider identity remain unattested.
