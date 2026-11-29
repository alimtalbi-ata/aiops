import http.client
from http.server import BaseHTTPRequestHandler, HTTPServer
from contextlib import contextmanager
from datetime import datetime, timezone, timedelta
import threading
import time
import unittest
from types import SimpleNamespace
from e17_application_probe import capture_payment, payment_frontend, ROOT, ASSET, APPLICATION


def now():
    return datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def measure(server):
    samples = []
    for _ in range(5):
        c = http.client.HTTPConnection('127.0.0.1', server.server_port, timeout=3)
        try:
            start = time.perf_counter_ns()
            c.request('GET', '/health')
            response = c.getresponse()
            if response.status != 200 or response.read() != b'OK':
                raise ValueError('probe failed')
            samples.append(round((time.perf_counter_ns()-start)/1e6, 3))
        finally:
            c.close()
    return samples


@contextmanager
def fixture(status=200):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args): pass
        def do_GET(self):
            self.server.calls.append(self.path)
            time.sleep(.04)
            self.send_response(status)
            self.send_header('Content-Length', '2')
            self.end_headers()
            self.wfile.write(b'OK')
    with HTTPServer(('127.0.0.1', 0), Handler) as server:
        server.calls = []
        t = threading.Thread(target=server.serve_forever, daemon=True)
        t.start()
        try: yield server
        finally: server.shutdown(); t.join(5)


class PaymentProbeTest(unittest.TestCase):
    def rows(self):
        return [{'resource': ROOT, 'enterprise': {'asset_id': ASSET, 'application_id': APPLICATION,
                    'occurred_at': (datetime.now(timezone.utc)-timedelta(seconds=2)).strftime('%Y-%m-%dT%H:%M:%SZ')}}]

    def test_real_forwarded_http_measurements(self):
        with fixture() as server:
            r = capture_payment(server, self.rows(), measure, now)
            self.assertEqual(server.calls, ['/health']*5)
            self.assertEqual(r['resource'], APPLICATION)
            self.assertGreaterEqual(r['observation']['value'], 35)
            self.assertEqual(len(r['enterprise']['measurement']['samples_ms']), 5)

    def test_upstream_error_refused(self):
        with fixture(503) as server, self.assertRaises(ValueError):
            capture_payment(server, self.rows(), measure, now)

    def test_unknown_route_not_forwarded(self):
        with fixture() as server, payment_frontend(server) as frontend:
            c = http.client.HTTPConnection('127.0.0.1', frontend.server_port, timeout=3)
            try:
                c.request('GET', '/other')
                self.assertEqual(c.getresponse().status, 404)
            finally: c.close()
            self.assertEqual(server.calls, [])

    def test_protected_and_nonlocal_target(self):
        for address in (('127.0.0.1', 7770), ('192.0.2.1', 8080)):
            with self.assertRaises(ValueError), payment_frontend(SimpleNamespace(server_address=address)):
                pass

    def test_wrong_service_context(self):
        with fixture() as server:
            rows = self.rows(); rows[0]['resource'] = APPLICATION
            with self.assertRaises(ValueError): capture_payment(server, rows, measure, now)
            self.assertEqual(server.calls, [])

    def test_invalid_samples(self):
        with fixture() as server, self.assertRaises(ValueError):
            capture_payment(server, self.rows(), lambda _: [True]*5, now)


if __name__ == '__main__': unittest.main()
