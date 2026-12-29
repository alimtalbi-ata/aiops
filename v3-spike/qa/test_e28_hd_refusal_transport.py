"""E28 refusal helper: real loopback HTTP/API transport; browser adapter only simulated."""

from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from threading import Thread
from types import SimpleNamespace
import unittest

from playwright.sync_api import sync_playwright

from check_autonomous_verify_hd import read_refusal


RUN = "RUN-0123456789ABCDEF"
DENY = {"operational_decision": "DENY", "production_authorized": False}


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.server.requests.append(self.path)
        self.send_response(self.server.status)
        if self.server.status == 302:
            self.send_header("Location", "/must-not-follow")
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(self.server.raw)))
        self.end_headers()
        self.wfile.write(self.server.raw)

    def log_message(self, *_):
        pass


class RouteAdapter:
    def __init__(self, api, url):
        self.api = api
        self.request = SimpleNamespace(method="GET", url=url)
        self.delivered = None

    def fetch(self, **kwargs):
        return self.api.get(self.request.url, **kwargs)

    def fulfill(self, *, response, body):
        self.delivered = (response.status, body)


class PageAdapter:
    """Only browser event plumbing is modeled; response body must come from HTTP."""

    def __init__(self, api, origin, path):
        self.url = origin + "/operator.html"
        self.request_url = origin + path
        self.upstream = RouteAdapter(api, self.request_url)
        self.registration = None
        self.removed = False

    def route(self, target, capture):
        assert self.registration is None
        self.registration = target, capture

    def unroute(self, target, capture):
        assert self.registration == (target, capture)
        self.removed = True

    @contextmanager
    def expect_response(self, predicate, *, timeout):
        assert 0 < timeout <= 15000
        pending = SimpleNamespace()
        yield pending
        status, _ = self.upstream.delivered
        pending.value = SimpleNamespace(
            url=self.request_url, request=self.upstream.request, status=status
        )
        assert predicate(pending.value)

    def locator(self, _):
        return SimpleNamespace(click=self.click)

    def click(self):
        target, capture = self.registration
        assert target(self.request_url)
        assert not target(self.request_url.replace(RUN, "RUN-FFFFFFFFFFFFFFFF"))
        assert not target(self.request_url.replace("127.0.0.1", "localhost"))
        assert not target(self.request_url + "&unexpected=1")
        capture(self.upstream)


class RefusalTransportTest(unittest.TestCase):
    def setUp(self):
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.requests = []
        self.thread = Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.thread.join, 3)
        self.addCleanup(self.server.shutdown)
        self.pw = sync_playwright().start()
        self.addCleanup(self.pw.stop)
        self.api = self.pw.request.new_context()
        self.addCleanup(self.api.dispose)

    def exercise(self, name, expected_error, *, status=503, payload=None, rejects=False):
        self.server.status = status
        if payload is None:
            payload = dict(DENY, error=expected_error)
        self.server.raw = json.dumps(payload, indent=2).encode()
        path = f"/api/v1/{name}?run_id={RUN}"
        origin = f"http://127.0.0.1:{self.server.server_port}"
        self.page = PageAdapter(self.api, origin, path)
        try:
            if rejects:
                with self.assertRaises(AssertionError):
                    read_refusal(self.page, name, RUN, "#read", expected_error)
            else:
                read_refusal(self.page, name, RUN, "#read", expected_error)
        finally:
            self.assertTrue(self.page.removed)
            self.assertEqual(self.server.requests, [path])
            self.assertEqual(self.page.upstream.delivered, (status, self.server.raw))

    def test_verify_exact_refusal(self):
        self.exercise("autonomous-progress", "DISPATCH_UNVERIFIED")

    def test_learn_exact_refusal(self):
        self.exercise("resolution-memory", "MEMORY_UNVERIFIED")

    def test_wrong_status_fails(self):
        self.exercise("autonomous-progress", "DISPATCH_UNVERIFIED", status=200, rejects=True)

    def test_wrong_payload_fails(self):
        self.exercise("resolution-memory", "MEMORY_UNVERIFIED", rejects=True,
                      payload=dict(DENY, error="MEMORY_UNVERIFIED",
                                   production_authorized=True))

    def test_redirect_is_not_followed(self):
        self.exercise("resolution-memory", "MEMORY_UNVERIFIED", status=302, rejects=True)


if __name__ == "__main__":
    unittest.main()
