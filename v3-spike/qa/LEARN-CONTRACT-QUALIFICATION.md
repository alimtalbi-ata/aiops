# Learn contract qualification

Execute:

    bash v3-spike/qa/run-learn-contracts.sh

Coverage:
- Recovery versus statistical counts.
- Forged evidence and unsafe recurrence rejection.
- Unreviewed knowledge rejection.
- Pinned model attestation.
- Fixture and invalid model rejection.
- Fail-closed validation before readers.

These are unit contract tests, not physical recovery,
persistent runtime or causal attestation.

Production authorization: DENY.

## Historical campaign qualification

- GitHub Actions run: 49106636465.
- Artifact: 16674175219.
- Historical source: 63606ba994a23940bdbc22999018bbef0d156262.
- Historical merge parents independently checked.
- Offline recurrence audit reproduced.
- CPU, database connections and disk capacity.
- Three retrieved references, six applicable role verdicts.
- Historical post-restart readback: PASS.

Historical evidence is not current runtime attestation.
No new inference or physical recovery was performed.

## Current CI evidence (2026-12-23)

- Run 51355820010, source `266d814f8a8b533d8bd37311ae6d1e70ba6d0eb1`: overall FAIL at E31 browser navigation; earlier Learn/RAG, real-model review, conditional Temporal execution, recurrence audit, full stack restart, independent readback and Learn Chromium steps succeeded.
- Artifact 17672239981, ZIP SHA-256 `d0376c38952eb5f83f89207541ae6f081785fa1b89c3256a83a94cc4dc438764` (GitHub metadata; contents not independently audited).
- E31 fix `b482a88c62077c069b713cf309cb61e46c7b8f8d` reuses the operator verification stage. Run 51360499127 pending at time of writing.
- No production authorization or signed OCI qualification follows from these component campaigns.

## E31 follow-up

Run 51360499127 (b482a88c62077c069b713cf309cb61e46c7b8f8d) failed on the next incident selection after entering verification stage 3. Learn browser and independent post-restart readback passed. Artifact 17674499349 is available; GitHub ZIP digest sha256:762f8a2b34ca9ebca908991048a9e7797e3b0fbcd2f544dfe3b3279c9d2fdacc. Fix f11f9e67bba22a7ac708a035701b4251506214dc returns to stage 0 before every selection using the existing navigation helper. Qualification run 51365326655 pending. No production authorization.

## Final LAB campaign result

Run 51365326655 completed successfully on f11f9e67bba22a7ac708a035701b4251506214dc: 27 successful steps, two failure-only diagnostics skipped, zero failures. E31 browser readback, real-model review, conditional Temporal execution, full-stack restart and Learn readback passed.

Artifact 17676009678: 4662520 bytes; GitHub-declared SHA256 a68a8315cdf7afb4f63e45f55c72952407e293efd4ae351bbd6da604958e1073.

https://github.com/alimtalbi-ata/aiops/actions/runs/51365326655

CI status and artifact metadata are confirmed via GitHub. Independent artifact content verification and signed OCI qualification are separate gates. E31 readback is not a new Worker execution. PR #1158 remains draft. L4 HOLD; production DENY.
