# E17 current signed runtime admission — LAB only

Current producer: e4e006cff5cd36828135a31c550b767aaad444d3 / 50549280079.
Historical named E17 tuple remains unchanged.
Transport unit tests: 8/8 PASS, run 50619560496.
Signed admission campaign: 50619737724 (result pending at drafting).

## Required next receiver checks

Reuse named_e17_runtime_ci.py and existing signed receiver helpers.
- Explicit dedicated receiver branch; no companion replay.
- Cold receipt classification V3_FULL_ENTERPRISE_COLD_OCI_READBACK_ONLY, PASS, exact current source/run, distinct producer and live receiver daemon, 24 images and restored manifests, zero application containers started, no product build.
- Signature, support and SBOM verified; production authorization false.
- Sealed render receipt V3_E17_SIGNED_NAMED_RENDER_ONLY, PASS, same source and BOM digest as cold receipt.
- Recheck base manifest, target BOM, target context, compose profile and every base file digest.
- Match every selected image to signed inventory and live engine ID / RepoDigests.
- Keep private network, pinned LAB IdP, fresh ownership and explicit temporary rights. Never grant retroactive rights to synthetic payment incident.
- Prove Worker, Verify and Learn independently; preserve UNKNOWN/DISPUTED and refusal semantics.

The transport receipt alone cannot authorize runtime. No historical constant replacement, no product rebuild, no production deployment.
Runtime status NOT_RUN; L4 HOLD / production DENY.
