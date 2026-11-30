import unittest
from datetime import datetime, timezone
from copy import deepcopy
from lab_dns_fixture import DNSFixture
from dns_verify_binding import bind_verification

class BindingTests(unittest.TestCase):
    def test_scope_and_time(self):
        with DNSFixture() as f:
            f.inject()
            pre=f.probe()
            f.restore()
            post=f.probe()
            scope=dict(tenant_id="demo",incident_id="INC-1",target_id=f.target_id)
            before=dict(**scope,run_id="RUN-"+"A"*16,observed_at="2026-11-29T12:00:00Z",measurement=pre)
            after=dict(**scope,run_id="RUN-"+"B"*16,observed_at="2026-11-29T12:00:03Z",measurement=post)
            receipt=dict(**scope,run_id=before["run_id"],action="RESET_LAB_DNS_FIXTURE",mode="DEMO",production_authorized=False,attempt=1,started_at="2026-11-29T12:00:01Z",completed_at="2026-11-29T12:00:02Z")
            now=datetime(2026,11,29,12,0,4,tzinfo=timezone.utc)
            self.assertEqual(bind_verification(receipt,before,after,now=now)["status"],"RECOVERED")
            for key,value in [("tenant_id","other"),("incident_id","other"),("target_id","0"*32),("run_id",before["run_id"]),("observed_at",receipt["completed_at"])]:
                with self.subTest(key=key),self.assertRaises(ValueError):
                    bind_verification(receipt,before,{**after,key:value},now=now)
            for key,value in [("attempt",2),("production_authorized",True),("action","OTHER")]:
                with self.subTest(key=key),self.assertRaises(ValueError):
                    bind_verification({**receipt,key:value},before,after,now=now)
            with self.assertRaises(ValueError):
                bind_verification(receipt,before,after,now=now.replace(minute=6))
if __name__=="__main__": unittest.main()
