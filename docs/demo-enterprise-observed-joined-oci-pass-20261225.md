# Demo → Enterprise Evidence OCI: joined qualification receipt

Date: 2026-12-25. **Result: PASS — original observed source bytes only.**

## Immutable evidence

- GitHub Actions run: https://github.com/alimtalbi-ata/aiops/actions/runs/51828865053
- Job: `joined-oci`, ID `160232756904`, SUCCESS.
- Demo exact triggering commit: `11b58c2d4dee3c68d1e4b14eac858b184c07aad3`.
- Enterprise Evidence exact independently checked-out commit: `3154f39948172947d8bcae33abb981bcc6f05613`.
- Workflow: `.github/workflows/v3-demo-joined-enterprise-evidence-oci.yml`.

## Verified by the successful joined job

1. Unmodified Enterprise Evidence OCI image built from its independently pinned SHA.
2. Disposable PostgreSQL schema, externally provisioned synthetic tenant `observed-ci`, Core Run `RUN-ABCDEF0123456789`, restricted reader and writer roles.
3. Disposable trusted HTTPS loopback terminator forwarding to Enterprise Evidence HTTP; signed short-lived synthetic service identity.
4. Demo's original ONTAP BASELINE, DEGRADED and RESTORED source packets submitted once through the real HTTP adapter, followed by independent GET checks.
5. Enterprise Evidence container restarted; separate GET-only reconciliation (facade does not expose `submit`).
6. PostgreSQL count check requires exactly **three** observed rows scoped to the authorized tenant/Run.

This proves the isolated CI deployment interoperability and source-byte persistence across the Evidence container restart. The CI job was not a production installation or a demonstration of physical storage hardware.

## Explicit non-claims

- Full original Demo provenance envelope is **not** returned by Enterprise's source-only GET.
- Authenticated server readback beyond source-byte comparison is **not** qualified.
- No canonical Core incident admission, IA Analyst/Critic root-cause decision, Policy/Worker remediation, Temporal orchestration, GAMMA rendering, or production authorization is established by this receipt.
- TLS termination is a disposable local CI proxy, not a qualified production ingress.
- No write or merge into the Enterprise core was needed.

## Next integration gate (do not repeat this PASS without a changed SHA/contract)

Carry the observed Evidence identity and original source digest into a canonical incident's authorized Core/Evidence read model; verify tenant/Run scoping and explicit provenance levels end-to-end before exposing it in GAMMA. The GAMMA view must distinguish `source bytes verified` from `full provenance verified`, `diagnostic AI`, and `action executed`. Only a new real integration run may upgrade those claims. Keep the optional Demo OCI independent of Enterprise OCI.
