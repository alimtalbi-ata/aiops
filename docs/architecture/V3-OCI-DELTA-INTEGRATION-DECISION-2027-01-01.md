# V3 OCI delta integration decision — 2027-01-01

## Status

**HOLD — design reconciliation only.** This document records a selective integration path for the two OCI delta drafts. It does not import their code, authorize an image update, qualify a production release, or change either source branch.

## Candidate sources reviewed

| PR | Exact head | Base | Scope | Current source-branch checks |
|---|---|---|---:|---|
| #1187 — E34 incremental Enterprise OCI | `52a8010410e4088167328ef1032816d1c0eb8058` | `integration/v3-enterprise-keep-learn-20261223` at `83ddc12c5127377674c14394cb802e0e7b0b18da` | 54 files, +4,238 / -1 | 5 completed success |
| #1192 — GAMMA signed OCI delta | `d790ccfe04575ba1fb7e880df84b40ffabff5006` | `integration/v3-e35-gamma-final` at `9192b8902b69a04d6767eb89a3ddaf7177f44b1b` | 14 files, +2,050 / -9 | 4 completed success |

Both are Draft. Their green checks qualify those exact source heads only; they do not qualify a new main-based extraction or production installation.

Neither branch is a safe merge base for this repository's current `main` (`af660332c6e5909ab178efed67da65dc06989623`). The main-to-head comparisons report 3,005 commits ahead / 25 behind for #1187 and 2,852 ahead / 25 behind for #1192, with a 300-file comparison limit. Do not retarget either PR, merge either branch wholesale, or copy its generated proof directory as release evidence.

## What is reusable

### #1192: preferred reference for the offline delta contract

The strongest independently useful concepts are:

- strict FULL Enterprise inventory validation (24 image roles) with externally pinned baseline and target BOM digests;
- deterministic delta inventory and archive packing, with explicit added/reused/removed blobs;
- signed statement binding source revision, producer daemon identity, baseline/target BOM digests, archive digest, delta inventory digest and a target-support statement pin;
- offline reconstruction into a new destination, with stale-baseline rejection, archive/member digest checks, no overwrite of the baseline and a separately reported signature result;
- read-only image lineage and source-path impact previews.

The implementation explicitly leaves target support admission, activation and production authorization false. Its synthetic 24-role fixtures do not establish that real registry images or a deployed receiver are qualified.

### #1187: useful reference for the later LAB staging boundary

The additional concepts worth preserving for a later phase are:

- partial inventory composition against a precisely pinned FULL Enterprise base;
- joint verification of base distribution, delta statement and archive content before staging;
- optional staging into a dedicated LAB registry, with readback of existing and uploaded blobs;
- rootless, single-component qualification and atomic LAB selection state.

The current staged/transaction path is deliberately narrow (notably `enterprise-browser` and `gamma`), and the selection record is not a service restart or runtime activation. The trust values embedded in its transaction helper are LAB pins, not a production trust-management design.

## Contract conflicts — do not overwrite one with the other

Both PRs change these same five paths:

- `v3-spike/kit/release-lab/aiops`
- `v3-spike/kit/release-lab/oci_delta_signature.py`
- `v3-spike/kit/release-lab/oci_update_plan.py`
- `v3-spike/kit/release-lab/test_oci_envelope.py`
- `v3-spike/kit/release-lab/test_oci_update_plan.py`

The differences are semantic, not formatting:

1. **CLI:** #1187 adds `update-impact/plan/stage/apply/rollback/status/qualify/verify`; #1192 adds `delta-inventory/pack/reconstruct`. A canonical CLI must make read-only planning, authenticated staging, qualification and any state selection separate operations.
2. **Signed statement:** #1187 binds base/target source, base/partial BOM hashes, archive hash and replaced-role image identities. #1192 additionally pins producer daemon identity, delta inventory hash and a target-support statement hash. The target-support pin is not itself proof that support was admitted. The formats are not wire-compatible.
3. **Update plan:** #1187 returns changed and unchanged role records from parsed BOMs. #1192 requires caller-supplied BOM digest pins, validates the exact 24-role inventory and adds a read-only comparison with observed running references. Keep the externally pinned identity and drift-detection properties; do not describe either planner as an activation plan.
4. **Archive bounds:** both adjust the envelope member limit for expanded profiles. The value must be derived from the exact profile contract, not copied as a literal from one branch.

## Main-based dependency findings

At the reviewed `main` SHA:

- `distribution_manifest.py`, `oci_import.py`, `oci_transport.py` and `oci_envelope.py` exist.
- `oci_partial.py`, `oci_composite.py` and `oci_delta_admission.py` do not exist.
- Main's `oci_transport.py` recognizes the legacy E17 and E17-capacity profiles (10 and 11 roles); #1192 expands the transport model to Enterprise/console/business profiles and the FULL 24-role profile.
- #1192 also changes the existing `oci_transport.py` and `oci_envelope.py`, including profile and archive-member bounds. Therefore its higher-level helpers cannot be cherry-picked as standalone files without first reconciling their lower-level schemas and validators.

## Proposed extraction sequence

1. **Baseline/profile contract:** create a main-based change that adds the Enterprise profile definitions and exact 24-role validator while preserving existing E17 and capacity behavior. Derive archive limits from the profile definitions. Include cross-profile rejection tests.
2. **Read-only inventory and lineage:** port the externally pinned inventory comparison and lineage preview. It must not infer build provenance from unchanged image digests, and unknown source paths must remain unresolved rather than authorize image reuse.
3. **Offline delta:** port pack/reconstruct and the selected signed statement as one coherent contract. Require independently pinned baseline, target, archive, delta and key identity; reject duplicate JSON keys, stale baselines, path traversal, duplicate/excessive tar members and unknown image roles. Reconstruction must write only to a new destination and re-verify the complete target inventory.
4. **LAB staging and qualification:** only after the offline contract is green, port the narrowly scoped registry stage and rootless image qualification behind explicit LAB configuration. Authenticate the base and delta before any registry mutation; perform independent registry readback. Qualification must be specific to the exact candidate digest and must not inherit historical results.
5. **Runtime selection or activation:** keep out of this extraction. Any future selector requires a separately reviewed trust-root lifecycle, rollback semantics, installed receiver evidence and an explicit authorization boundary. No implicit Compose restart, tag replacement, LIVE enablement or production deployment.

## Required tests for every extracted phase

- exact-head checkout assertion and CI on the new main-based branch;
- legacy E17 and capacity fixtures remain unchanged and passing;
- complete 24-role fixture, one-role delta, unchanged-image reuse and source-only change;
- tampered signature, wrong key pin, source/daemon mismatch, changed BOM, stale baseline and mismatched archive/delta pins rejected before destination creation;
- duplicate-key JSON, duplicate tar members, links/PAX/sparse members, traversal paths, oversize members and unknown roles rejected;
- baseline and source trees remain byte-for-byte unchanged; reverse delta restores the exact original tree;
- no activation, no service restart and `production_authorized=false` in every receipt;
- real image/registry/install qualification reported separately from synthetic fixtures.

## Integration decision

Use #1192 as the primary reference for the **offline, signed, 24-role delta contract**, subject to main-based extraction and re-qualification. Preserve selected #1187 staging/qualification ideas for a later LAB-only phase. Do not blend the five overlapping files by last-write-wins, and do not port #1187's transaction trust constants as production configuration.

This decision is architectural guidance only. The source PRs remain untouched and Draft; this document grants no merge, install, activation or production authority.
