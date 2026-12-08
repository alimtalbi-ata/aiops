import copy, importlib, unittest
m=importlib.import_module("full-enterprise-glpi-intake")
class NativeProjection(unittest.TestCase):
    def test_same_run_only(self):
        rid="RUN-"+"A"*16
        c=dict(run_id=rid,incident_id=m.INCIDENT,mode="DEMO",status="CREATED",
               scenario_id="N8N-SYNTHETIC-INTAKE",synthetic=True,tenant="synthetic-demo",
               execution_receipts=0,nonpending_stages=0,gates=0)
        g=dict(classification="V3_N8N_SYNTHETIC_INTAKE_ONLY",incident_id=m.INCIDENT,run_id=rid,
               core_status="CREATED",execution_submitted=False,action_authorized=False,production_authorized=False)
        x=dict(classification="V3_FULL_ENTERPRISE_INSTALLED_N8N_INTAKE_ONLY",result="PASS",source_sha=m.SOURCE,
               receiver_daemon="d",bom_sha256="b",archive_sha256="a",executions=1,execution_receipts=0,
               action_authorized=False,production_authorized=False,canonical=c,gateway_receipt=g)
        fields=m.project(x,"d","b","a")
        self.assertIn(rid,fields["name"])
        for value in (m.INCIDENT,"Root cause: UNKNOWN","Operational decision: DENY"):
            self.assertIn(value,fields["content"])
        self.assertEqual(fields["status"],1)
        for group,key,value in (("canonical","run_id","RUN-"+"B"*16),("canonical","gates",1),
                                ("gateway_receipt","action_authorized",True),("canonical","status","RESOLVED")):
            altered=copy.deepcopy(x);altered[group][key]=value
            with self.subTest(key=key),self.assertRaises(ValueError): m.project(altered,"d","b","a")
        with self.assertRaises(ValueError): m.project(x,"foreign","b","a")
        prior=copy.deepcopy(x);prior["source_sha"]="45ea8d4739f650340368b5499e2ace7bb49a69b6"
        with self.assertRaises(ValueError): m.project(prior,"d","b","a")
