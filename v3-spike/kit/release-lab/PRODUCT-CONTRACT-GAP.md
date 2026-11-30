# OCI LAB and product release — contract gap

CENTRAL 892873bcc902000b837b4a61f3c00fd2ab915d11: 6/7 post-merge workflows passed. Product BOM static preflight failed on missing product-bom.json (run 46500076837). This is a genuine product release blocker, not proof that the existing LAB kit failed.

| Area | Qualified LAB distribution | Product draft contract |
| --- | --- | --- |
| HITL | Embedded in GAMMA; isolated SQLite restore | Separate mandatory image |
| State | PostgreSQL, Twin and Temporal DB | Draft named volumes and service contract |
| Images | Local disposable registry, immutable ten-image E17 transport | Seven required roles and deployable registry references |
| Signature | Ephemeral LAB signing key | Trusted release signing and provenance needed |
| SBOM | Ten SPDX inventories | License and vulnerability evidence required |
| Runtime | Cold installation without checkout/rebuild | NOT_RUN for draft product Compose |

Do not alias GAMMA to HITL or fabricate image digests, licenses or registry receipts. Keep product preflight and release gate fail-closed. Reuse the actual cold OCI workflow for every relevant CENTRAL change, emitting an exact-source LAB status artifact, not product-bom.json.

Next integration decision: reconcile the approved product topology with the real LAB topology; implement any missing service boundary and qualify it or approve an explicitly versioned contract migration. Then publish immutable release images to an authorized registry with verified source, license, SBOM, signatures and vulnerability reports. Cold LAB installation is a separate POC milestone, not production release authorization.
