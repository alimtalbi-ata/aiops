"""Run the retained capture bridge on Chromium with intercepted GLPI HTML.

Real receipt bytes, synthetic DOM. No network request reaches a GLPI service.
"""
import hashlib
from importlib import import_module
import json
from pathlib import Path
import struct
import unittest
import zipfile

from playwright.sync_api import sync_playwright

ARCHIVE_SHA = "96d6a3495c97fb42fe70db12f3ace5faf32bbe417b12bf932f92b96192c1d054"
ORIGIN = "http://127.0.0.1:18081"
RUN = "RUN-5F047D01265A4697"
INCIDENT = "INC-N8N-LAB-VCENTER_API_DOWN-INSTALLED1"


class BrowserFixture(unittest.TestCase):
    def test_exact_receipts_wrong_screens_and_no_write(self):
        import os
        archive = Path(os.environ["GLPI_PROOF_ZIP"])
        self.assertEqual(hashlib.sha256(archive.read_bytes()).hexdigest(), ARCHIVE_SHA)
        with zipfile.ZipFile(archive) as z:
            self.assertIsNone(z.testzip())
            def get(suffix):
                entries = [n for n in z.namelist() if n.endswith(suffix)]
                self.assertEqual(len(entries), 1)
                return z.read(entries[0])
            intake = get("n8n-installed-intake.json")
            ticket = get("glpi-installed-ticket.json")
        daemon = json.loads(intake)["receiver_daemon"]
        capture = import_module("full-enterprise-retained-glpi-browser").capture_retained_page
        valid = (f"<h1>[SYNTHETIC] VCENTER_API_DOWN — {RUN}</h1><p>{RUN} {INCIDENT}</p>"
                 "<p>Core status: CREATED</p><p>Operational decision: DENY</p>"
                 "<p>Root cause: UNKNOWN</p><p>No Worker execution or recovery established</p>")
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            context = browser.new_context(viewport={"width":1920,"height":1080}, service_workers="block")
            page = context.new_page()
            seen = []
            fault = None

            def fulfill(route):
                req = route.request
                seen.append((req.method, req.url))
                if not req.url.startswith(ORIGIN + "/"):
                    route.abort()
                    return
                if req.url.endswith("?id=1"):
                    if fault == "redirect":
                        route.fulfill(status=302, headers={"Location":"/login"})
                        return
                    body = valid.replace("Root cause: UNKNOWN", "Root cause: CONFIRMED") if fault == "cause" else valid
                    if fault == "login":
                        body += '<input type="password">'
                    body += "<script>fetch('/unexpected-write',{method:'POST'}).catch(()=>{})</script>"
                else:
                    body = "<p>Synthetic browser fixture, not a live GLPI ticket</p>"
                route.fulfill(status=200, content_type="text/html; charset=UTF-8", body=body)

            context.route("**/*", fulfill)
            page.goto(ORIGIN + "/")
            png, receipt = capture(page, intake, ticket, daemon, RUN)
            self.assertIs(receipt["capture_performed"], True)
            self.assertIs(receipt["live_rest_readback_performed"], False)
            self.assertEqual(receipt["ticket_id"], 1)
            self.assertEqual(struct.unpack(">II", png[16:24]), (1920,1080))
            for fault in ("cause", "login", "redirect"):
                with self.subTest(fault=fault):
                    page.goto(ORIGIN + "/")
                    with self.assertRaises(ValueError):
                        capture(page, intake, ticket, daemon, RUN)
            self.assertFalse(any(method == "POST" for method, _ in seen))
            browser.close()
