# Product distribution topology V2 — candidate migration (not approved)

Scope: AIOPS V3 POC/LAB. This proposal does not change product_preflight.py,
oci_release_gate.py, any production permission or the mandatory independent release gate.
Candidate base: 0b3cf0d97ed44eafa3bb8b7d5c62a8da0ad2aee5. Audited CI test merge:
7835f95265bccda2ba2cd3cb9646a4bf5e8cd497, run 46942753548.

## Evidence reconciled on the exact CI merge

Three downloaded artifacts, checked against GitHub artifact SHA-256 and ZIP CRC:
- Producer BOM 15640322922: b42ba239191c668ea3b7b3fd7b1c32958dae984a82aae7957833a300c34cbdb7.
- Signed distribution 15640482521: 8e6d1a5ac1885bfbbad3c5360c7233f2ec4c479efcb0e98ea1836af21849dc6a.
- Cold runner 15641841891: d3ec4d80bc352d7de3ad281b060257ea203e097d39fa56dd4b0f51bf073890c1.

The producer distribution-bom/image-bom.json SHA-256 is
24fce6f846e2b6ebf712850fb8acbed9f2b2cdb3947e659c330316665bb36564;
the signed statement binds exactly that digest and the SPDX index SHA-256
124c647b6e1495f1d1a54696b7ec6987d31d6cef1522a0bd4493e83a727ea3c5.
All 11 report digests, package counts, manifest/config/engine IDs and references
were independently reconciled against the producer BOM. The cold runner's
embedded E17 BOM has ten image entries, excluding capacity-client; do not compare
its raw digest to the signed eleven-image distribution BOM.
Ed25519 verification succeeded with the LAB public key identified by the CI
receipt; one-bit signature mutation failed. This is not a trusted production key.

| Image | Runtime role | SPDX package entries |
| --- | --- | ---: |
| core | Core and application schema owner | 124 |
| twin | Twin/CMDB | 124 |
| evidence | Evidence | 124 |
| policy | Policy | 124 |
| temporal | Orchestration | 730 |
| worker | Worker | 124 |
| gamma | Desktop and embedded HITL | 96 |
| postgres | Application persistence | 51 |
| temporal-postgres | Temporal persistence | 51 |
| e17-target | LAB qualification only | 124 |
| capacity-client | LAB qualification only | 124 |

Total 1796 package entries across images, not unique dependencies or license
clearance. The complete signed BOM includes eleven images; the runtime
Compose has nine services. The cold receipt explicitly reports
PASS_ISOLATED_SQLITE for HITL, not atomic multistore recovery. The two
isolated HITL restore episodes report PASS, distinct backup file, original
source unchanged, stale approval rejection and blocked reservation replay.
The release status remains product_bom=NOT_QUALIFIED,
vulnerability_scan=NOT_RUN, production_authorized=false.

## Proposed V2 contract (decision required)

Separate image identity from logical capability. Require an exact nine-service
runtime inventory, plus explicit capability ownership. Core remains application
schema migration owner. Temporal and its database own their own orchestration
state; this does not authorize application migrations. HITL is a capability
hosted by GAMMA with explicit storage, approval/replay fences and independently
qualified restore. It is not a fabricated eighth product role or a duplicated
image reference. The alternative is to implement and qualify an actual separate
HITL boundary; do not choose it solely to satisfy the old seven-image shape.

Required next acceptance criteria for C/D:
1. Approve an explicitly versioned migration, retain V1 fail-closed and reject
   mixed schema versions, unknown services, unbound logical roles, misplaced
   HITL storage, and qualification-only images in the runtime deployment.
2. Prove mapping against the generated Compose, no hidden extra runtime
   services, no public exposure of internal services, migration ownership,
   independently restored application/Temporal/HITL stores and DENY controls.
3. Produce approved durable registry references and re-attest the exact
   published digests, source provenance and licenses, trusted release
   signature and per-image SBOM and vulnerability results. Do not copy
   loopback references or the ephemeral LAB key into product-bom.json.
4. Qualify the resulting V2 install, health, restart, backup/restore and
   upgrade/rollback on a clean disposable environment. D independently
   validates exact SHA and artifacts; C integrates only after GO.

No approval, publication, deployment, vulnerability scan, or gate relaxation
is claimed by this document. HOLD product release; DENY production.
