import unittest
from datetime import datetime, timezone
from lab_dns_fixture import DNSFixture
from dns_learn_candidate import learning_candidate

class LearnTests(unittest.TestCase):
    def test_outcomes(self):
        for restore in (True, False):
            with self.subTest(restore=restore), DNSFixture() as f:
                f.inject()
                pre=f.probe()
                if restore: f.restore()
                post=f.probe()
                scope=dict(tenant_id="demo",incident_id="INC-1",target_id=f.target_id)
                before=dict(**scope,run_id="RUN-"+"A"*16,observed_at="2026-11-29T12:00:00Z",measurement=pre)
                after=dict(**scope,run_id="RUN-"+"B"*16,observed_at="2026-11-29T12:00:03Z",measurement=post)
                receipt=dict(**scope,run_id=before["run_id"],action="RESET_LAB_DNS_FIXTURE",mode="DEMO",production_authorized=False,attempt=1,started_at="2026-11-29T12:00:01Z",completed_at="2026-11-29T12:00:02Z")
                now=datetime(2026,11,29,12,0,4,tzinfo=timezone.utc)
                record=learning_candidate(receipt,before,after,now=now)
                self.assertEqual(record["outcome"],"RECOVERED" if restore else "NOT_RECOVERED")
                self.assertEqual(record["after_failure_pct"],0 if restore else 100)
                self.assertFalse(record["automatic_reuse_authorized"])
                self.assertFalse(record["production_authorized"])
                self.assertEqual(record,learning_candidate(receipt,before,after,now=now))
                with self.assertRaises(ValueError):
                    learning_candidate(receipt,before,{**after,"tenant_id":"foreign"},now=now)
if __name__=="__main__": unittest.main()
