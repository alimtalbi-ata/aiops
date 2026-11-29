# Enterprise platform convergence contract (proposed)

Reuse existing canonical APIs and schemas; inventory them before introducing migrations. No parallel CMDB, Twin, Workbench or incident stores.

| Component | Required invariant |
|---|---|
| CMDB | Tenant-scoped stable asset IDs, typed relationships, authoritative inventory |
| Twin | Same CMDB asset IDs, versioned observed state and topology; no independent asset identity |
| Core | Incident and Run IDs link affected assets and service impact |
| Evidence | Immutable references scoped to tenant, Run, asset and observed time |
| Workbench | Read canonical incident, topology, evidence, AI review and execution state; no local shadow records |
| AI | Review binds canonical evidence and graph version; abstention preserved |
| Policy/HITL | Admission binds exact review, plan, target and tenant |
| Worker | Executes only admitted bounded action; receipt binds original Run |
| Verify | Independent fresh comparison Run, same tenant/target, measured outcome |
| Learn | Durable outcome references both Runs and receipt; no automatic reuse without validation |
| GAMMA | Desktop views use same canonical identifiers and APIs |
| Observability | Correlation IDs and KPI definitions consistent across components |

Acceptance: demonstrate a multi-asset incident with shared identities across CMDB/Twin/Core/Workbench/GAMMA; verify cross-tenant rejection, stale graph rejection, evidence integrity, action admission, independent verification, restart readback and screenshot/KPI manifest. Include VMware, OpenStack, network, LB, firewall and application dependencies. Planned catalog entries must not appear as operational assets or executable actions.

A: unify desktop navigation and Workbench views. B: canonical data and graph mapping, AI context. C: API/runtime/persistence integration and migration compatibility. D: cross-component identity and end-to-end acceptance. CENTRAL: inventory current contracts, resolve conflicts, enforce single source of truth, integrate in bounded increments. Preserve HTTP delivery and existing safety gates.
