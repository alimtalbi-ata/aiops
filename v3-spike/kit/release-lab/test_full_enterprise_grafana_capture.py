import copy,importlib,unittest
m=importlib.import_module("full-enterprise-grafana-capture")
class GrafanaCaptureContract(unittest.TestCase):
    def test_exact_delta(self):
        before={k:0 for k in m.METRICS};after=dict(before);after["aiops_runs_total"]=1
        proof=dict(classification="V3_FULL_ENTERPRISE_INSTALLED_INTAKE_METRIC_READBACK_ONLY",result="PASS",
            aggregation_only=True,action_authorized=False,production_authorized=False,sql_before=before,sql_after=after,
            metrics={k:{"prometheus":v,"grafana":v} for k,v in after.items()},
            run_id="RUN-"+"A"*16,incident_id="INC-N8N-LAB-VCENTER_API_DOWN-INSTALLED1")
        m.verify_delta(proof)
        for k in ("aiops_runs_total","aiops_runs_resolved"):
            x=copy.deepcopy(proof);x["metrics"][k]["grafana"]+=1
            with self.assertRaises(ValueError): m.verify_delta(x)
        compile(m.BROWSER_CODE,"<browser>","exec")
