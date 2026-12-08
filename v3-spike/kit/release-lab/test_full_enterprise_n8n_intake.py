import copy,importlib,json,unittest
from pathlib import Path
m=importlib.import_module("full-enterprise-n8n-intake")
class InstalledIntakeContract(unittest.TestCase):
    def test_signed_template_and_canonical_boundary(self):
        path=Path(__file__).resolve().parents[3]/"integration/n8n/v3/incident-to-run.json"
        raw=path.read_bytes()
        creds,work=m.imports(raw,"a"*64)
        self.assertEqual(json.loads(creds)[0]["id"],m.CREDENTIAL)
        wf=json.loads(work)[0]
        self.assertFalse(wf["active"])
        self.assertIn(m.EVENT,wf["nodes"][1]["parameters"]["jsonBody"])
        bad=json.loads(raw);bad["nodes"][1]["parameters"]["url"]="http://core:810/api/runs"
        with self.assertRaises(ValueError): m.imports(json.dumps(bad).encode(),"a"*64)
        rid="RUN-"+"A"*16
        row=dict(run_id=rid,incident_id=m.INCIDENT,mode="DEMO",status="CREATED",scenario_id="N8N-SYNTHETIC-INTAKE",synthetic=True,tenant="synthetic-demo",execution_receipts=0,nonpending_stages=0,gates=0)
        before={"runs_total":4,"incidents_total":4,"matches":[]}
        after={"runs_total":5,"incidents_total":5,"matches":[row]}
        receipt=dict(classification="V3_N8N_SYNTHETIC_INTAKE_ONLY",incident_id=m.INCIDENT,run_id=rid,core_status="CREATED",execution_submitted=False,action_authorized=False,production_authorized=False)
        self.assertEqual(m.validate_result(before,after,receipt),row)
        for key,value in (("execution_receipts",1),("gates",1),("status","RUNNING"),("nonpending_stages",1)):
            altered=copy.deepcopy(after);altered["matches"][0][key]=value
            with self.subTest(key=key),self.assertRaises(ValueError): m.validate_result(before,altered,receipt)
        with self.assertRaises(ValueError): m.validate_result(before,after,dict(receipt,action_authorized=True))
        with self.assertRaises(ValueError): m.validate_result(before,after,dict(receipt,run_id="RUN-"+"B"*16))

    def test_isolated_cli_and_sanitized_failure(self):
        cmd=["compose","--project-name","v3-full-technical-ci"]
        prefix=cmd+["run","--rm","--no-deps","-T","--pull","never"]
        self.assertEqual(m.cli_args(cmd,"execute"),prefix+["n8n","execute","--id="+m.WORKFLOW,"--rawOutput"])
        for kind in ("credentials","workflow"):
            self.assertEqual(m.cli_args(cmd,kind)[:len(prefix)+4],prefix+["--entrypoint","sh","n8n","-c"])
        with self.assertRaises(ValueError): m.cli_args(cmd,"other")
        self.assertEqual(m.failure_category(b"SQLITE_BUSY secret-value"),"SQLITE_LOCK")
        self.assertEqual(m.failure_category(b"secret-value"),"UNKNOWN")
