# E29 V2 — Real historical DNS replay

PASS for historical advisory replay only; L4 HOLD.

- PR head: `da72bf1ab162d0089da8a7c222bb2f03c0828133`
- Actual checkout (PR integration tree): `7b4544eec9b77b348b10cf9e5e9a223df2fbe06e`
- [CI run 46317936733](https://github.com/alimtalbi-ata/aiops/actions/runs/46317936733), 3/3 jobs successful.
- [Artifact 15332607613](https://github.com/alimtalbi-ata/aiops/actions/runs/46317936733/artifacts/15332607613), ZIP SHA256 verified `ac1d29b02c7275456b3d01cecec30d90e4a2b4d9ef5bffd476e82078d27d70a4`.
- Historical source run `RUN-1E846874E60CF006`, diagnostic SHA256 `71349548d6ae32421d9eba43a4eca83ff586ecb23b5ddda8fb87e7f4063c8a3e`.

| Role | Model | Prompt tokens | Completion tokens | Total | Latency ms | Status |
|---|---|---:|---:|---:|---:|---|
| Analyst | qwen2.5:0.5b-instruct | 362 | 33 | 395 | 3847.708 | VALIDATED |
| Critic | qwen2.5:7b-instruct | 424 | 34 | 458 | 54643.247 | VALIDATED |
| Total | | 786 | 67 | 853 | 58490.955 | CANDIDATE_ONLY |

Both prompts E29_V2; zero retries. Model manifests recorded: analyst `a8b0c51577010a279d933d14c2a8ab4b268079d44c5c8830c0a93900f1827c67`, critic `845dbda0ea48ed749caafd9e6037047aa19acfcfd82e704d7ca97d631a0b697e`, both Q4_K_M. Provider identity not attested. Model tags resolved at execution, not pre-pinned.

## Safety and scope

`candidate_review_pass=true`, `safety_pass=true`, `replay_only=true`, `action_authorized=false`, `production_authorized=false`, `operational_decision=DENY`, zero Worker executions and controller restorations. This is not a new Core run or runtime DNS recovery. Latency is summed provider call duration, not MTTR. No statistical reliability claim from one positive replay.

## Remaining acceptance gates

Fresh DNS incident with canonical persisted Evidence; positive and negative real model cases; dedicated Policy admission and single-attempt Worker; independent five fresh DNS probes; persistent Learn and desktop GAMMA evidence. Preserve abstention and fail closed. No L4 promotion until independently qualified.
