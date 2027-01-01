"""Serialize the in-memory Enterprise Graph into the Twin adapter wire format.

This is shape conversion only. It does not authenticate the graph, establish
tenant/actor authority, or attest its provenance.
"""
from collections.abc import Sequence


def serialize_graph_for_twin(graph, *, run_id, incident_id, incident_roots):
    nodes_by_id = getattr(graph, "nodes", None)
    edges = getattr(graph, "edges", None)
    if not isinstance(nodes_by_id, dict) or not isinstance(edges, tuple):
        raise TypeError("expected an enterprise_context.Graph-like object")
    if not 1 <= len(nodes_by_id) <= 100 or len(edges) > 1000:
        raise ValueError("enterprise graph exceeds Twin adapter bounds")
    if not isinstance(run_id, str) or not run_id:
        raise ValueError("run_id is required")
    if not isinstance(incident_id, str) or not incident_id:
        raise ValueError("incident_id is required")
    if (not isinstance(incident_roots, Sequence) or isinstance(incident_roots, (str, bytes))
        or not 1 <= len(incident_roots) <= 100):
        raise ValueError("incident_roots must contain between 1 and 100 entries")

    nodes = []
    for key, node in sorted(nodes_by_id.items()):
        if not isinstance(node, dict) or node.get("node_id") != key:
            raise ValueError("enterprise graph node index is inconsistent")
        if not all(isinstance(node.get(field), str) and node[field] for field in ("node_id", "type", "name")):
            raise ValueError("enterprise graph node is incomplete")
        if len(node["node_id"]) > 100 or len(node["type"]) > 64 or len(node["name"]) > 256:
            raise ValueError("enterprise graph node field exceeds wire bounds")
        nodes.append({field: node[field] for field in ("node_id", "type", "name")})

    wire_edges = []
    for edge in edges:
        if not isinstance(edge, tuple) or len(edge) != 3 or not all(isinstance(part, str) and part for part in edge):
            raise ValueError("enterprise graph edge is malformed")
        if any(len(part) > 256 for part in edge):
            raise ValueError("enterprise graph edge field exceeds wire bounds")
        wire_edges.append(list(edge))

    roots = list(incident_roots)
    if not all(isinstance(root, str) and root for root in roots):
        raise ValueError("incident roots must be non-empty strings")

    return {
        "graph": {"nodes": nodes, "edges": wire_edges},
        "run_id": run_id,
        "incident_id": incident_id,
        "incident_roots": roots,
    }
