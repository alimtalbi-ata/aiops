"use strict";

const assert = require("node:assert/strict");
const { adaptEnterpriseGraph } = require("./enterprise_twin_schema_adapter.cjs");

const RUN = "RUN-CI-0000000000000001";
const INCIDENT = "INC-CI-00000000000000000000000000000001";

function graph() {
  return {
    nodes: [
      { node_id: "NODE-CI-COMPANY", type: "enterprise", name: "Synthetic company", site: null },
      { node_id: "NODE-CI-SITE", type: "site", name: "Synthetic site", site: "PAR" },
      { node_id: "NODE-CI-INFRA", type: "infrastructure", name: "Synthetic infra", site: "PAR" },
      { node_id: "NODE-CI-ASSET", type: "asset", name: "Synthetic asset", site: "PAR" },
      { node_id: "NODE-CI-ROOT", type: "service", name: "Synthetic service", site: "PAR" }
    ],
    edges: [
      ["NODE-CI-COMPANY", "NODE-CI-SITE", "contains"],
      ["NODE-CI-SITE", "NODE-CI-INFRA", "contains"],
      ["NODE-CI-INFRA", "NODE-CI-ASSET", "contains"],
      ["NODE-CI-ASSET", "NODE-CI-ROOT", "hosts"]
    ]
  };
}

function adapt(input = graph(), options = {}) {
  return adaptEnterpriseGraph(input, {
    run_id: RUN, incident_id: INCIDENT,
    incident_roots: ["NODE-CI-ROOT"], ...options
  });
}

const result = adapt();
assert.equal(result.schema_version, "AIOPS_ENTERPRISE_TWIN_ADAPTER_V1");
assert.equal(result.node_count, 5);
assert.equal(result.edge_count, 4);
assert.equal(result.inventory.classification, "SYNTHETIC_ENTERPRISE_INVENTORY");
assert.equal(result.inventory.edges[3].relation_type, "hosts");
assert.equal(result.production_authorized, false);
assert.equal(result.operational_decision, "DENY");
assert.equal(result.causality_established, false);

assert.throws(() => adapt({ ...graph(), edges: [["NODE-CI-ASSET", "NODE-CI-ROOT"]] }));
assert.throws(() => adapt({ ...graph(), edges: [["NODE-CI-ASSET", "NODE-CI-ROOT", "hosts"], ["NODE-CI-ASSET", "NODE-CI-ROOT", "hosts"]] }));
assert.throws(() => adapt({ ...graph(), edges: [["NODE-CI-ASSET", "NODE-CI-ROOT", "contains"]] }));
assert.throws(() => adapt({ ...graph(), nodes: [...graph().nodes, graph().nodes[0]] }));
assert.throws(() => adapt(graph(), { run_id: "RUN-CI-bad" }));
assert.throws(() => adapt(graph(), { incident_id: "INC-CI-bad" }));
assert.throws(() => adapt(graph(), { incident_roots: ["NODE-CI-MISSING"] }));
assert.throws(() => adapt({ nodes: [], edges: [] }, { incident_roots: [] }));
assert.throws(() => adapt(graph(), { incident_roots: [] }));
assert.throws(() => adapt({ ...graph(), nodes: [] }, { incident_roots: ["NODE-CI-ROOT"] }));

const cmdb = { run_id: "RUN-ABCDEF0123456789", incident_id: "INC-CI-INGEST-" + "a".repeat(32) };
const projected = adapt(graph(), cmdb);
assert.equal(projected.inventory.run_id, cmdb.run_id);
assert.equal(projected.inventory.incident_id, cmdb.incident_id);
assert.throws(() => adapt(graph(), { run_id: cmdb.run_id }));
assert.throws(() => adapt(graph(), { incident_id: cmdb.incident_id }));
assert.throws(() => adapt(graph(), { ...cmdb, run_id: "RUN-abcdef0123456789" }));
assert.throws(() => adapt(graph(), { ...cmdb, incident_id: cmdb.incident_id.toUpperCase() }));

const dependencies = {
  ups: ["site_power"], pdu: ["ups"], power_supply: ["pdu"],
  esxi_host: ["power_supply", "cooling"],
  san_path: ["san_volume", "san_controller", "san_fabric"],
  nas_share: ["nas_node", "nas_volume"],
  object_bucket: ["object_endpoint", "object_pool"]
};
for (const [source, targets] of Object.entries(dependencies)) {
  for (const target of targets) {
    const nodes = [source, target].map((type, i) => ({
      type, name: type, node_id: i ? "NODE-CI-TARGET" : "NODE-CI-ROOT"
    }));
    const [a, b] = nodes.map(node => node.node_id);
    assert.equal(adapt({ nodes, edges: [[a, b, "requires"]] }, cmdb).edge_count, 1);
    assert.throws(() => adapt({ nodes, edges: [[b, a, "requires"]] }, cmdb), /invalid edge/);
    assert.throws(() => adapt({ nodes, edges: [[a, b, "unknown"]] }, cmdb), /invalid edge/);
  }
}

process.stdout.write("ENTERPRISE_TWIN_SCHEMA_ADAPTER_PASS · 60 assertions\n");
