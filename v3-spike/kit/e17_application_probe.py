"""Read-only Payments probe against an owner-supplied disposable E17 HTTP target.

The extra requests are independent measured observations, not causal proof or
an execution authorization. No caller-supplied host, URL, command or action.
"""
from contextlib import contextmanager
from datetime import datetime
from http.server import BaseHTTPRequestHandler, HTTPServer
import http.client
import math
import statistics
import threading
import time
import uuid

ROOT = 'NODE-CI-ROOT'
ASSET = 'NODE-CI-ENT-ASSET-PAR'
APPLICATION = 'NODE-CI-ENT-APP-PAY'
PROTECTED = (7770, 7777, 7790)


@contextmanager
def payment_frontend(target):
    host, port = target.server_address[:2]
    if host != '127.0.0.1' or type(port) is not int or not 1024 <= port <= 65535 or port in PROTECTED:
        raise ValueError('isolated loopback target required')

    class Frontend(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            if self.path != '/health':
                self.send_error(404)
                return
            conn = http.client.HTTPConnection('127.0.0.1', port, timeout=2)
            try:
                conn.request('GET', '/health')
                response = conn.getresponse()
                if response.status != 200 or response.read(3) != b'OK':
                    raise ValueError('upstream unavailable')
            except Exception:
                self.send_error(503)
                return
            finally:
                conn.close()
            self.send_response(200)
            self.send_header('Content-Length', '2')
            self.end_headers()
            self.wfile.write(b'OK')

    with HTTPServer(('127.0.0.1', 0), Frontend) as frontend:
        if frontend.server_port in PROTECTED:
            raise ValueError('protected frontend port')
        thread = threading.Thread(target=frontend.serve_forever, daemon=True)
        thread.start()
        try:
            yield frontend
        finally:
            frontend.shutdown()
            thread.join(5)


def capture_payment(target, service_rows, measure, now):
    if not service_rows or any(r.get('resource') != ROOT or r['enterprise'].get('asset_id') != ASSET
                               or r['enterprise'].get('application_id') != APPLICATION for r in service_rows):
        raise ValueError('bound E17 service observations required')
    last = max(datetime.strptime(r['enterprise']['occurred_at'], '%Y-%m-%dT%H:%M:%SZ') for r in service_rows)
    deadline = time.monotonic() + 3
    while datetime.strptime(now(), '%Y-%m-%dT%H:%M:%SZ') <= last:
        if time.monotonic() >= deadline:
            raise ValueError('application observation must follow service observations')
        time.sleep(.05)
    with payment_frontend(target) as frontend:
        samples = measure(frontend)
    if (type(samples) is not list or len(samples) != 5 or any(type(x) not in (int, float)
            or not math.isfinite(x) or not 0 < x <= 1e9 for x in samples)):
        raise ValueError('five measured HTTP samples required')
    at = now()
    if datetime.strptime(at, '%Y-%m-%dT%H:%M:%SZ') <= last:
        raise ValueError('application time must follow service observations')
    return {'id': uuid.uuid4().hex+'-payment-probe', 'kind': 'metric', 'source': 'measured-payment-frontend',
            'resource': APPLICATION, 'tenant': 'synthetic-demo', 'synthetic': True, 'severity': 'critical',
            'enterprise': {'asset_id': ASSET, 'application_id': APPLICATION, 'occurred_at': at,
                'measurement': {'classification': 'MEASURED_SYNTHETIC_LAB', 'method': 'HTTP_MONOTONIC_MEDIAN_5',
                                'samples_ms': samples}},
            'observation': {'metric': 'latency_ms', 'phase': 'incident', 'value': round(statistics.median(samples), 3)}}
