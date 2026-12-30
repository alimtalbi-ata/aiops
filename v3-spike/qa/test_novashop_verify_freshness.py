"""Only the new fresh post-effect metric boundary; no physical replay."""
import unittest
from novashop_e34_worker import fresh_recovery_sample

class FreshSampleTests(unittest.TestCase):
    def run_samples(self,rows):
        elapsed=[0]
        def clock():return elapsed[0]
        def pause(seconds):elapsed[0]+=seconds
        it=iter(rows)
        return fresh_recovery_sample("2026-01-01T00:00:00+00:00",timeout=len(rows),
                reader=lambda _:next(it),clock=clock,pause=pause)
    def test_reject_old_then_read_fresh(self):
        old={"value":1,"triggered":False,"oldest_sample_at":1767225599}
        fault={"value":0,"triggered":True,"oldest_sample_at":1767225601}
        fresh={"value":1,"triggered":False,"oldest_sample_at":1767225602}
        self.assertEqual(self.run_samples([old,fault,fresh]),fresh)
    def test_refuse_only_pre_effect_health(self):
        with self.assertRaises(ValueError):
            self.run_samples([{"value":1,"triggered":False,"oldest_sample_at":1767225599}])
if __name__=="__main__":unittest.main()
