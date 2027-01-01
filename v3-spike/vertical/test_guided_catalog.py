"""Loopback GAMMA dispatch, seeded Twin graph, no writes to the persistence services."""
import json
import threading
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import build_opener, ProxyHandler, Request

from enterprise_catalog_contract import catalog_projection
from enterprise_clock import model
import enterprise_catalog_v2 as v2
import enterprise_datacenter_scenarios as v3
from http_demo import server
from ingestion_demo import ingest
from test_enterprise_datacenter_scenarios import graph


class GuidedCatalogTest(unittest.TestCase):
    def test_guided_inputs(self):
        twin = graph()
        raw = {"nodes": list(twin.nodes.values()), "edges": [
            {"source_id": a, "target_id": b, "relation_type": rel}
            for a, b, rel in twin.edges]}
        client = build_opener(ProxyHandler({}))
        with server(core_config=(18001, "unused", "unused"),
                    context_config=(18101, 18102, "NODE-CI-ROOT", "unused")) as http, \
                patch("http_demo.get", return_value=raw), \
                patch("http_demo.create_and_persist", return_value={"production_authorized": False}) as publish:
            worker = threading.Thread(target=http.serve_forever, daemon=True)
            worker.start()
            base = "http://127.0.0.1:%d" % http.server_port

            def submit(selection):
                request = Request(base + "/api/v1/ingest/create", data=json.dumps(selection).encode(),
                                  headers={"Origin": base, "Content-Type": "application/json"})
                with client.open(request, timeout=5) as response:
                    self.assertEqual(response.status, 200)

            try:
                with client.open(base + "/operator-guide.js", timeout=5) as response:
                    self.assertEqual(response.headers.get_content_type(), "application/javascript")
                    self.assertEqual(response.headers["Cache-Control"], "no-store")
                    self.assertIn(b"gx-catalog", response.read())
                with client.open(base + "/api/v1/enterprise-discovery", timeout=5) as response:
                    campaigns = json.load(response)["scenario_links_by_campaign"]
                self.assertEqual(campaigns, catalog_projection()["scenario_links_by_campaign"])
                self.assertEqual((len(campaigns[v2.VERSION]), len(campaigns[v3.VERSION])), (16, 27))
                expected_calls = len(campaigns[v2.VERSION]) + len(campaigns[v3.VERSION])
                for library in (v2, v3):
                    for row in campaigns[library.VERSION]:
                        name = row["scenario_id"]
                        with self.subTest(scenario=name):
                            submit({"campaign": library.VERSION, "scenario_id": name, "tick": 1})
                            batch = publish.call_args.args[0]
                            self.assertEqual(batch, library.batch(name, 1, model(1)["simulated_at"]))
                            self.assertEqual(len(batch), 4)
                            self.assertEqual(len(ingest(batch)["incidents"]), 1)
                self.assertEqual(publish.call_count, expected_calls)
                valid = {"campaign": v3.VERSION, "scenario_id": "ESXI_HOST_DOWN", "tick": 1}
                for invalid in ({"tick": False}, {"tick": 10001}, {"scenario_id": "UNKNOWN"},
                                {"campaign": v2.VERSION}, {"extra": True}):
                    with self.assertRaises(HTTPError) as rejected:
                        submit({**valid, **invalid})
                    self.assertEqual(rejected.exception.code, 503)
                self.assertEqual(publish.call_count, expected_calls)
            finally:
                http.shutdown()
                worker.join(5)
