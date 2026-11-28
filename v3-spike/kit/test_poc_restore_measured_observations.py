"""Contract tests for the measured observation restore receipt; no database writes."""
import copy
import hashlib
import json
import unittest
from poc_restore_measured_observations import canonical, verify


def fixture():
    receipt={"classification":"MULTIASSET_MEASURED_SYNTHETIC_LAB","result":"PASS",
             "production_authorized":False,"incidents":[]}
    data={}
    for i in range(2):
        rid="RUN-"+f"{i+1:016X}"
        iid="INC-CI-INGEST-"+f"{i+1:032x}"
        resource="NODE-CI-ROOT" if i==0 else "NODE-CI-ENT-ASSET-LYO"
        asset="NODE-CI-ENT-ASSET-PAR" if i==0 else resource
        app="NODE-CI-ENT-APP-PAY" if i==0 else "NODE-CI-ENT-APP-HR"
        ep={"run_id":rid,"incident_id":iid,"resource":resource,"application":app,
            "baseline_ms":10.0,"incident_ms":120.0,"evidence_sha256":{},"rca_evidence_ids":[]}
        rows=[]
        for j,(phase,value) in enumerate((("baseline",10.0),("incident",120.0))):
            eid="EVD-"+f"{i*4+j+1:016X}"
            scope={"asset_id":asset,"application_id":app,"occurred_at":f"2026-11-28T17:00:0{j}Z",
                   "measurement":{"classification":"MEASURED_SYNTHETIC_LAB","method":"HTTP_MONOTONIC_MEDIAN_5","samples_ms":[value]*5}}
            sig={"event_id":f"m{j}","source":"metric:lab","enterprise":scope,
                 "observation":{"phase":phase,"value":value,"metric":"latency_ms"}}
            doc={"run_id":rid,"incident_id":iid,"resource":resource,"signal":sig}
            h=hashlib.sha256(canonical(doc).encode()).hexdigest()
            ep["evidence_sha256"][eid]=h
            ep["rca_evidence_ids"].append(eid)
            rows.append({"evidence":{"evidence_id":eid,"source":"v3-synthetic-ingestion","payload":doc,
                                     "payload_hash":h,"provenance":{"synthetic":True,"run_id":rid}},
                         "observation":{"observation_id":"OBS-"+hashlib.sha256(("V3-LAB-OBS:"+eid).encode()).hexdigest()[:32],
                            "evidence_id":eid,"node_id":asset,"value":value,"unit":"ms","metric":"latency_ms",
                            "status":"UNKNOWN","observed_at":scope["occurred_at"].replace("Z","+00:00"),
                            "payload":{"classification":"V3_MEASURED_LAB_OBSERVATION","run_id":rid,"incident_id":iid,
                                       "tenant_scope":"synthetic-demo","evidence_sha256":h,"resource":resource,
                                       "event_id":sig["event_id"],"phase":phase,"enterprise":scope,"production_authorized":False}}})
        for j in (3,4):
            ep["evidence_sha256"]["EVD-"+f"{i*4+j:016X}"]="a"*64
        receipt["incidents"].append(ep)
        data[rid]=sorted(rows,key=lambda x:x["observation"]["observation_id"])
    return receipt,data


class MeasuredRestoreTest(unittest.TestCase):
    def check(self,receipt,data):
        def query(sql):
            self.assertTrue(sql.startswith("SELECT "))
            self.assertIn("LEFT JOIN aiops.evidence",sql)
            rid=next(r for r in data if r in sql)
            return json.dumps(data[rid]).encode()
        return verify(query,receipt)

    def test_exact_four_observations(self):
        r,d=fixture()
        self.assertEqual(self.check(r,d)["observations"],4)
        self.assertEqual(self.check(r,d),self.check(r,d))

    def test_missing_duplicate_or_changed_row_rejected(self):
        r,d=fixture()
        rid=next(iter(d))
        for mode in ("missing","duplicate","value","time","hash","asset"):
            changed=copy.deepcopy(d)
            rows=changed[rid]
            if mode=="missing": rows.pop()
            elif mode=="duplicate": rows[1]=copy.deepcopy(rows[0])
            elif mode=="value": rows[0]["observation"]["value"]=999
            elif mode=="time": rows[0]["observation"]["observed_at"]="2026-11-28T18:00:00+00:00"
            elif mode=="hash": rows[0]["evidence"]["payload_hash"]="b"*64
            else: rows[0]["observation"]["node_id"]="NODE-CI-FOREIGN"
            with self.subTest(mode=mode), self.assertRaises(ValueError):
                self.check(r,changed)

    def test_malformed_run_refused_before_query(self):
        r,_=fixture()
        r["incidents"][0]["run_id"]="bad'"
        with self.assertRaises(ValueError):
            verify(lambda sql:self.fail("unexpected SQL"),r)
