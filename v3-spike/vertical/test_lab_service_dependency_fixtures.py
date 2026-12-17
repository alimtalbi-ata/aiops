import unittest
from copy import deepcopy
from concurrent.futures import ThreadPoolExecutor
from lab_service_dependency_fixtures import KINDS, N, DependencyFixture, campaign, verify_component

class DependencyTests(unittest.TestCase):
    def test_mixed_outcomes(self):
        for kind in KINDS:
            for restore in (True,False):
                with self.subTest(kind=kind,restore=restore):
                    r=campaign(kind,restore=restore)
                    self.assertEqual([r[p]['successes'] for p in ('baseline','incident','after')],[N,0,N if restore else 0])
                    self.assertEqual(r['verdict'],'RECOVERED' if restore else 'NOT_RECOVERED')
                    self.assertEqual(r['controller_restorations'],int(restore))
                    self.assertEqual(r['worker_executions'],0)
                    self.assertFalse(r['production_authorized'])
    def test_owner_fence(self):
        for kind in KINDS:
            with DependencyFixture(kind) as f:
                with self.assertRaises(ValueError): f.restore(target_id=f.target_id)
                f.inject()
                with self.assertRaises(ValueError): f.restore(target_id='foreign')
                f.restore(target_id=f.target_id)
                with self.assertRaises(ValueError): f.restore(target_id=f.target_id)
            with self.assertRaises(ValueError): f.probe()
    def test_loopback_only(self):
        with DependencyFixture('CACHE_CONNECTION_FAILURE') as f:
            self.assertEqual(f.server.server_address[0],'127.0.0.1')
    def test_parallel_isolation(self):
        cases=[(k,r) for k in KINDS for r in (True,False)]*2
        with ThreadPoolExecutor(max_workers=4) as pool:
            results=list(pool.map(lambda p:campaign(p[0],restore=p[1]),cases))
        self.assertEqual(len({r['target_id'] for r in results}),len(cases))
        for (_,restored),r in zip(cases,results):
            self.assertEqual(r['verdict'],'RECOVERED' if restored else 'NOT_RECOVERED')
    def test_mutated_probes_rejected(self):
        for kind in KINDS:
            r=campaign(kind)
            for change in (lambda p:p.update(successes=0),lambda p:p['samples'][0].update(elapsed_ns=True),lambda p:p['samples'].pop(),lambda p:p['samples'][0].update(status='FORGED')):
                bad=deepcopy(r['after']);change(bad)
                with self.assertRaises(ValueError):verify_component(kind,r['baseline'],r['incident'],bad)
            with self.assertRaises(ValueError):verify_component(kind,r['baseline'],r['baseline'],r['after'])
    def test_unknown_and_invalid(self):
        with self.assertRaises(ValueError):DependencyFixture('UNKNOWN')
        with self.assertRaises(ValueError):campaign('CACHE_CONNECTION_FAILURE',restore=1)

if __name__=='__main__':unittest.main()
