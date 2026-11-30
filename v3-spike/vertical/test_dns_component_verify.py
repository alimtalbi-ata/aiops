import unittest
from lab_dns_fixture import DNSFixture
from dns_component_verify import verify_dns

class VerifyTests(unittest.TestCase):
    def test_real_udp(self):
        for restore in (True,False):
            with DNSFixture() as f:
                f.inject()
                before=f.probe()
                if restore: f.restore()
                after=f.probe()
                args=dict(original_run="RUN-"+"A"*16,comparison_run="RUN-"+"B"*16,target_id=f.target_id)
                result=verify_dns(before,after,**args)
                self.assertEqual(result["status"],"RECOVERED" if restore else "NOT_RECOVERED")
                self.assertFalse(result["production_authorized"])
                with self.assertRaises(ValueError):
                    verify_dns(before,after,**{**args,"comparison_run":args["original_run"]})
                with self.assertRaises(ValueError):
                    verify_dns(before,{**after,"successes":99},**args)
                with self.assertRaises(ValueError):
                    verify_dns(before,{**after,"samples":after["samples"][:-1]},**args)
if __name__=="__main__": unittest.main()
