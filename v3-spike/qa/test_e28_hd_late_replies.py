"""Early, isolated Chromium proof of the restored E28 late-reply fence.

Navigation catalogue/context and Core are synthetic fixtures; the two Verify/Learn
GETs use the real GAMMA handler and immutable restored SQLite. No Worker or model.
The full E28 recipe on fresh receipts remains mandatory.
"""
from pathlib import Path
import runpy
import tempfile
from threading import Thread
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright
from test_e28_hd_fixture_set import episode, WRAPPER, server
from copilot_context import answer
from check_autonomous_verify_hd import inspect_late_replies, inspect_partial


class LateReplies(unittest.TestCase):
    def test_restored_200_and_503_across_a_b_a(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            pos, p = episode(root / "source-positive")
            neg, n = episode(root / "source-negative", negative=True)
            dest = root / "restored"
            dest.mkdir()
            clocks = runpy.run_path(WRAPPER)["fixtures"](pos, neg, p, n, dest)
            before = [c.path.read_bytes() for c in clocks]
            original, comparison = (n["verification"][key] for key in
                                    ("original_run_id", "comparison_run_id"))
            identities = {original: "INC-CI-INGEST-"+"c"*32,
                          comparison: "INC-CI-INGEST-"+"d"*32}
            catalog = {"production_authorized": False, "operational_decision": "DENY",
                       "classification": "SYNTHETIC_GAMMA_INCIDENT_CATALOG",
                       "tenant_acl_qualified": False, "bounded": True, "limit": 50,
                       "truncated": False, "items": [
                           {"run_id": rid, "incident_id": iid, "mode": "DEMO",
                            "status": "CREATED", "severity": "P2",
                            "created_at": "2026-01-01T10:00:00Z"}
                           for rid, iid in identities.items()]}

            def context(rid):
                core = {"classification": "SYNTHETIC_CANONICAL_RUN",
                        "production_authorized": False, "tenant_acl_qualified": False,
                        "policy": "DENY", "rca": "UNKNOWN",
                        "run": {"run_id": rid, "incident_id": identities[rid],
                                "mode": "DEMO", "status": "CREATED"}}
                details = {"classification": "SYNTHETIC_LAB_CONTEXT", "run_id": rid,
                           "production_authorized": False, "tenant_acl_qualified": False,
                           "policy": "DENY", "rca": "UNKNOWN",
                           "affected": [{"node_id": "NODE-CI-ROOT", "depth": 0}],
                           "evidence": [{"evidence_id": "E1", "payload_hash": "a"*64},
                                        {"evidence_id": "E2", "payload_hash": "b"*64}]}
                return {"core": core, "context": details, "copilot": answer(core, details),
                        "binding": "VERIFIED_DYNAMIC_LAB_NODE",
                        "production_authorized": False}

            def core(_port, _token, rid):
                return {"run": {"run_id": rid, "mode": "DEMO"},
                        "production_authorized": False}

            with sync_playwright() as pw:
                browser = pw.chromium.launch()
                try:
                    for status, clock in ((200, clocks[1]), (503, clocks[2])):
                        with self.subTest(verify_status=status):
                            with server(core_config=(18110, "a"*64, original),
                                        enterprise_clock=clock) as http, patch(
                                            "http_demo.read_run", side_effect=core):
                                thread = Thread(target=http.serve_forever)
                                thread.start()
                                origin = f"http://127.0.0.1:{http.server_port}"
                                page = browser.new_page(viewport={"width": 1920, "height": 1080},
                                                        service_workers="block")
                                mutations, errors, events = [], [], []

                                def guard(route):
                                    request = route.request
                                    if request.method not in ("GET", "HEAD"):
                                        mutations.append(request.method)
                                        route.abort()
                                    elif not request.url.startswith(origin + "/"):
                                        route.abort()
                                    else:
                                        route.continue_()

                                def trace(kind, obj):
                                    path = urlsplit(obj.url).path
                                    if path in ("/api/v1/autonomous-progress",
                                                "/api/v1/resolution-memory"):
                                        events.append((kind, path, getattr(obj, "status", None)))

                                try:
                                    page.set_default_timeout(10000)
                                    page.route("**/*", guard)
                                    page.route("**/api/v1/incident-catalog",
                                               lambda route: route.fulfill(json=catalog))
                                    page.route("**/api/v1/incident-context/dynamic?*",
                                               lambda route: route.fulfill(json=context(
                                                   original if original in route.request.url
                                                   else comparison)))
                                    page.on("pageerror", lambda error: errors.append(str(error)))
                                    for kind in ("response", "requestfinished", "requestfailed"):
                                        page.on(kind, lambda obj, kind=kind: trace(kind, obj))
                                    self.assertEqual(page.goto(origin + "/").status, 200)
                                    page.locator("#overview-persisted-refresh").click()
                                    if status == 503:
                                        inspect_partial(page, original, None)
                                    events.clear()
                                    inspect_late_replies(page, original, comparison, status)
                                    self.assertIn(("response", "/api/v1/autonomous-progress", status), events)
                                    self.assertIn(("response", "/api/v1/resolution-memory", 200), events)
                                    for endpoint in ("/api/v1/autonomous-progress",
                                                     "/api/v1/resolution-memory"):
                                        self.assertIn(("requestfinished", endpoint, None), events)
                                    self.assertFalse(any(kind == "requestfailed" for kind, _, _ in events))
                                    self.assertEqual(mutations, [])
                                    self.assertEqual(errors, [])
                                    self.assertTrue(page.evaluate("document.documentElement.scrollWidth <= innerWidth"))
                                finally:
                                    page.close()
                                    http.shutdown()
                                    thread.join(5)
                finally:
                    browser.close()
            self.assertEqual([c.path.read_bytes() for c in clocks], before)


if __name__ == "__main__":
    unittest.main()
