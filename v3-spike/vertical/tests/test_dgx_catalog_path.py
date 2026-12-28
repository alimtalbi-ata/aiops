import unittest
from unittest.mock import patch
from e36_catalog_path import diagnose, inside


class CatalogPath(unittest.TestCase):
    def test_dns_and_tcp(self):
        self.assertEqual(diagnose({"dns": "gaierror"}), "CORE_DNS_UNAVAILABLE")
        self.assertEqual(diagnose({"dns": "OK", "tcp": "TimeoutError"}), "CORE_TCP_UNAVAILABLE")

    def test_relay(self):
        r = dict(gamma=503, dns="OK", tcp="OK")
        self.assertEqual(diagnose(dict(r, relay=403)), "AUTH_OR_POLICY_DENIED")
        self.assertEqual(diagnose(dict(r, relay=200)), "CHECK_CATALOG_SCHEMA_OR_GAMMA_CONFIG")
        self.assertEqual(diagnose(dict(r, gamma=200, items=0)), "CATALOG_OK")

    def test_no_secret_or_rows(self):
        with patch("socket.getaddrinfo", side_effect=OSError), patch("http.client.HTTPConnection") as conn, \
                patch.dict("os.environ", {"AIOPS_INTERNAL_TOKEN":"secret-marker"}), patch("builtins.print") as log:
            response = conn.return_value.getresponse.return_value
            response.status = 200
            response.read.return_value = b'{"items":["row-marker"]}'
            inside()
            calls = conn.return_value.request.call_args_list
            self.assertEqual(calls[0].kwargs["headers"], {})
            self.assertEqual(calls[1].kwargs["headers"]["Authorization"], "Bearer secret-marker")
            self.assertNotIn("marker", str(log.call_args))
