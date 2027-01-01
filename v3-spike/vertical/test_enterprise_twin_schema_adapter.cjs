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

process.stdout.write("ENTERPRISE_TWIN_SCHEMA_ADAPTER_PASS · 18 assertions\n");
