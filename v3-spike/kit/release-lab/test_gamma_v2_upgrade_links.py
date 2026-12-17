import asyncio
import unittest
from unittest.mock import patch
import gamma_v2_upgrade_links as links

class Links(unittest.IsolatedAsyncioTestCase):
    def test_contract(self):
        data = links.snapshot("test")
        self.assertNotIn("n8n", data["consoles"])
        self.assertIn("n8n", data["modules"])
        self.assertEqual(len(data["consoles"]), 6)
        self.assertFalse(data["production_authorized"])

    def test_refuse_foreign_or_recursive(self):
        for binding in ("0.0.0.0:32772", "127.0.0.1:18083", "127.0.0.1:65536", "127.0.0.1:0"):
            with self.assertRaises(ValueError):
                links.endpoint(binding)

    async def test_forward(self):
        async def handler(r,w):
            data = await r.readuntil(b"\r\n\r\n")
            w.write(b"HTTP/1.1 200 OK\r\n\r\n"+data)
            await w.drain()
            w.close()
        backend = await asyncio.start_server(handler, links.HOST, 0)
        proxy = await asyncio.start_server(
            lambda r,w: links.relay("grafana", {"grafana":"cid"}, asyncio.Semaphore(2),r,w), links.HOST, 0)
        async with backend, proxy:
            with patch.object(links,"docker",return_value="127.0.0.1:"+str(backend.sockets[0].getsockname()[1])):
                r,w = await asyncio.open_connection(links.HOST,proxy.sockets[0].getsockname()[1])
                w.write(b"GET /api/health HTTP/1.1\r\n\r\n")
                await w.drain()
                self.assertIn(b"200 OK", await asyncio.wait_for(r.read(),5))
                w.close()
                await w.wait_closed()
