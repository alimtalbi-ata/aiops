# GAMMA LAB — fallback RAG (#1178)

Only POST /api/v1/enterprise-correlation/ai-review via AdvisoryRuntime.execute.
Dependency, preaction, modeled and historical readback paths are unchanged.
No automatic inference. Policy remains DENY.

Use a non-root LAB container with the branch sources, including the three dgx_*.py modules.
Verify network isolation, DNS and the exact installed model IDs from GAMMA before enabling.
No downloads. The two existing Ollama services use Qwen models despite the branch name.

- llm-analyst:11434 serves qwen2.5:0.5b-instruct
- llm-critic:11434 serves qwen2.5:7b-instruct

Set AIOPS_V3_GAMMA_CONTAINER_LAB=1, AIOPS_V3_GAMMA_DGX_LAB=1 and
AIOPS_V3_GAMMA_DGX_FALLBACK_LAB=1 at startup. The last flag defaults to 0.
Remove it and restart GAMMA to return to the previous DGX-only behavior.
Keep the updated ledger reader for routed records.

Each role waits at most 60 s for DGX and 120 s for its backup.
A two-role review can take up to 360 s plus application overhead.
The runtime shares one breaker across roles and reviews. Three consecutive primary failures
open it for 60 s, then one probe is allowed. Restart resets this in-memory state.
Caller deadlines discard late responses without cancelling remote work.
Invalid content stops the review. Critic challenges and abstentions are final.

Read the persisted review by review_id. Each role records the final configured model.
For backup responses dgx_attempt contains the unavailable primary receipt or null
if the breaker skipped DGX. CALLER_DEADLINE_OR_BUSY leaves request count, size and
latency unknown. Telemetry counts routing attempts including busy slots, not confirmed
network deliveries. Identity is not attested.

Local LAB check from v3-spike/vertical on 2026-12-26

    python3 -m unittest discover -s tests -p 'test_dgx_*.py' -v

20 tests passed, including SQLite readback, both roles, shared breaker, Critic
challenge, abstention, invalid verdict, dual timeout, delayed response and opt-out.
Model HTTP responses and historical inputs were simulated. Live inference, DNS,
container packaging and a real incident remain unverified.
