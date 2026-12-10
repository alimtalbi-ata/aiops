"""Real local HTTP proxy; canonical Core admission is a controlled fixture."""
import unittest
from copy import deepcopy
from unittest.mock import patch
from n8n_measured_handoff import open_owned_proxy,open_measured_handoff

class OwnedProxyTest(unittest.TestCase):
    def setUp(self):
        self.a="RUN-"+"A"*16
        self.b="RUN-"+"B"*16
        self.admissions={rid:{"run_id":rid,"family":"VCENTER_API_DOWN",
            "incident_id":"INC-N8N-LAB-VCENTER_API_DOWN-"+suffix}
            for rid,suffix in ((self.a,"A"),(self.b,"B"))}
        mock=patch("n8n_measured_handoff.read_admission",
                   side_effect=lambda port,token,rid:deepcopy(self.admissions[rid]))
        mock.start()
        self.addCleanup(mock.stop)
    def test_owner_lifetime_and_foreign_run(self):
        with open_owned_proxy(18110,"fixture",self.a) as owned:
            owner,receipt,_=owned
            target=owner._target
            with open_measured_handoff(18110,"fixture",self.a,owned=owned) as (_,__,binding):
                self.assertEqual(binding["run_id"],self.a)
                self.assertEqual(binding["target_id"],target.target_id)
            self.assertEqual(target.state,"FAULT")
            with self.assertRaisesRegex(ValueError,"foreign owned proxy scope"):
                with open_measured_handoff(18110,"fixture",self.b,
                     owned=(owner,receipt,deepcopy(self.admissions[self.b]))):
                    self.fail("foreign scope accepted")
            self.assertEqual(target.state,"FAULT")
        self.assertEqual(target.state,"CLOSED")

if __name__=="__main__":unittest.main()
