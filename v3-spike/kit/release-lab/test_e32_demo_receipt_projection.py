from copy import deepcopy
import json
import unittest
from e32_demo_receipt_projection import project,digest,SOURCE,MODELS,ROLES,PHASES
def fixture():
    h={"run_id":"RUN-"+"A"*16,"incident_id":"INC-CI-INGEST-"+"a"*32,"review_id":"PAI-"+"b"*32,"target_id":"c"*32}
    samples={p:{"successes":s} for p,s in zip(PHASES,(5,0,0))}
    rec={"verification":{"measurements":samples}}
    j={"classification":"E32_CACHE_RECIPE_RECEIPTS_JOINED_ONLY","source_sha":SOURCE,**h,
       "component_verdict":"NOT_RECOVERED","verify_record_sha256":digest(rec),"probe_successes":{p:v["successes"] for p,v in samples.items()},"production_authorized":False}
    w=[{"phase":p,"started_at_utc":f"2026-12-12T10:00:0{i}.000000000Z","ended_at_utc":f"2026-12-12T10:00:0{i}.100000000Z","attempts":5,"successes":samples[p]["successes"],"probe_sha256":digest(samples[p])} for i,p in enumerate(PHASES)]
    p={"classification":"E32_LAB_VERIFY_MEASUREMENT_WINDOWS_ONLY","source_sha":SOURCE,**{k:h[k] for k in ("run_id","incident_id","target_id")},"verify_record_sha256":digest(rec),"windows":w,"continuous_series":False,"production_authorized":False}
    p["projection_sha256"]=digest(p)
    calls=[{"role":r,"model":m,"status":"VALIDATED","prompt_version":"E32_V1","request_count":1,"retry_count":0,"latency_ms":2.5,"provider_identity_attested":False,"usage_source":"provider_reported","prompt_tokens":4,"completion_tokens":2,"total_tokens":6,"secret":"NEVER_EXPORT"} for r,m in zip(ROLES,MODELS)]
    o={"classification":"V3_E32_INDEPENDENT_CACHE_OWNER_ONLY","result":"OWNER_WINDOW_CLOSED","source_sha":SOURCE,"production_authorized":False,"recipe_expected_verdict":"NOT_RECOVERED","owner_handoff":h,"owner_verify":{"verification":{"record":rec,"record_sha256":digest(rec)}},"review_attempts":[{"review_id":h["review_id"],"incident_type":"CACHE_CONNECTION_FAILURE","state":"OBSERVATION_SUPPORTED","invocations":calls}],"measurement_window_readback":{"result":"PASS","projection":p}}
    return o,j
class Tests(unittest.TestCase):
    def test_exact(self):
        o,j=fixture();v=project(o,j)
        self.assertEqual(v["model_receipts"]["result"],"PASS")
        self.assertEqual(v["measurement_windows"]["result"],"PASS")
        self.assertNotIn("NEVER_EXPORT",json.dumps(v))
        self.assertEqual([x["successes"] for x in v["measurement_windows"]["items"]],[5,0,0])
    def test_missing_sidecar(self):
        o,j=fixture();del o["measurement_window_readback"]
        self.assertEqual(project(o,j)["measurement_windows"],{"result":"NOT_AVAILABLE","items":[]})
    def test_mutations(self):
        o,j=fixture()
        for k,v in (("review_id","PAI-"+"d"*32),("state","DISPUTED")):
            b=deepcopy(o);b["review_attempts"][0][k]=v
            self.assertEqual(project(b,j)["model_receipts"]["result"],"NOT_AVAILABLE")
        for k,v in (("total_tokens",7),("retry_count",1),("model","foreign")):
            b=deepcopy(o);b["review_attempts"][0]["invocations"][0][k]=v
            self.assertEqual(project(b,j)["model_receipts"]["result"],"NOT_AVAILABLE")
        b=deepcopy(o);b["measurement_window_readback"]["projection"]["windows"][2]["successes"]=5
        self.assertEqual(project(b,j)["measurement_windows"]["result"],"NOT_AVAILABLE")
    def test_foreign_run(self):
        o,j=fixture();j["run_id"]="RUN-"+"B"*16
        with self.assertRaises(ValueError):project(o,j)
