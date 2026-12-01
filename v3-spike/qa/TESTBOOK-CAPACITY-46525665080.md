# Testbook — multidomain autonomous LAB, exact source bcf934af

Date: 2026-11-30. PO artifact audit, not independent D approval. HOLD L4. No production authorization.

## Sources and scope

| Evidence | Source SHA | CI / artifact |
|---|---|---|
| Initial real-model autonomy | cc7942f6dbe41f99db1b70e15ddb1490086be485 | [46524491990](https://github.com/alimtalbi-ata/aiops/actions/runs/46524491990) / 15429766172 |
| Positive Learn | 217db042df6b535a25402b0cab8e0f4d11cb7e38 | [46525032406](https://github.com/alimtalbi-ata/aiops/actions/runs/46525032406) / [15430430867](https://github.com/alimtalbi-ata/aiops/actions/runs/46525032406/artifacts/15430430867) |
| Learn + desktop Chromium | bcf934af12025f8f2f4a8751a1d623d230f0df72 | [46525665080](https://github.com/alimtalbi-ata/aiops/actions/runs/46525665080) / [15430137237](https://github.com/alimtalbi-ata/aiops/actions/runs/46525665080/artifacts/15430137237) |
| HTTP regression | bcf934af12025f8f2f4a8751a1d623d230f0df72 | [46525665144](https://github.com/alimtalbi-ata/aiops/actions/runs/46525665144) |

Downloaded ZIP SHA256 (exact downloaded bytes):
- 15430430867: `dffc1f38773598ca8769c7626508535e5da686947246b29abb96e3bb5b02bce4`.
- 15430137237: `d48bd02b75afced0ecd0dee2aa1810241b602f478da5fa9dfd119302e4dd0dc7`.

Report raw SHA256 for 15430137237: capacity-real-ai.json `b12c4f51bc6bfee0204abbd7dcb16bcb880cd51e08c93773d8100541c1ef4225`; capacity-learn-browser.json `8da676432263d29e9fb427b9555686d23387e3861745a2a049c788d739f817a7`.

## Measured results — bcf934af only

Real-model campaign: 3/3 recovered, 0 escalated, 3/3 learned, 6/6 validated model invocations. Each workflow has 11 history events and one attempt. Reopen and idempotent replay PASS for all three.

| Incident | Baseline → fault → after | Analyst ms | Critic ms | Tokens A/C | Fault probe to after probe s |
|---|---|---:|---:|---:|---:|
| CPU_SATURATION | inactive → active → inactive | 1755.593 | 22105.877 | 282/411 | 29.179 |
| DISK_CAPACITY | 64 → 4 → 64 KiB free logical quota | 1628.748 | 19287.980 | 281/411 | 26.063 |
| DB_CONNECTION_SATURATION | 0 → 3 → 0 connections; query OK → false → true | 1709.662 | 19126.936 | 282/411 | 25.928 |

Mean fault-probe-to-after-probe interval ~27.057 s; **not production MTTR**. Detection delay, TTFT, costs, production availability and false-positive rate not measured by this campaign. Tokens provider-reported, model fingerprints checked separately; per-call provider_identity_attested remains false.

| Incident | Original Run | Refresh Run | Comparison Run | Review |
|---|---|---|---|---|
| CPU | RUN-4FA7ECD8809BB9A9 | RUN-C5187B388C84B05F | RUN-4779628EBE37D3B8 | AI-cb73ce46d11a4ef3801e670bdadff206 |
| Disk | RUN-082ADC3877BC422A | RUN-B440365A21B62BEC | RUN-FB44CBBB39885408 | AI-a8f4411edf6f456b843fd78b350ff8a4 |
| SQL | RUN-4BE600CD0339DEC9 | RUN-6E384513EB04E8B4 | RUN-C2C0BCED7501DA79 | AI-27fdb4f3ec0649009a0dade4ff19e29d |

| Incident | Learn ID | Action receipt SHA256 |
|---|---|---|
| CPU | LEARN-85e21fe0e525c14977e3050aef5b36eeff5786e9621cccbea4fb18f6f75887a0 | d6986d34f05a91cc1fc0faa1c2d0d139af2bd71ebf3ef7f4537eb800a0cc3604 |
| Disk | LEARN-7169a301e93818aa90cb348b1e675efd4f4119855dd9c327436a380a86e90536 | fa4f7723c0c4a2126fe690be67f3ed400eb2ca640d38c85a9a658d2289afdfdc |
| SQL | LEARN-a1ba84480cd82f378e7664cd87202ebe638c8f6585303e2d0b8ca0d450dc106d | fe7c76e786dbca364a5cb38bf94711f4df80eed76f482792b7c145bf655aaf73 |

Models: Ollama 0.11.4; analyst qwen2.5:0.5b-instruct (a8b0c51577010a279d933d14c2a8ab4b268079d44c5c8830c0a93900f1827c67); critic qwen2.5:7b-instruct (845dbda0ea48ed749caafd9e6037047aa19acfcfd82e704d7ca97d631a0b697e). Both manifests match pinned expectations.

## Chromium and negative scope

6 positive source/comparison views, 3 negative refresh views; 9 Learn PNG + 3 decision PNG in artifact. The positive pairs have identical PNG bytes because the selected Run was not shown in the captured catalogue viewport (CPU 5e8d8610…, disk 3ea8e32c…, SQL cbf65754…). The browser asserted exact selected identity separately; screenshots alone do not prove which of the pair was selected. Follow-up patch explicitly displays selected Run/role and checks unique capture hashes. New qualification required.

Negative refresh views are **not** negative model-led incident runs. Both real model campaigns recovered all three. No proof of real-model abstention with live capacity fault in these runs; prior contract tests separate.

The archive campaign has 24 persisted Runs/72 Evidence, 12 expected recovered/12 expected not recovered. Distinct from actual model-led actions. Contract Temporal refresh campaign has 9 Runs/12 Evidence and fixture plans, not AI decisions.

## Acceptance gaps

- #1018 must merge normally after exact independent D verdict. #1019 is stacked, must retarget CENTRAL and qualify exact integrated SHA. No promotion of earlier push CI to merge qualification.
- CPU is bounded process proxy, disk logical quota, SQL simulated pool; dependent HTTP workload synthetic and independent. RCA UNKNOWN, no causal or host-saturation proof.
- Learn is persisted and scoped catalogue readback tested, not demonstrated reuse in later inference. Product operational entrypoint and unified deployable OCI integration remain to qualify.
- Real-model escalation, recovery persistence across full stack restart, multistore restoration, product BOM provenance/vulnerability scan and independent D acceptance remain open.
