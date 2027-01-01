import json
import subprocess
import unittest
from pathlib import Path

from enterprise_context import Graph, P, ROOT, CHILD
from enterprise_twin_wire import serialize_graph_for_twin


RUN = "RUN-CI-0000000000000001"
INCIDENT = "INC-CI-00000000000000000000000000000001"


def enterprise_graph():
    nodes = [
        {"node_id": P + "COMPANY", "type": "enterprise", "name": "Company", "site": None},
        {"node_id": P + "SITE-PAR", "type": "site", "name": "Paris", "site": "PAR"},
        {"node_id": P + "INFRA-PAR", "type": "infrastructure", "name": "Paris infra", "site": "PAR"},
        {"node_id": P + "ASSET-PAR", "type": "asset", "name": "Paris asset", "site": "PAR"},
        {"node_id": ROOT, "type": "service", "name": "Root service", "site": None},
        {"node_id": CHILD, "type": "service", "name": "Child service", "site": None},
    ]
    edges = [
        {"source_id": P + "COMPANY", "target_id": P + "SITE-PAR", "relation_type": "contains"},
        {"source_id": P + "SITE-PAR", "target_id": P + "INFRA-PAR", "relation_type": "contains"},
        {"source_id": P + "INFRA-PAR", "target_id": P + "ASSET-PAR", "relation_type": "contains"},
        {"source_id": P + "ASSET-PAR", "target_id": ROOT, "relation_type": "hosts"},
    ]
    return Graph({"nodes": nodes, "edges": edges})


class EnterpriseTwinWireIntegrationTest(unittest.TestCase):
    def test_python_graph_serializes_and_node_adapter_accepts_wire_payload(self):
        graph = enterprise_graph()
        payload = serialize_graph_for_twin(
            graph, run_id=RUN, incident_id=INCIDENT, incident_roots=[ROOT]
        )
        adapter = Path(__file__).with_name("enterprise_twin_schema_adapter.cjs")
        completed = subprocess.run(
            ["node", str(adapter)],
            input=json.dumps(payload),
            text=True,
            capture_output=True,
            check=True,
        )
        result = json.loads(completed.stdout)
        self.assertEqual(result["node_count"], len(graph.nodes))
        self.assertEqual(result["edge_count"], len(graph.edges))
        self.assertIn(P + "ASSET-PAR", {node["node_id"] for node in result["inventory"]["nodes"]})
        self.assertEqual(result["run_id"], RUN)
        self.assertEqual(result["incident_id"], INCIDENT)
        self.assertFalse(result["production_authorized"])
        self.assertEqual(result["operational_decision"], "DENY")

    def test_rejects_graph_over_edge_limit_before_serialization(self):
        graph = enterprise_graph()
        graph.edges = tuple(list(graph.edges) + [graph.edges[0]] * 997)
        with self.assertRaises(ValueError):
            serialize_graph_for_twin(
                graph, run_id=RUN, incident_id=INCIDENT, incident_roots=[ROOT]
            )

    def test_rejects_too_many_incident_roots(self):
        graph = enterprise_graph()
        with self.assertRaises(ValueError):
            serialize_graph_for_twin(
                graph, run_id=RUN, incident_id=INCIDENT,
                incident_roots=[ROOT] * 101
            )

    def test_rejects_oversized_node_name_before_serialization(self):
        graph = enterprise_graph()
        graph.nodes[ROOT]["name"] = "x" * 257
        with self.assertRaises(ValueError):
            serialize_graph_for_twin(
                graph, run_id=RUN, incident_id=INCIDENT, incident_roots=[ROOT]
            )

    def test_rejects_oversized_edge_field_before_serialization(self):
        graph = enterprise_graph()
        graph.edges = ((graph.edges[0][0], "x" * 257, graph.edges[0][2]),)
        with self.assertRaises(ValueError):
            serialize_graph_for_twin(
                graph, run_id=RUN, incident_id=INCIDENT, incident_roots=[ROOT]
            )

    def test_rejects_inconsistent_graph_node_index(self):
        graph = enterprise_graph()
        graph.nodes[P + "COMPANY"]["node_id"] = "NODE-CI-OTHER"
        with self.assertRaises(ValueError):
            serialize_graph_for_twin(
                graph, run_id=RUN, incident_id=INCIDENT, incident_roots=[ROOT]
            )


if __name__ == "__main__":
    unittest.main()
