"use strict";

const assert = require("node:assert/strict");
const {
  validateTwinInventory, directTwinRelations, shortestTwinPath, normalizeTwinImpact
} = require("./twin_topology_contract.cjs");

const node = (id, type = "application", name = id) => ({ node_id: "NODE-CI-" + id, type, name });
const edge = (a, b, relation_type = "depends_on") => ({
  source_id: "NODE-CI-" + a, target_id: "NODE-CI-" + b, relation_type
});
const inventoryPayload = (nodes, edges, roots = [nodes[0]?.node_id]) => ({
  classification: "SYNTHETIC_ENTERPRISE_INVENTORY",
  production_authorized: false, operational_decision: "DENY", nodes, edges, incident_roots: roots
});

const a = node("A", "asset"), b = node("B", "service"), c = node("C", "application"), d = node("D", "database");
const raw = inventoryPayload([a, b, c, d], [edge("A", "B", "hosts"), edge("C", "A", "depends_on"), edge("C", "D", "requires")], [a.node_id]);
const graph = validateTwinInventory(raw);

assert.equal(graph.nodes.size, 4);
assert.equal(graph.edges.length, 3);
assert.throws(() => validateTwinInventory({ ...raw, production_authorized: true }));
assert.throws(() => validateTwinInventory({ ...raw, operational_decision: "PASS" }));
assert.throws(() => validateTwinInventory({ ...raw, nodes: [...raw.nodes, a] }));
assert.throws(() => validateTwinInventory({ ...raw, nodes: [{ ...a, node_id: "bad" }] }));
assert.throws(() => validateTwinInventory({ ...raw, nodes: [{ ...a, type: "unknown" }] }));
assert.throws(() => validateTwinInventory({ ...raw, edges: [...raw.edges, edge("A", "Z")] }));
assert.throws(() => validateTwinInventory({ ...raw, edges: [...raw.edges, edge("A", "B")] }));
assert.throws(() => validateTwinInventory({ ...raw, edges: [edge("A", "D", "hosts")] }));
assert.throws(() => validateTwinInventory({ ...raw, edges: [edge("B", "C", "member_of")] }));
assert.throws(() => validateTwinInventory({ ...raw, incident_roots: ["NODE-CI-MISSING"] }));
assert.throws(() => validateTwinInventory({ ...raw, incident_roots: [a.node_id, a.node_id] }));
assert.throws(() => validateTwinInventory({ ...raw, edges: Array(1001).fill(edge("A", "B")) }));

// Traversal is bidirectional for discovery: both edges incident to A are in depth 1.
assert.equal(directTwinRelations(graph, a.node_id, 1).length, 2);
assert.equal(directTwinRelations(graph, a.node_id, 2).length, 3);
assert.equal(directTwinRelations(graph, a.node_id, 3).length, 3);
assert.throws(() => directTwinRelations(graph, a.node_id, 0));
assert.throws(() => directTwinRelations(graph, a.node_id, 4));
assert.throws(() => directTwinRelations(graph, "NODE-CI-MISSING", 1));

const path = shortestTwinPath(graph, a.node_id, d.node_id, 3);
assert.deepEqual(path.map(step => [step.source, step.target, step.relation]), [
  ["NODE-CI-A", "NODE-CI-B", "hosts"],
  ["NODE-CI-A", "NODE-CI-C", "depends_on"],
  ["NODE-CI-C", "NODE-CI-D", "requires"]
]);
assert.equal(shortestTwinPath(graph, a.node_id, d.node_id, 2), null);
assert.deepEqual(shortestTwinPath(graph, a.node_id, a.node_id, 1), []);
assert.throws(() => shortestTwinPath(graph, a.node_id, d.node_id, 4));

const reverse = shortestTwinPath(graph, d.node_id, a.node_id, 3);
assert.equal(reverse.length, 3);
assert.equal(reverse[0].from, d.node_id);
assert.equal(reverse[0].source, "NODE-CI-C");
assert.equal(reverse[0].target, d.node_id);

const exposure = normalizeTwinImpact({
  assets: [{ node_id: a.node_id, name: a.name, type: a.type }],
  application_hosts: [{ node_id: a.node_id, name: a.name, type: a.type }],
  applications: [{ node_id: b.node_id, name: b.name }]
}, graph);
assert.deepEqual(exposure, [
  { id: a.node_id, name: a.name, kinds: ["assets", "application_hosts"] },
  { id: b.node_id, name: b.name, kinds: ["applications"] }
]);
assert.deepEqual(normalizeTwinImpact({ empty: [] }, graph), []);
assert.throws(() => normalizeTwinImpact({ assets: [a, a] }, graph));
assert.throws(() => normalizeTwinImpact({ assets: [{ ...a, name: "spoofed" }] }, graph));
assert.throws(() => normalizeTwinImpact({ assets: [{ ...a, type: "database" }] }, graph));
assert.throws(() => normalizeTwinImpact({ assets: [{ ...a, node_id: "NODE-CI-FOREIGN" }] }, graph));
assert.throws(() => normalizeTwinImpact({ assets: null }, graph));
assert.throws(() => normalizeTwinImpact(null, graph));
assert.throws(() => normalizeTwinImpact([], graph));
assert.throws(() => normalizeTwinImpact(Object.fromEntries(
  Array.from({ length: 33 }, (_, i) => ["kind" + i, []])
), graph));

console.log("TWIN_TOPOLOGY_CONTRACT_PASS · 35 assertions");
