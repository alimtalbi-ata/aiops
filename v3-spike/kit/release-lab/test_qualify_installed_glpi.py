"""Offline validation of the installed GLPI projection and native readback."""
import unittest
from qualify_installed_glpi import projection, verify_ticket


class ProjectionTest(unittest.TestCase):
    def setUp(self):
        self.sha="a"*40
        self.daemon="dc184688-8b62-4291-862e-bc6bcfd972ef"
        self.binding=dict(classification="V3_INSTALLED_N8N_GAMMA_POSTGRES_BINDING",
            result="PASS",receiver_sha=self.sha,receiver_daemon=self.daemon,
            production_authorized=False,execution_submitted=False,run_id="RUN-"+"A"*16,
            incident_id="INC-CI-INGEST-"+"c"*32,evidence={"EVD-"+"F"*16:"1"*64,"EVD-"+"A"*16:"2"*64})

    def test_native_identity_and_exact_proofs(self):
        rid,iid,refs,expected=projection(self.binding,self.sha,self.daemon)
        self.assertIn(iid,expected)
        self.assertLess(expected.index(min(refs)),expected.index(max(refs)))
        ticket={"id":1,"name":"[SYNTHETIC] "+rid,"content":expected}
        followups=[{"id":2,"is_private":1}]
        verify_ticket(ticket,followups,1,2,rid,expected)
        with self.assertRaises(ValueError):
            verify_ticket(dict(ticket,content=expected[:-1]+"0"),followups,1,2,rid,expected)
        with self.assertRaises(ValueError):
            verify_ticket(ticket,[{"id":2,"is_private":0}],1,2,rid,expected)

    def test_refuses_foreign_or_unbound_receipts(self):
        for key,value in (("receiver_sha","b"*40),("receiver_daemon","foreign"),
                          ("evidence",{"EVD-"+"A"*16:"a"*64}),("execution_submitted",True),
                          ("production_authorized",True),("incident_id","INC-CI-CONTEXT")):
            with self.subTest(key=key):
                with self.assertRaises(ValueError):
                    projection(dict(self.binding,**{key:value}),self.sha,self.daemon)
