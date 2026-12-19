"""Loopback-only forward proxy for the signed GAMMA LAB origin."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from http.client import HTTPConnection
from urllib.parse import urlsplit

ORIGIN = "http://127.0.0.1:18080"
HOP = {"connection", "proxy-connection", "transfer-encoding", "keep-alive",
       "upgrade", "te", "trailer", "proxy-authorization", "proxy-authenticate"}

class Proxy(BaseHTTPRequestHandler):
    def forward(self):
        target = urlsplit(self.path)
        if (target.scheme, target.netloc) != ("http", "127.0.0.1:18080") or target.fragment:
            self.send_error(403)
            return
        if self.headers.get("Host") != "127.0.0.1:18080" or self.headers.get("Transfer-Encoding"):
            self.send_error(403)
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self.send_error(400)
            return
        if not 0 <= length <= 1048576:
            self.send_error(413)
            return
        connection = HTTPConnection("127.0.0.1", 28080, timeout=60)
        try:
            path = target.path or "/"
            if target.query:
                path += "?" + target.query
            headers = {k:v for k,v in self.headers.items() if k.lower() not in HOP}
            connection.request(self.command, path, body=self.rfile.read(length) if length else None, headers=headers)
            response = connection.getresponse()
            body = response.read(16777217)
            if len(body) > 16777216:
                self.send_error(502)
                return
            self.send_response(response.status)
            for key, value in response.getheaders():
                if key.lower() not in HOP | {"content-length"}:
                    self.send_header(key, value)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        finally:
            connection.close()
    do_GET = forward
    do_POST = forward

if __name__ == "__main__":
    ThreadingHTTPServer(("127.0.0.1", 28180), Proxy).serve_forever()
