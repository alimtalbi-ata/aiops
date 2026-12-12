import unittest
from unittest.mock import patch

import storage_p2b_core_probe as core

RID="RUN-2222222222222222"
SIM="RUN-1111111111111111"
NONCE="a"*32
IID="INC-CI-STORAGE-OCI-"+NONCE
P=dict(scenario_id="SAN_REPLICATION_LAG",sim_run_id=SIM,
       simulator_instance="11111111-2222-4444-8888-111111111111",
       revision=2,profile="powermax",target="lab-array-01",input_sha256="b"*64)
SELECT=dict(P,run_id=RID,incident_id=IID,version=1,synthetic=True,mode="DEMO",status="CREATED")


class CoreTransport(unittest.TestCase):
    def test_existing_two_posts_followed_by_authoritative_read(self):
        calls=[]
        def http(path,doc):
            calls.append((path,doc))
            if path=="/api/incidents":
                return dict(incident_id=IID,state="OPEN",synthetic=True)
            return dict(run_id=RID,mode="DEMO",status="CREATED",version=1,scenario_id=P["scenario_id"])
        def read(id):
            calls.append(("sql-read",id))
            return SELECT
        result=core.serve(dict(op="admit",nonce=NONCE,binding=P),http,read)
        self.assertEqual(result,SELECT)
        self.assertEqual([x[0] for x in calls],["/api/incidents","/api/runs","sql-read"])
        self.assertEqual(calls[0][1]["payload"]["input_sha256"],P["input_sha256"])
        self.assertEqual(calls[1][1]["incident_id"],IID)

    def test_reject_out_of_scope_without_any_calls(self):
        def never(*args):
            self.fail("unexpected I/O")
        for x in [dict(op="execute",run_id=RID),dict(op="admit",nonce=NONCE,binding=dict(P,profile="powerscale")),
                  dict(op="admit",nonce=NONCE,binding=dict(P,scenario_id="SAN_CAPACITY")),
                  dict(op="admit",nonce=NONCE,binding=dict(P,revision=True))]:
            with self.assertRaises(core.Refused):
                core.serve(x,never,never)

    def test_foreign_incident_stops_after_first_post(self):
        calls=[]
        def wrong(path,doc):
            calls.append(path)
            return dict(incident_id="INC-FOREIGN",state="OPEN",synthetic=True)
        with self.assertRaisesRegex(core.Refused,"core_foreign_incident"):
            core.serve(dict(op="admit",nonce=NONCE,binding=P),wrong,
                       lambda x:self.fail("unexpected read"))
        self.assertEqual(calls,["/api/incidents"])

    def test_wrong_read_and_route_are_rejected(self):
        with self.assertRaisesRegex(core.Refused,"core_foreign_read"):
            core.serve(dict(op="read",run_id=RID),read=lambda _:dict(SELECT,incident_id="INC-FOREIGN"))
        with patch.dict(core.os.environ,{"AIOPS_INTERNAL_TOKEN":"test"}), patch.object(core,"HTTPConnection") as connector:
            with self.assertRaisesRegex(core.Refused,"core_route_refused"):
                core._request("/api/runs/"+RID+"/execute",{})
            connector.assert_not_called()


if __name__=="__main__":
    unittest.main()
