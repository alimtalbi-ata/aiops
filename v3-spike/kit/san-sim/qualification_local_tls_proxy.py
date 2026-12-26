"""Disposable localhost TLS terminator for joined OCI qualification only.

No authentication is terminated here; Authorization is forwarded unchanged to
Enterprise Evidence, which enforces signed tenant/Run scope. Bind loopback only.
"""
import http.client
import os
import ssl
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class Proxy(BaseHTTPRequestHandler):
    def _forward(self):
        body = self.rfile.read(int(self.headers.get("Content-Length", "0")))
        conn = http.client.HTTPConnection("127.0.0.1", 812, timeout=8)
        try:
            headers = {}
            for key in ("Authorization", "Content-Type"):
                if key in self.headers:
                    headers[key] = self.headers[key]
            conn.request(self.command, self.path, body=body if self.command == "POST" else None,
                         headers=headers)
            response = conn.getresponse()
            data = response.read(262145)
            if len(data) > 262144:
                self.send_error(502, "upstream response too large")
                return
            self.send_response(response.status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        finally:
            conn.close()

    do_GET = _forward
    do_POST = _forward

    def log_message(self, fmt, *args):
        # Never log Authorization headers or source packets.
        pass


if __name__ == "__main__":
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(os.environ["QUALIFICATION_TLS_CERT"],
                            os.environ["QUALIFICATION_TLS_KEY"])
    server = ThreadingHTTPServer(("127.0.0.1", 8443), Proxy)
    server.socket = context.wrap_socket(server.socket, server_side=True)
    server.serve_forever()
