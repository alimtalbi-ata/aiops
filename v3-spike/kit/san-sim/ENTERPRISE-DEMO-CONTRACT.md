# AIOps V3 — Enterprise / Demo architecture contract
Status: user-approved target architecture, 2026-12-20. Implementation and qualification pending.

Enterprise is autonomous. Demo is optional and depends only on versioned Enterprise integration contracts. No reverse dependency.
Enterprise owns Core, Evidence, Twin, Analyst, Critic, RAG, Policy, Worker, Temporal, Verify, Learn, GAMMA, observability, ITSM and orchestration.
Demo owns NovaShop/S3 fixtures, SAN/NAS/datacenter/network simulators, bounded load generators, faults, demo data and benchmarks.

## Acceptance gates
- Enterprise installs and operates without Demo.
- Demo detects installed Enterprise and negotiates API versions and capabilities before connected operation; incompatible or unknown contracts fail closed.
- Separate OCI BOMs, signatures, image namespaces, Compose projects, volumes, configuration and identities.
- Network connections explicitly authorized through versioned interfaces; no direct Enterprise database access or Docker socket.
- Enterprise updates do not require Demo rebuild when contracts remain compatible.
- Demo removal never deletes Enterprise containers, networks, volumes or data.
- Independent qualification receipts plus interoperability tests, including Enterprise-only, compatible connection, incompatible rejection, upgrade and removal.
- Synthetic data is explicitly classified and does not grant production action authority.

## PR 1136 current gaps
Current offline Storage package and addonctl are candidates, not signed OCI. Existing isolated startup is not Enterprise detection or interoperability. No connected installation may be claimed until compatibility and authorization gates pass. Historical GAMMA tests are reference tests, not a deployed UI integration. Capacity overlay that changes Enterprise Policy/Worker must not be installed by Demo.

## Controller integration checkpoint
`democtl check-enterprise` and `install-all --enterprise-contract` reuse the proposed local document validator. The latter requires a compatible document before preflight. This is not discovery, authentication, authorization, or connected interoperability. The proposed synthetic_ingest/evidence_read names must be mapped to actual versioned Enterprise APIs before connected use. Default-branch code searches for these names, openapi, evidence and ingest returned no matches; search coverage is inconclusive, so inspect the pinned Enterprise source and distribution rather than inventing endpoints. Keep LAB-only and production DENY. The sibling san-sim/enterprise_compat.py must be included in the Demo distribution. Require exact SHA CI evidence for the 17 controller tests before qualification.

## Existing Enterprise source interfaces located
Reference: `lab/e17-current-pin-gate-20261220:.github/workflows/v3-poc-source-kit.yml`, jobs config and real-services. Source recipe posts synthetic evidence to `/api/evidence` (Evidence internal port 812), with source, claim, confidence, provenance.run_id, provenance.synthetic=true, payload. GAMMA recipe reads `/api/v1/incident-context?decision=simulate`; existing browser test intercepts `/api/v1/enterprise-search`. Core/Twin/Evidence/Policy health ports 810/811/812/813. These are source recipe observations, not a versioned external API guarantee or signed OCI runtime proof. Reuse existing HTTP contracts after verifying authorization and read semantics; do not copy SQL seeding or direct DB checks into Demo. Do not expose internal ports or create duplicate APIs. Next: inspect actual Evidence handlers and GAMMA context client, then qualify a synthetic run through approved interfaces on a disposable receiver.

## Evidence implementation audit
Inspected `app/evidence/main.py` and `v3-spike/kit/compose.poc-source.yml` on Enterprise reference branch. FastAPI version 2.0.0; POST /api/evidence, GET /api/evidence?run_id=..., GET /api/evidence/{eid}, GET /health and /metrics. General evidence handlers have no explicit token check; do not expose or connect Demo directly until authorized boundary is established. Deduplication is by source + payload hash, not run ID: include unique run identity in synthetic payload as well as provenance to avoid cross-run collisions. Source compose binds Evidence to loopback dynamic port. The authenticated internal E32 cache readback is fixed-scope and not a generic Demo API. `enterprise_context.py` already validates synthetic identities, modeled vs measured telemetry, datacenter scenario scope. Reuse those constraints; no new API or direct DB access. Source inspection only, no runtime proof.
