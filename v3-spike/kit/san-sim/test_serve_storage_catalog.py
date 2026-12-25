"""Narrow loopback viewer tests: only signed static assets, no mutation endpoints."""
import http.client
import json
import tempfile
import threading
import unittest
from pathlib import Path
from http.server import ThreadingHTTPServer
from serve_storage_catalog import handler_for
from gamma_storage_catalog import view
from multivendor_catalog import catalog

class ViewerTests(unittest.TestCase):
    def test_serves_only_two_static_resources(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "gamma-storage-catalog.html").write_text("<h1>Storage Demo</h1>")
            (root / "gamma-storage-view.json").write_text(json.dumps(view(catalog())))
            server = ThreadingHTTPServer(("127.0.0.1", 0), handler_for(root))
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                for path, code in (("/", 200), ("/gamma-storage-view.json", 200),
                                   ("/observed_source_timeline.html", 404),
                                   ("/not-found", 404), ("/../secrets", 404)):
                    with self.subTest(path=path):
                        connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=3)
                        connection.request("GET", path)
                        response = connection.getresponse()
                        self.assertEqual(response.status, code)
                        if code == 200:
                            self.assertEqual(response.getheader("Cache-Control"), "no-store")
                        response.read()
                        connection.close()
                for method in ("POST", "PUT", "DELETE"):
                    with self.subTest(method=method):
                        connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=3)
                        connection.request(method, "/")
                        response = connection.getresponse()
                        self.assertEqual(response.status, 405)
                        response.read()
                        connection.close()
            finally:
                server.shutdown()
                server.server_close()
                thread.join(timeout=3)

    def test_serves_validated_snapshot_after_file_change(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            html = root / "gamma-storage-catalog.html"
            html.write_text("<h1>Original validated view</h1>")
            view_path = root / "gamma-storage-view.json"
            original = json.dumps(view(catalog()))
            view_path.write_text(original)
            handler = handler_for(root)
            html.write_text("<h1>Untrusted replacement</h1>")
            view_path.write_text('{"scenarios":[]}')
            server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                for route, expected in (("/", b"Original validated view"),
                                        ("/gamma-storage-view.json", original.encode())):
                    connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=3)
                    connection.request("GET", route)
                    response = connection.getresponse()
                    self.assertEqual(response.status, 200)
                    body = response.read()
                    if route == "/":
                        self.assertIn(expected, body)
                        self.assertNotIn(b"Untrusted replacement", body)
                    else:
                        self.assertEqual(body, expected)
                    connection.close()
            finally:
                server.shutdown()
                server.server_close()
                thread.join(timeout=3)

    def test_optional_ontap_timeline(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "gamma-storage-catalog.html").write_text("<h1>Storage</h1>")
            (root / "gamma-storage-view.json").write_text(json.dumps(view(catalog())))
            timeline = root / "observed_source_timeline.html"
            original = b"<h1>ONTAP timeline</h1>"
            timeline.write_bytes(original)
            server = ThreadingHTTPServer(("127.0.0.1", 0), handler_for(root))
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                timeline.write_bytes(b"replacement")
                connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=3)
                try:
                    connection.request("GET", "/observed_source_timeline.html")
                    response = connection.getresponse()
                    self.assertEqual(response.status, 200)
                    self.assertEqual(response.getheader("Content-Type"), "text/html; charset=utf-8")
                    self.assertEqual(response.read(), original)
                finally:
                    connection.close()
            finally:
                server.shutdown()
                server.server_close()
                thread.join(timeout=3)

    def test_playback_requires_complete_regular_modules(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "gamma-storage-catalog.html").write_text("<h1>Storage</h1>")
            (root / "gamma-storage-view.json").write_text(json.dumps(view(catalog())))
            (root / "storage-playback.mjs").write_text("export {}")
            (root / "array-model.mjs").write_text("export {}")
            with self.assertRaises(ValueError):
                handler_for(root)
            (root / "nas-model.mjs").symlink_to(root / "array-model.mjs")
            with self.assertRaises(ValueError):
                handler_for(root)
            (root / "nas-model.mjs").unlink()
            (root / "nas-model.mjs").write_text("export {}")
            handler_for(root)

    def test_rejects_forged_view_before_bind(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "gamma-storage-catalog.html").write_text("<h1>Storage</h1>")
            original = view(catalog())
            for mutation in ("source", "coverage", "authority", "engine-binding"):
                with self.subTest(mutation=mutation):
                    doc = json.loads(json.dumps(original))
                    if mutation == "source":
                        doc["source_blob_sha"] = "0" * 40
                    elif mutation == "coverage":
                        doc["scenarios"].pop()
                    elif mutation == "engine-binding":
                        next(r for r in doc["scenarios"] if r["scenario"] == "quota-saturated")["simulator_scenario"] = "quota-saturated"
                    else:
                        doc["enterprise_evidence_qualified"] = True
                    (root / "gamma-storage-view.json").write_text(json.dumps(doc))
                    with self.assertRaises(ValueError):
                        handler_for(root)

    def test_rejects_missing_or_symlinked_assets(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "gamma-storage-catalog.html").write_text("ok")
            with self.assertRaises(ValueError):
                handler_for(root)
            (root / "gamma-storage-view.json").symlink_to(root / "gamma-storage-catalog.html")
            with self.assertRaises(ValueError):
                handler_for(root)

if __name__ == "__main__":
    unittest.main()
