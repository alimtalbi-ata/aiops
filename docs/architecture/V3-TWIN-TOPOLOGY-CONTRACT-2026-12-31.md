# V3 Twin topology contract (isolated extraction)

## Purpose

This PR extracts the pure Twin topology and exposure-normalization rules used by the GAMMA guided operator explorer into a small CommonJS module with Node built-in tests.

## Included

- Validate the synthetic inventory envelope and its node, edge and incident-root references.
- Bound graph size (100 nodes, 1,000 edges), known node/relation types, unique node IDs, unique typed edges and known roots.
- Compute bounded (1–3 hop) undirected traversal over typed edges while preserving each edge's original direction and relation label.
- Compute a deterministic shortest topological path, or return `null` when no path exists within the requested bound.
- Normalize overlapping potential-exposure categories against the validated inventory, counting each node once while retaining all category labels.

## Explicit non-goals and safety

- No HTTP, database, persistence, authentication, tenant authorization or service identity.
- No outage detection, root-cause attribution, causal inference or claim of recovery.
- No Policy, HITL, Worker, remediation, host operation or LIVE authorization.
- No UI wiring in this PR. Existing GAMMA UI remains unchanged until a separate integration PR.
- The module expects the caller to validate the outer response envelope and bind the inventory/impact to the correct Run and incident. It does not authenticate those claims.

All outputs are topology-only or potential-exposure references. A path is not a causal chain; an exposure is not an observed outage.

## Verification

Run:

```sh
node v3-spike/vertical/test_twin_topology_contract.cjs
```

The test uses only Node.js built-ins and covers malformed inventories, duplicate edges, unknown roots, traversal bounds, reverse traversal, path direction and overlapping exposure categories.
