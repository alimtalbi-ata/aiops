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
