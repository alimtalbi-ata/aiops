# Source n8n real-model review — 2026-12-08

Original [run 48156244691](https://github.com/alimtalbi-ata/aiops/actions/runs/48156244691), source e04c066e36b7f3c061dfc7b8d3db0ece0d362d8f, job 147796280904, 11/11 steps SUCCESS. [Original artifact 16212372794](https://github.com/alimtalbi-ata/aiops/actions/runs/48156244691/artifacts/16212372794), 2380 bytes, SHA256 c19ee778573b2e9f1206e94865852a546c897baef91923ace8c1ff398b343f60 recalculated, CRC OK, three members. Seven internal hashes independently recomputed (admission, observation, review, receipt, three aliases).

Run RUN-BD475C619E85C741; incident INC-N8N-LAB-VCENTER_API_DOWN-REALAI1. Real gateway admission logic, source Core/PostgreSQL, measured loopback HTTP proxy, 5/0/0 successful probes. Separate from installed INSTALLED1. Actual n8n CLI and GLPI not invoked in this source run.

| Role | Model | Status | Verdict | Latency ms | Tokens |
|---|---|---|---|---:|---:|
| Analyst | qwen2.5:0.5b-instruct | VALIDATED | SELECT_CANDIDATE | 2774.033 | 272 |
| Critic | qwen2.5:7b-instruct | VALIDATED | CHALLENGE_CANDIDATE | 41660.194 | 327 |

Prompt E33_V2, 0 retries, pair latency 44434.227 ms (sum, not total elapsed), 599 provider-reported tokens. Model IDs from ollama list a8b0c5157701 / 845dbda0ea48, not independent identity attestation. DISPUTED, root_cause UNKNOWN, DENY. No Evidence persisted, no durable review ledger in original run, no Policy/Worker/Verify/Learn, no production or installed distribution qualification. No replay to force agreement. Historical receipt 960a51750e473d38a914743083c24a279013d47b3ce726315889ff101868a908. The exported measurement binding hash is reported but cannot be independently recomputed from the available original fields. Do not treat archive as live admission.
