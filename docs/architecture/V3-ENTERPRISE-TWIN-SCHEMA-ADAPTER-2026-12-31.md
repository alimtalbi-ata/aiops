# AIOps V3 — Enterprise/Twin schema adapter (2026-12-31)

## Purpose

This change introduces an explicit, versioned adapter from the Python `enterprise_context.Graph` object, through a bounded JSON wire representation, to the read-only CommonJS Twin topology contract. The Python serializer and Node adapter are exercised together by a cross-language integration test.

The Python `Graph` implementation stores nodes in a dictionary (`Graph.nodes`, keyed by `node_id`) and edges in a tuple (`Graph.edges`). This PR now adds `enterprise_twin_wire.serialize_graph_for_twin`, a bounded shape serializer that emits node arrays and edge tuples in the adapter's JSON envelope. A Python integration test invokes the Node adapter through its stdin/stdout bridge and checks the resulting inventory counts and safety flags. This verifies serialization compatibility, not producer authenticity or authorization.

The adapter's accepted JSON wire representation is:

- `nodes`: array of 1–100 objects with `node_id` (≤100 characters), `type` (≤64 characters), and `name` (≤256 characters); additional fields such as `site` are discarded;
- `edges`: array of 0–1000 three-element tuples `[source_id, target_id, relation_type]`, or objects with those three named fields; each field is capped at 256 characters before serialization;
- `incident_roots`: array of 1–100 node IDs supplied separately by the caller.

The Python serializer rejects more than 100 nodes, 1,000 edges, or 100 incident roots before building the wire payload. The adapter converts edge tuples to typed edge objects, retains only the canonical node fields, adds explicit synthetic/deny metadata and delegates validation to `validateTwinInventory`. Empty node inventories and empty incident-root sets are rejected at this boundary. The Node unit tests exercise the JSON contract directly; the cross-language integration test instantiates `enterprise_context.Graph`, serializes it in Python, and sends the wire payload to the Node adapter.

## Safety boundary

- Input is treated as untrusted data and structurally validated.
- Run and incident identifiers are syntax-checked and echoed into the envelope; this does not authenticate their issuer or bind them to a server-owned tenant/actor grant.
- The adapter does not verify signatures, resolve Evidence references, authenticate a producer, or establish tenant authorization.
- The resulting envelope is synthetic, read-only, `operational_decision=DENY`, `production_authorized=false`; it is not an authorization token.
- A valid topological path is not causal evidence or proof of an outage.
- No HTTP, persistence, UI wiring, Policy, Worker, remediation, or LIVE integration is included.

## Qualification

The dedicated workflow runs Python 3.12 and Node 22, syntax checks, the existing Twin topology regression, adapter tests, and a Python-to-Node integration test. CI results must be evaluated against the exact PR head SHA. No local test execution is claimed by this document.

## Cross-branch GAMMA CMDB check

The adapter accepts two paired formats. It does not convert identifiers or accept mixed formats.

| Profile | Run | Incident |
| --- | --- | --- |
| CI | `RUN-CI-[0-9a-f]{16}` | `INC-CI-[0-9a-f]{32}` |
| CMDB | `RUN-[A-F0-9]{16}` | `INC-CI-INGEST-[0-9a-f]{32}` |

The twelve directed Datacenter dependencies come from the GAMMA seed. The contract still rejects unknown or reversed dependencies. A matching format alone cannot bind a Run to an incident.

Use two trusted checkouts. Set GAMMA to the absolute path of #1194 at 244ae11051af6c2368ca6fa6a56bd3b8ee425cfd and TWIN to the absolute path of this adapter checkout. Run from GAMMA so its graph, ingestion and archive modules take precedence. These checks are independent of the standalone adapter CI.

```bash
cd "$GAMMA/v3-spike/vertical" || exit 1
export PYTHONPATH="$TWIN/v3-spike/vertical"
python -B -m check_enterprise_twin_cmdb
python -B -m check_twin_cmdb_roundtrip
# Optional replay of existing complete LAB persistence reports
python -B -m check_enterprise_twin_cmdb --archives "$DC_REPORT" "$EXPANDED_REPORT"
```

The smoke generates 27 Datacenter and 16 Expanded incidents offline. The round trip writes temporary test reports, reloads them and checks rejection of swapped Run IDs. Archive mode reuses GAMMA cmdb_cases for consistency checks before projection. It does not write to the recorder, authenticate the source, publish messages or execute a worker. The #1198 Copilot session keys are separate from these CMDB reports. Do not infer an incident ID from a ticket number or Run alone.

## Follow-up

A future production integration must obtain run/incident/tenant/actor context from trusted server-side sources and verify signed provenance before passing any graph to this adapter. The new serializer is a deterministic shape conversion only; it does not authenticate the graph or authorize its caller.
