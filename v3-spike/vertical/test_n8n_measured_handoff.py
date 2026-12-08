import copy,unittest
from unittest.mock import patch
from core.v3_n8n_admission import project_admission
import n8n_measured_handoff as m

RID="RUN-"+"A"*16
TOKEN="a"*64
FAMILY="VCENTER_API_DOWN"
EXT="N8N-LAB-"+FAMILY+"-INSTALLED1"
ROW=(RID,"INC-"+EXT,"DEMO","N8N-SYNTHETIC-INTAKE","CREATED",1,True,"n8n-lab","P3",EXT,
     {"tenant":"synthetic-demo","family":FAMILY,"event_id":"INSTALLED1"},0,0,0)

class MeasuredHandoff(unittest.TestCase):
    def test_existing_http_proxy_same_run_no_action(self):
        admission=project_admission(RID,ROW)
        with patch.object(m,"get_json",return_value=admission) as get,patch.object(m.EnterpriseProxy,"restore",side_effect=AssertionError("action forbidden")):
            result=m.measure_only(18110,TOKEN,RID)
        self.assertEqual(get.call_count,3)
        for call in get.call_args_list:
            self.assertEqual(call.args,(18110,TOKEN,"/api/noc/runs/"+RID+"/n8n-admission"))
        self.assertEqual((result["run_id"],result["incident_id"]),(RID,ROW[1]))
        self.assertEqual(result["measurement_classification"],"LOOPBACK_HTTP_MANAGEMENT_PROXY")
        self.assertEqual(result["related_synthetic_cmdb_root"],"NODE-CI-ENT-ESXI-PAR")
        self.assertEqual(tuple(m.count(result[k]) for k in ("baseline","fault","fault_remeasurement")),(5,0,0))
        self.assertEqual(result["core_admission_sha256"],m.digest(admission))
        self.assertEqual(result["binding_sha256"],m.digest({k:v for k,v in result.items() if k!="binding_sha256"}))
        for key in ("vendor_connection","ai_inference","persisted_evidence","action_authorized",
                    "execution_submitted","learn_eligible","production_authorized","live_freshness_attested"):
            self.assertIs(result[key],False)
        self.assertEqual(result["worker_executions"],0)
    def test_foreign_admission_and_changed_core_refused(self):
        valid=project_admission(RID,ROW)
        for altered in (dict(valid,run_id="RUN-"+"B"*16),dict(valid,action_authorized=True),
                        dict(valid,incident_id="INC-N8N-LAB-NAS_PROTOCOL_UNAVAILABLE-X"),dict(valid,core_status="RESOLVED")):
            with patch.object(m,"get_json",return_value=altered),patch.object(m.EnterpriseProxy,"__enter__",side_effect=AssertionError("no target before admission")):
                with self.assertRaises(ValueError):m.measure_only(18110,TOKEN,RID)
        changed=dict(valid,incident_id="INC-N8N-LAB-VCENTER_API_DOWN-OTHER")
        with patch.object(m,"get_json",side_effect=[valid,changed]),patch.object(m.EnterpriseProxy,"restore",side_effect=AssertionError("action forbidden")):
            with self.assertRaises(ValueError):m.measure_only(18110,TOKEN,RID)
