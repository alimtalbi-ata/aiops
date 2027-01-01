# AIOps V3 — Enterprise/Twin schema adapter (2026-12-31)

## Purpose

This change introduces an explicit, versioned serialization adapter between the shape emitted by the Python `enterprise_context.Graph` and the read-only CommonJS Twin topology contract.

The Python graph serialization accepted here is:

- `nodes`: array of 1–100 objects with `node_id`, `type`, `name` (additional fields such as `site` are discarded);
- `edges`: array of 0–1000 three-element tuples `[source_id, target_id, relation_type]`, or objects with those three named fields;
- `incident_roots`: 1 or more node IDs supplied separately by the caller.

The adapter converts tuples to typed edge objects, retains only the canonical node fields, adds explicit synthetic/deny metadata and delegates validation to `validateTwinInventory`. Empty node inventories and empty incident-root sets are rejected at this boundary.

## Safety boundary

- Input is treated as untrusted data and structurally validated.
- Run and incident identifiers are syntax-checked and echoed into the envelope; this does not authenticate their issuer or bind them to a server-owned tenant/actor grant.
- The adapter does not verify signatures, resolve Evidence references, authenticate a producer, or establish tenant authorization.
- The resulting envelope is synthetic, read-only, `operational_decision=DENY`, `production_authorized=false`; it is not an authorization token.
- A valid topological path is not causal evidence or proof of an outage.
- No HTTP, persistence, UI wiring, Policy, Worker, remediation, or LIVE integration is included.

## Qualification

The dedicated Node 22 workflow runs syntax checks, the existing Twin topology regression, and adapter tests. CI results must be evaluated against the exact PR head SHA. No local test execution is claimed by this document.

## Follow-up

A future integration must obtain run/incident/tenant/actor context from trusted server-side sources and verify signed provenance before passing any graph to this adapter. Cross-language callers must agree on this serialized shape explicitly; this adapter does not directly import or execute the Python class.
