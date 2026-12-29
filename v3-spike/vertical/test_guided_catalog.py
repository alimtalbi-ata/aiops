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
from http_demo import server, ContainerLabHandler, HistoricalLabHandler
from http.server import ThreadingHTTPServer
from pathlib import Path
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
                    self.assertEqual(response.headers.get_content_type(), "text/javascript")
                    self.assertEqual(response.headers["Cache-Control"], "no-store")
                    self.assertIn(b"gx-catalog", response.read())
                with client.open(base + "/api/v1/enterprise-discovery", timeout=5) as response:
                    campaigns = json.load(response)["scenario_links_by_campaign"]
                self.assertEqual(campaigns, catalog_projection()["scenario_links_by_campaign"])
                for library in (v2, v3):
                    for row in campaigns[library.VERSION]:
                        name = row["scenario_id"]
                        with self.subTest(scenario=name):
                            submit({"campaign": library.VERSION, "scenario_id": name, "tick": 1})
                            batch = publish.call_args.args[0]
                            self.assertEqual(batch, library.batch(name, 1, model(1)["simulated_at"]))
                            self.assertEqual(len(batch), 4)
                            self.assertEqual(len(ingest(batch)["incidents"]), 1)
                self.assertEqual(publish.call_count, 24)
                valid = {"campaign": v3.VERSION, "scenario_id": "ESXI_HOST_DOWN", "tick": 1}
                for invalid in ({"tick": False}, {"tick": 10001}, {"scenario_id": "UNKNOWN"},
                                {"campaign": v2.VERSION}, {"extra": True}):
                    with self.assertRaises(HTTPError) as rejected:
                        submit({**valid, **invalid})
                    self.assertEqual(rejected.exception.code, 503)
                self.assertEqual(publish.call_count, 24)
            finally:
                http.shutdown()
                worker.join(5)

    def test_asset_profiles(self):
        # Real HTTP sockets on ephemeral loopback. Exercise the exact request
        # handlers, without enabling or starting the actual deployment profile.
        for handler in (ContainerLabHandler, HistoricalLabHandler):
            with self.subTest(profile=handler.__name__), ThreadingHTTPServer(("127.0.0.1", 0), handler) as http:
                worker = threading.Thread(target=http.serve_forever, daemon=True)
                worker.start()
                base = "http://127.0.0.1:%d" % http.server_port
                host = "127.0.0.1:18080" if handler is ContainerLabHandler else base.removeprefix("http://")
                client = build_opener(ProxyHandler({}))

                def read(path, headers=None):
                    return client.open(Request(base + path, headers=headers or {"Host": host}), timeout=5)

                try:
                    with read("/") as response:
                        page = response.read()
                        self.assertEqual(response.status, 200)
                        self.assertIn(b'id="overview-create" type="button" disabled', page)
                    if handler is ContainerLabHandler:
                        self.assertEqual(page.count(b'<script src="/operator-guide.js"></script>'), 1)
                        with read("/operator-guide.js") as response:
                            self.assertEqual(response.status, 200)
                            self.assertEqual(response.headers.get_content_type(), "text/javascript")
                            self.assertEqual(response.headers["Cache-Control"], "no-store")
                            self.assertEqual(response.read(), Path(__file__).with_name("operator-guide.js").read_bytes())
                        for headers in ({"Host": "invalid.local"}, {"Host": host, "Origin": "http://invalid.local"}):
                            with self.assertRaises(HTTPError) as rejected:
                                read("/operator-guide.js", headers)
                            self.assertEqual(rejected.exception.code, 403)
                        with patch("http_demo.Path.read_bytes", side_effect=FileNotFoundError):
                            with self.assertRaises(HTTPError) as rejected:
                                read("/operator-guide.js")
                            self.assertEqual(rejected.exception.code, 503)
                            self.assertEqual(json.load(rejected.exception)["policy"], "DENY")
                    else:
                        self.assertNotIn(b'<script src="/operator-guide.js"></script>', page)
                        with self.assertRaises(HTTPError) as rejected:
                            read("/operator-guide.js")
                        self.assertEqual(rejected.exception.code, 403)
                        with self.assertRaises(HTTPError) as rejected:
                            client.open(Request(base + "/api/v1/ingest/create", data=b"{}", headers={"Host": host, "Content-Type": "application/json"}), timeout=5)
                        self.assertEqual(rejected.exception.code, 403)
                finally:
                    http.shutdown()
                    worker.join(5)
