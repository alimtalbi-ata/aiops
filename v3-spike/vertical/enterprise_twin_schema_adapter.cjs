"use strict";

// Explicit serialization boundary for the Python enterprise_context.Graph.
// This adapter normalizes shape only; it does not authenticate the producer,
// establish tenant authority, or prove that the supplied graph is genuine.

const { validateTwinInventory } = require("./twin_topology_contract.cjs");

// Formats are paired. Evidence binding is verified by the archive reader.
function validIdentifiers(run, incident) {
  return typeof run === "string" && typeof incident === "string" && (
    (/^RUN-CI-[0-9a-f]{16}$/.test(run) && /^INC-CI-[0-9a-f]{32}$/.test(incident)) ||
    (/^RUN-[A-F0-9]{16}$/.test(run) && /^INC-CI-INGEST-[0-9a-f]{32}$/.test(incident))
  );
}

function adaptEnterpriseGraph(input, { run_id, incident_id, incident_roots } = {}) {
  if (!input || typeof input !== "object" || Array.isArray(input) ||
      !Array.isArray(input.nodes) || input.nodes.length < 1 || input.nodes.length > 100 ||
      !Array.isArray(input.edges) || input.edges.length > 1000 ||
      !Array.isArray(incident_roots) || incident_roots.length < 1 ||
      !validIdentifiers(run_id, incident_id)) {
    throw new Error("invalid enterprise graph adapter input");
  }

  const nodes = input.nodes.map((node) => {
    if (!node || typeof node !== "object" || Array.isArray(node) ||
        typeof node.node_id !== "string" || typeof node.type !== "string" ||
        typeof node.name !== "string") {
      throw new Error("invalid enterprise node");
    }
    return { node_id: node.node_id, type: node.type, name: node.name };
  });

  const edges = input.edges.map((edge) => {
    const tuple = Array.isArray(edge) ? edge : [
      edge?.source_id, edge?.target_id, edge?.relation_type
    ];
    if (tuple.length !== 3 ||
        tuple.some((value) => typeof value !== "string" || value.length === 0)) {
      throw new Error("invalid enterprise edge");
    }
    return { source_id: tuple[0], target_id: tuple[1], relation_type: tuple[2] };
  });

  const inventory = {
    classification: "SYNTHETIC_ENTERPRISE_INVENTORY",
    production_authorized: false,
    operational_decision: "DENY",
    run_id,
    incident_id,
    nodes,
    edges,
    incident_roots
  };

  const validated = validateTwinInventory(inventory);
  return {
    schema_version: "AIOPS_ENTERPRISE_TWIN_ADAPTER_V1",
    run_id,
    incident_id,
    inventory,
    node_count: validated.nodes.size,
    edge_count: validated.edges.length,
    production_authorized: false,
    operational_decision: "DENY",
    causality_established: false
  };
}

module.exports = { adaptEnterpriseGraph };

// Optional stdin/stdout bridge used by the Python-to-Node integration test.
if (require.main === module) {
  let input = "";
  process.stdin.setEncoding("utf8");
  process.stdin.on("data", (chunk) => { input += chunk; });
  process.stdin.on("end", () => {
    try {
      const payload = JSON.parse(input);
      const result = adaptEnterpriseGraph(payload.graph, {
        run_id: payload.run_id,
        incident_id: payload.incident_id,
        incident_roots: payload.incident_roots
      });
      process.stdout.write(JSON.stringify(result));
    } catch (error) {
      process.stderr.write(String(error && error.message ? error.message : error) + "\\n");
      process.exitCode = 1;
    }
  });
}
