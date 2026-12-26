# SRE documentary review — LAB only

## Provenance

Source: https://github.com/alimtalbi-ata/sre-agent-skills/blob/22aeaa9a0ee1c0ad96a34e54c868872f15473e65/skills/k8s-pod-crash-triage/SKILL.md

Retrieved blob SHA-1: `c71c9358d20efb2127205ca59247c73df1e9f363`, matching the candidate pin. The upstream skill discusses pod termination reasons, restart diagnostics, events, resource exhaustion, configuration and dependency failures. It also proposes commands and YAML fixes; these are deliberately excluded from the AIOps advisory summary. The candidate preserves unknown observations and denies operational authority. Scope remains NODE-CI-ENT-K8S-PAR and NODE-CI-ENT-POD-PAY.

## Runtime regression

Run https://github.com/alimtalbi-ata/aiops/actions/runs/51942387801 passed both jobs (operator status). Offline job 160595657279 logs independently confirm 38 Python tests and both runtime opt-in tests passing. Browser job 160595657515 passed per operator status.

## Approval boundary

This documentary review is not an approval receipt. APPROVED_EXCERPTS remains empty pending maintainer approval of exact resource-specific candidate digests and effective logical tick. No production authorization, observed Evidence, or operational authority. Actual LLM and OCI qualification remain open.

## Proposed LAB approval tuple (pending maintainer review)

| Resource | Reference | Version | Candidate SHA-256 | Effective tick |
|---|---|---|---|---|
| NODE-CI-ENT-K8S-PAR | SRE-K8S-TRIAGE-001 | 1 | dc2c23998bda7ce4d7d3ab9d257b818638328a47d65eb0a17c4fc5497c3187cc | 3 |
| NODE-CI-ENT-POD-PAY | SRE-K8S-TRIAGE-001 | 1 | a4ae3b508e665f5b9814836dfdd801ed993014ac7ee361eeddd17fc597d5e075 | 3 |

Digests calculated from the exact candidate fields using canonical sorted compact JSON and SHA-256. Fresh dedicated LAB only: register at committed tick 1, advance to tick 2, record approval at tick 2 after explicit maintainer allowlisting, advance to tick 3. No retrospective approval. These proposed tuples do not modify APPROVED_EXCERPTS or create receipts.

## LAB allowlist qualification

The operator reproduced both candidate hashes using the repository Python implementation. The exact tuples were allowlisted in 4da76816; no production authorization or receipt was created on the operator host. GitHub Actions run 51944206224 at bce0d201 passed offline and browser jobs (160601399815 and 160601400075). The real-model SRE campaign and HTTP runtime opt-in remain unqualified.

## HTTP startup opt-in qualification

Run 51945175045 at 1d6debf7 passed offline and browser jobs. HTTP startup tests exercise the real loopback listener with a mocked advisory runtime; explicit SRE opt-in defaults off and rejects incompatible profiles. This is not real-model qualification. No OCI rebuild or production authorization.
