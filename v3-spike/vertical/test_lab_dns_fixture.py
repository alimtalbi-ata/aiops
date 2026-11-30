import unittest
from lab_dns_fixture import DNSFixture,campaign

class DNSFixtureTest(unittest.TestCase):
    def test_real_udp_recovery(self):
        r=campaign()
        self.assertEqual([r[k]["failure_rate_pct"] for k in ("baseline","incident","after")],[0,100,0])
        self.assertEqual(r["verdict"],"RECOVERED")
        self.assertEqual(r["worker_executions"],0)
        self.assertFalse(r["production_authorized"])
    def test_no_recovery(self):
        r=campaign(restore=False)
        self.assertEqual(r["verdict"],"NOT_RECOVERED")
        self.assertEqual(r["after"]["failures"],5)
    def test_one_shot(self):
        with DNSFixture() as f:
            with self.assertRaises(ValueError):f.restore()
            f.inject()
            with self.assertRaises(ValueError):f.inject()
            f.restore()
            with self.assertRaises(ValueError):f.restore()
        with self.assertRaises(ValueError):f.probe()
    def test_loopback_only(self):
        with DNSFixture() as f:
            self.assertEqual(f.server.server_address[0],"127.0.0.1")
            self.assertNotEqual(f.server.server_address[1],53)
if __name__=="__main__":unittest.main()
