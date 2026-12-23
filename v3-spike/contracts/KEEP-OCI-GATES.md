# Keep OCI Enterprise integration gates

Status: source LAB qualified; OCI not qualified. PR #1157.

Reuse the existing Enterprise producer and independent receiver, not the Demo distribution.
The source POC compose is not an immutable product BOM. The historical
.github/workflows/v3-full-enterprise-cold-oci.yml is pinned to source b812ad4b
and must not be relabelled as evidence for a new build.

## Required gates
1. Locate the current Enterprise producer and its exact source revision.
2. Converge the reviewed Keep changes onto that revision without changing unrelated services.
3. Package only the guarded adapter and required runtime dependencies; do not vendor Keep ee/ or introduce an obligatory Keep server.
4. Preserve upstream license obligations and inventory dependency licenses.
5. Verify the E17 ownership migrations 010 and 011 in the installed distribution.
6. Generate a new signed immutable BOM and independent receiver pins; never reuse historical signatures.
7. Cold install Enterprise without Demo; publish synthetic Keep fixtures through the installed boundary.
8. Verify replay, independent Evidence, canonical GAMMA catalogue and Chromium 1920x1080.
9. Reject conflicting deliveries across separate publication batches using a durable admission boundary before any LIVE qualification.

Source proof: commit 74d023d6063141499b7893e68f85b579fee7a621, run 51361267662.
No raw wire evidence, authenticated network receiver, production authorization,
or tenant-qualified GAMMA access is claimed. Keep remains optional.
