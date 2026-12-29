"""Desktop navigation regression on the real GAMMA HTML with no backend."""
import os
from pathlib import Path
import unittest

from capacity_learn_browser import open_telemetry, visit_operator_stage


class CapacityLearnNavigationTest(unittest.TestCase):
    def test_operator_stages_and_technical_menu(self):
        from playwright.sync_api import expect, sync_playwright

        html = Path(__file__).resolve().parents[1] / "vertical" / "operator.html"
        guide = html.with_name("operator-guide.js")
        fixture = "http://127.0.0.1:18080/"
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH"))
            page = browser.new_page(viewport={"width": 1920, "height": 1080})
            page.set_default_timeout(3000)
            unexpected = []
            guide_requests = 0

            def route(request):
                nonlocal guide_requests
                if request.request.url == fixture and request.request.method == "GET":
                    request.fulfill(path=html, content_type="text/html; charset=utf-8")
                elif request.request.url == fixture + "operator-guide.js" and request.request.method == "GET":
                    guide_requests += 1
                    request.fulfill(path=guide, content_type="text/javascript; charset=utf-8")
                elif request.request.url == fixture + "api/v1/ai-runtime/status" and request.request.method == "GET":
                    request.fulfill(status=503)
                else:
                    unexpected.append((request.request.method, request.request.url))
                    request.abort()

            page.route("**/*", route)
            page.goto(fixture)
            expect(page.locator("#overview-persisted")).to_be_visible()
            expect(page.locator("#ai-telemetry-read")).to_be_hidden()
            # Model only the DOM state after a verified Run has rendered.
            # The installed recipe independently verifies the actual receipts.
            page.evaluate("""() => {
                document.querySelector('#overview-identity').textContent = 'RUN-0123456789ABCDEF · DEMO';
                document.querySelector('#overview-content').hidden = false;
            }""")
            expect(page.locator('#ux-run')).to_have_text("RUN-0123456789ABCDEF")
            expect(page.locator("#overview-autonomy-read")).to_be_hidden()
            visit_operator_stage(page, 3, "#overview-autonomy-read")
            expect(page.locator("#overview-memory-read")).to_be_hidden()
            visit_operator_stage(page, 4, "#overview-memory-read")
            expect(page.locator("#overview-autonomy-read")).to_be_hidden()
            visit_operator_stage(page, 0, "#overview-persisted")
            expect(page.locator("#overview-memory-read")).to_be_hidden()
            open_telemetry(page)
            open_telemetry(page)  # Idempotent; an open disclosure stays open.
            expect(page.locator("#ai-telemetry-read")).to_be_visible()
            expect(page.locator('#ux-run')).to_have_text("RUN-0123456789ABCDEF")
            self.assertEqual(guide_requests, 1)
            assert unexpected == [], unexpected
            browser.close()


if __name__ == "__main__":
    unittest.main()
