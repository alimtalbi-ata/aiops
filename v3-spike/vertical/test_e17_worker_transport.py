"""Synthetic Worker readback contract over real ephemeral loopback sockets."""
import socketserver
import threading
import unittest

from e17_readback import read_worker_receipt

RUN = 'RUN-0000000000000001'
TOKEN = 'x' * 64


class WorkerTransportTests(unittest.TestCase):
    def request(self, raw):
        seen = []

        class Handler(socketserver.BaseRequestHandler):
            def handle(self):
                with self.request.makefile('rb') as stream:
                    headers = []
                    while True:
                        line = stream.readline(4096)
                        if not line or line == b'\r\n':
                            break
                        headers.append(line)
                    seen.append(b''.join(headers))
                    self.request.sendall(raw)

        with socketserver.TCPServer(('127.0.0.1', 0), Handler) as server:
            if server.server_address[1] in (7770, 7777, 7790):
                self.skipTest('ephemeral port conflicts with reserved port')
            thread = threading.Thread(target=server.handle_request)
            thread.start()
            try:
                return read_worker_receipt(server.server_address[1], TOKEN, RUN)
            finally:
                thread.join(timeout=6)
                self.assertFalse(thread.is_alive())
                self.assertEqual(len(seen), 1)
                self.assertIn(b'GET /api/noc/runs/'+RUN.encode()+b'/e17-receipt HTTP/1.1', seen[0])
                self.assertIn(b'Authorization: Bearer '+TOKEN.encode()+b'\r\n', seen[0])

    def reply(self, body, status=b'200 OK'):
        return self.request(b'HTTP/1.1 '+status+b'\r\nContent-Length: '+
                            str(len(body)).encode()+b'\r\nConnection: close\r\n\r\n'+body)

    def test_valid(self):
        self.assertEqual(self.reply(b'{"history_events":11}'), {'history_events':11})

    def test_malformed_json(self):
        for body in (b'{"history_events":1,"history_events":11}', b'{"a":NaN}',
                     b'{"a":1e999}', b'[]', b'\xff', b'{'):
            with self.subTest(body=body), self.assertRaises(ValueError):
                self.reply(body)

    def test_status(self):
        for status in (b'401 Unauthorized', b'302 Found', b'503 Unavailable'):
            with self.subTest(status=status), self.assertRaises(ValueError):
                self.reply(b'{}', status=status)

    def test_framing(self):
        for headers in (b'Content-Length: 9', b'Content-Length: 2\r\nContent-Length: 2',
                        b'Transfer-Encoding: chunked\r\nContent-Length: 2',
                        b'Content-Length: 2\r\nmalformed'):
            with self.subTest(headers=headers), self.assertRaises(ValueError):
                self.request(b'HTTP/1.1 200 OK\r\n'+headers+b'\r\nConnection: close\r\n\r\n{}')

    def test_oversize(self):
        with self.assertRaises(ValueError):
            self.request(b'HTTP/1.1 200 OK\r\nContent-Length: 65537\r\nConnection: close\r\n\r\n{}')

    def test_invalid_parameters(self):
        for port, token, run in ((7770,TOKEN,RUN), (7777,TOKEN,RUN), (7790,TOKEN,RUN),
                                 (18001,'short',RUN), (18001,TOKEN,'../other')):
            with self.subTest(port=port,run=run), self.assertRaises(ValueError):
                read_worker_receipt(port,token,run)


if __name__ == '__main__':
    unittest.main()
