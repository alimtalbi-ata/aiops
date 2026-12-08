"""Targeted real Core route contract, with a stub canonical database only."""
import json,os,unittest
from unittest.mock import MagicMock,patch
os.environ["AIOPS_INTERNAL_TOKEN"]="a"*64
from core import main
from fastapi import HTTPException
from core.v3_n8n_admission import project_admission

RID="RUN-"+"A"*16
FAMILY="VCENTER_API_DOWN"
EXT="N8N-LAB-"+FAMILY+"-INSTALLED1"
ROW=(RID,"INC-"+EXT,"DEMO","N8N-SYNTHETIC-INTAKE","CREATED",1,True,"n8n-lab","P3",EXT,
     {"tenant":"synthetic-demo","family":FAMILY,"event_id":"INSTALLED1"},0,0,0)
AUTH="Bearer "+"a"*64

class AdmissionContract(unittest.TestCase):
    def test_exact_canonical_handoff_and_reject_foreign(self):
        result=project_admission(RID,ROW)
        self.assertEqual(result["admission"],"WAITING_FOR_MEASURED_ADAPTER")
        self.assertEqual(result["operational_decision"],"DENY")
        self.assertIsNone(result["target_node_id"])
        self.assertEqual(result["evidence_ids"],[])
        for i,bad in ((1,"INC-foreign"),(2,"LIVE"),(3,"CI-INGEST"),(4,"RESOLVED"),(5,2),
                      (6,False),(7,"foreign"),(10,{**ROW[10],"tenant":"other"}),
                      (10,{**ROW[10],"target":"foreign"}),(11,1),(12,1),(13,1)):
            altered=list(ROW);altered[i]=bad
            with self.subTest(field=i),self.assertRaises(ValueError):project_admission(RID,altered)
    def test_read_only_route_and_no_generic_submission(self):
        with patch.object(main,"db") as db,patch.object(main.requests,"post") as post:
            cur=db.return_value.__enter__.return_value
            cur.execute.return_value.fetchone.return_value=ROW
            self.assertEqual(main.noc_read_n8n_admission(RID,"Bearer foreign").status_code,401)
            db.assert_not_called()
            res=main.noc_read_n8n_admission(RID,AUTH)
            self.assertEqual(res.status_code,200)
            self.assertEqual(json.loads(res.body)["incident_id"],ROW[1])
            self.assertEqual(cur.execute.call_count,1)
            cur.execute.reset_mock()
            cur.execute.return_value.fetchone.return_value=(RID,"DEMO","N8N-SYNTHETIC-INTAKE",1,"CREATED")
            with self.assertRaises(HTTPException) as e:main.execute(RID,AUTH)
            self.assertEqual(e.exception.status_code,422)
            self.assertEqual(cur.execute.call_count,1)
            post.assert_not_called()
            cur.execute.reset_mock()
            cur.execute.return_value.fetchone.return_value=("DEMO","N8N-SYNTHETIC-INTAKE",ROW[1],True,"P3","n8n-lab",ROW[10])
            with self.assertRaises(HTTPException) as e:main.gate(RID,{"stage":"POLICY","state":"PASS","decision":"ALLOW"},AUTH)
            self.assertEqual(e.exception.status_code,422)
            self.assertEqual(cur.execute.call_count,1)
            post.assert_not_called()
