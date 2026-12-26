"""Source LAB HTTP/Chromium qualification; no Docker, Core or physical storage."""
import argparse
import json
import os
import sys
from pathlib import Path
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from threading import Thread

HERE = Path(__file__).resolve().parent
VERTICAL = HERE.parent / "vertical"
sys.path.insert(0, str(VERTICAL))
from http_demo import server, ContainerLabHandler, HistoricalLabHandler

BUNDLE = HERE / "fixtures" / "gamma_ontap_synthetic_bundle.json"
ROUTE = "/observed_source_timeline.html"


def request(http, path, *, method="GET", headers=None):
    connection = HTTPConnection("127.0.0.1", http.server_port, timeout=5)
    try:
        connection.request(method, path, headers=headers or {})
        response = connection.getresponse()
        return response.status, dict(response.getheaders()), response.read()
    finally:
        connection.close()


def check_route(http, headers=None, forbidden=None):
    status, metadata, body = request(http, ROUTE, headers=headers)
    assert status == 200 and body == (VERTICAL / ROUTE[1:]).read_bytes()
    assert metadata["Content-Type"] == "text/html; charset=utf-8"
    assert metadata["Cache-Control"] == "no-store"
    assert metadata["X-Content-Type-Options"] == "nosniff"
    assert request(http, ROUTE + "?unexpected=1", headers=headers)[0] in (403, 404)
    assert request(http, "/operator.html", headers=headers)[0] in (403, 404)
    assert request(http, ROUTE, method="POST", headers=headers)[0] in (403, 404, 405)
    if forbidden:
        assert request(http, ROUTE, headers=forbidden)[0] == 403


def serve(http, test):
    thread = Thread(target=http.serve_forever, daemon=True)
    thread.start()
    try:
        test(http)
    finally:
        http.shutdown()
        http.server_close()
        thread.join(timeout=5)


def verify_navigation(http):
    from playwright.sync_api import sync_playwright, expect

    base = f"http://127.0.0.1:{http.server_port}"
    with sync_playwright() as pw:
        launch = {"headless": True}
        if os.environ.get("GAMMA_CHROMIUM_EXECUTABLE"):
            launch["executable_path"] = os.environ["GAMMA_CHROMIUM_EXECUTABLE"]
        browser = pw.chromium.launch(**launch)
        try:
            for width, height in ((1920, 1080), (1600, 1000), (1440, 900)):
                page = browser.new_page(viewport={"width": width, "height": height})
                errors = []
                page.on("pageerror", lambda error: errors.append(str(error)))
                page.goto(base + "/")
                page.get_by_role("link", name="Scénarios LAB", exact=True).click()
                page.get_by_role("link", name="Simulation stockage", exact=True).click()
                link = page.locator("#storage-ontap-timeline")
                expect(link).to_be_visible()
                with page.expect_popup() as popup:
                    link.click()
                timeline = popup.value
                timeline.on("pageerror", lambda error: errors.append(str(error)))
                expect(timeline).to_have_url(base + ROUTE)
                expect(timeline.locator("#bundle-file")).to_be_visible()
                expect(timeline.locator("#receipt")).to_be_visible()
                expect(timeline.locator("#content")).to_be_hidden()
                expect(timeline.locator("#symptoms-file")).to_be_hidden()
                timeline.locator("#bundle-file").set_input_files(str(BUNDLE))
                expect(timeline.locator("#content")).to_be_visible()
                expect(timeline.locator("#fixture-warning")).to_be_visible()
                expect(timeline.locator("#symptoms-file")).to_be_visible()
                expect(timeline.locator("#symptoms .metric")).to_have_count(3)
                expect(timeline.locator(".phase")).to_have_count(3)
                expect(timeline.locator("#symptoms-status")).to_contain_text("synthétique")
                expect(timeline.locator("#symptoms .path-segment.active")).to_have_count(5)
                expect(timeline.locator("#symptoms .path-segment.lost")).to_have_count(1)
                timeline.locator('.phase[data-phase="DEGRADED"] button').click()
                expect(timeline.locator("#phase-focus")).to_contain_text("1 chemin(s) actif(s) sur 2")
                timeline.locator('.phase[data-phase="RESTORED"] button').click()
                expect(timeline.locator("#phase-focus")).to_contain_text("2 chemin(s) actif(s) sur 2")
                assert timeline.locator("body").evaluate("(e) => e.scrollWidth <= innerWidth")
                foreign = json.loads(BUNDLE.read_text())
                foreign["symptoms"]["sim_run_id"] = "RUN-FFFFFFFFFFFFFFFF"
                timeline.locator("#bundle-file").set_input_files({
                    "name": "foreign.json", "mimeType": "application/json",
                    "buffer": json.dumps(foreign).encode(),
                })
                expect(timeline.locator("#error")).to_contain_text("Impossible")
                expect(timeline.locator("#content")).to_be_hidden()
                expect(timeline.locator("#symptoms .metric")).to_have_count(0)
                timeline.close()
                expect(page.locator("#storage-demo")).to_be_visible()
                assert not errors, errors
                page.close()
                print(f"GAMMA ONTAP source LAB HTTP navigation PASS {width}x{height}")
        finally:
            browser.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--http-only', action='store_true')
    args = parser.parse_args()
    def verify_http(http):
        check_route(http)
        status, _, body = request(http, "/")
        assert status == 200 and b'id="storage-ontap-timeline"' in body
    serve(server(), verify_http)
    serve(ThreadingHTTPServer(("127.0.0.1", 0), ContainerLabHandler),
          lambda http: check_route(http, {"Host": "127.0.0.1:18080"},
                                   {"Host": "127.0.0.1:18080", "Origin": "http://example.invalid"}))
    serve(ThreadingHTTPServer(("127.0.0.1", 0), HistoricalLabHandler),
          lambda http: check_route(http, forbidden={"Origin": "http://example.invalid"}))
    if not args.http_only:
        serve(server(), verify_navigation)
    print(json.dumps({"result": "GAMMA_ONTAP_SOURCE_HTTP_PASS" if args.http_only else "GAMMA_ONTAP_SOURCE_HTTP_CHROMIUM_PASS",
                      "synthetic_fixture_only": True, "installed_oci_qualified": False,
                      "gamma_integration_qualified": False, "production_authorized": False}))


if __name__ == "__main__":
    main()
