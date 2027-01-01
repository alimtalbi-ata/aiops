"use strict";

// Pure, read-only Twin topology contract. This module does not fetch, persist,
// infer causality, establish an outage, authorize an action, or enable LIVE.

const NODE_TYPES = new Set([
  "enterprise", "site", "infrastructure", "asset", "service", "application",
  "user_group", "user", "network", "compute", "database", "storage", "identity",
  "endpoint", "container_platform", "container", "registry", "dns", "load_balancer",
  "firewall", "certificate", "cache", "message_broker", "backup", "object_storage",
  "vpn", "esxi_host", "nova_compute", "virtual_network", "san_path", "nas_share",
  "object_pool", "site_power", "ups", "pdu", "power_supply", "cooling",
  "san_volume", "san_controller", "san_fabric", "nas_node", "nas_volume",
  "object_endpoint", "object_bucket"
]);
const RELATION_TYPES = new Set([
  "contains", "hosts", "depends_on", "uses", "member_of", "depends", "requires", "uses_device"
]);
const NODE_ID = /^NODE-CI-[A-Z0-9-]{1,92}$/;

const RELATION_ENDPOINTS = {
  contains: new Set([
    "enterprise|site", "site|infrastructure", "infrastructure|asset",
    ...[...NODE_TYPES].filter(type => !["enterprise", "site", "infrastructure", "asset", "service", "application", "user_group", "user"].includes(type))
      .map(type => "infrastructure|" + type)
  ]),
  hosts: new Set(["asset|service"]),
  depends_on: new Set(["application|service", "application|asset"]),
  uses: new Set(["user_group|application", "user|application"]),
  member_of: new Set(["user|user_group"]),
  depends: new Set(["service|service"]),
  requires: new Set([
    "asset|compute", "compute|network", "network|network",
    "application|database", "database|storage", "application|identity",
    ...[..."container_platform container registry dns load_balancer firewall certificate cache message_broker backup object_storage vpn esxi_host nova_compute virtual_network san_path nas_share object_pool site_power ups pdu power_supply cooling san_volume san_controller san_fabric nas_node nas_volume object_endpoint object_bucket".split(" ")]
      .map(type => "application|" + type),
    "container|container_platform", "container|registry",
    "load_balancer|dns", "load_balancer|firewall", "firewall|network",
    "message_broker|compute", "vpn|network", "backup|object_storage",
    "object_storage|storage",
    // Directed dependencies from kit/poc-seed-datacenter.sql.
    "ups|site_power", "pdu|ups", "power_supply|pdu",
    "esxi_host|power_supply", "esxi_host|cooling",
    "san_path|san_volume", "san_path|san_controller", "san_path|san_fabric",
    "nas_share|nas_node", "nas_share|nas_volume",
    "object_bucket|object_endpoint", "object_bucket|object_pool"
  ]),
  uses_device: new Set(["user|endpoint"])
};


function validateTwinInventory(payload) {
  if (!payload || payload.classification !== "SYNTHETIC_ENTERPRISE_INVENTORY" ||
      payload.production_authorized !== false || payload.operational_decision !== "DENY" ||
      !Array.isArray(payload.nodes) || payload.nodes.length > 100 ||
      !Array.isArray(payload.edges) || payload.edges.length > 1000 ||
      !Array.isArray(payload.incident_roots)) {
    throw new Error("unverified inventory");
  }

  const nodes = new Map();
  for (const node of payload.nodes) {
    if (!node || typeof node.node_id !== "string" || !NODE_ID.test(node.node_id) ||
        nodes.has(node.node_id) || !NODE_TYPES.has(node.type) ||
        typeof node.name !== "string" || node.name.length < 1 || node.name.length > 256) {
      throw new Error("invalid node");
    }
    nodes.set(node.node_id, node);
  }

  const edges = [];
  const seen = new Set();
  for (const edge of payload.edges) {
    if (!edge || !nodes.has(edge.source_id) || !nodes.has(edge.target_id) ||
        !RELATION_TYPES.has(edge.relation_type) ||
        !RELATION_ENDPOINTS[edge.relation_type]?.has(nodes.get(edge.source_id).type + "|" + nodes.get(edge.target_id).type)) {
      throw new Error("invalid edge");
    }
    const key = JSON.stringify([edge.source_id, edge.target_id, edge.relation_type]);
    if (seen.has(key)) throw new Error("duplicate edge");
    seen.add(key);
    edges.push(edge);
  }

  if (new Set(payload.incident_roots).size !== payload.incident_roots.length ||
      !payload.incident_roots.every(id => nodes.has(id))) {
    throw new Error("invalid root");
  }
  return { nodes, edges };
}

function directTwinRelations(graph, root, depth = 1) {
  if (!graph || !(graph.nodes instanceof Map) || !Array.isArray(graph.edges) ||
      !graph.nodes.has(root)) throw new Error("unknown root");
  if (!Number.isInteger(depth) || depth < 1 || depth > 3) {
    throw new Error("invalid relationship depth");
  }

  const distance = new Map([[root, 0]]);
  const queue = [root];
  for (let i = 0; i < queue.length; i++) {
    const current = queue[i];
    const level = distance.get(current);
    if (level >= depth) continue;
    for (const edge of graph.edges) {
      const next = edge.source_id === current ? edge.target_id :
        edge.target_id === current ? edge.source_id : null;
      if (next && !distance.has(next)) {
        distance.set(next, level + 1);
        queue.push(next);
      }
    }
  }
  return graph.edges.filter(edge =>
    distance.has(edge.source_id) && distance.has(edge.target_id) &&
    Math.min(distance.get(edge.source_id), distance.get(edge.target_id)) < depth
  );
}

function shortestTwinPath(graph, root, target, depth) {
  if (!graph || !(graph.nodes instanceof Map) || !Array.isArray(graph.edges) ||
      !graph.nodes.has(root) || !graph.nodes.has(target) ||
      !Number.isInteger(depth) || depth < 1 || depth > 3) {
    throw new Error("invalid path scope");
  }

  const visited = new Map([[root, { steps: [] }]]);
  const queue = [root];
  const edges = [...graph.edges].sort((a, b) =>
    JSON.stringify([a.source_id, a.target_id, a.relation_type]).localeCompare(
      JSON.stringify([b.source_id, b.target_id, b.relation_type])
    )
  );

  for (let i = 0; i < queue.length; i++) {
    const id = queue[i];
    const steps = visited.get(id).steps;
    if (id === target) return steps;
    if (steps.length >= depth) continue;
    for (const edge of edges) {
      const next = edge.source_id === id ? edge.target_id :
        edge.target_id === id ? edge.source_id : null;
      if (next && !visited.has(next)) {
        visited.set(next, {
          steps: [...steps, {
            from: id, to: next,
            source: edge.source_id, target: edge.target_id,
            relation: edge.relation_type
          }]
        });
        queue.push(next);
      }
    }
  }
  return null;
}

function normalizeTwinImpact(exposure, inventory) {
  if (!exposure || typeof exposure !== "object" || Array.isArray(exposure) ||
      !inventory || !(inventory.nodes instanceof Map)) {
    throw new Error("invalid exposure");
  }

  const categories = Object.entries(exposure);
  const entries = new Map();
  if (categories.length > 32) throw new Error("too many categories");

  for (const [kind, nodes] of categories) {
    if (!kind.trim() || kind.length > 80 || !Array.isArray(nodes) || nodes.length > 100) {
      throw new Error("invalid category");
    }
    const seen = new Set();
    for (const node of nodes) {
      const known = inventory.nodes.get(node?.node_id);
      if (!known || typeof node.name !== "string" || node.name !== known.name ||
          seen.has(node.node_id) ||
          (node.type !== undefined && node.type !== known.type)) {
        throw new Error("invalid inventory reference");
      }
      seen.add(node.node_id);
      if (!entries.has(node.node_id)) {
        entries.set(node.node_id, { id: node.node_id, name: known.name, kinds: [] });
      }
      entries.get(node.node_id).kinds.push(kind);
    }
  }
  return [...entries.values()];
}

module.exports = {
  NODE_TYPES, RELATION_TYPES, RELATION_ENDPOINTS,
  validateTwinInventory, directTwinRelations, shortestTwinPath, normalizeTwinImpact
};
