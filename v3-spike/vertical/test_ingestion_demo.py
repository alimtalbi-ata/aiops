import unittest
from ingestion_demo import ingest

class IngestionTest(unittest.TestCase):
    def test_correlation(self):
        a=dict(id="m1",kind="metric",source="monitor",resource="demo-node",severity="critical",tenant="synthetic-demo",synthetic=True)
        b=dict(a,id="l1",kind="log",source="application")
        result=ingest([a,b,a])
        self.assertEqual(result["ingestion"]["unique"],2)
        self.assertEqual(len(result["incidents"]),1)
        self.assertEqual(result["incidents"][0]["alert_count"],2)
        self.assertEqual(result["incidents"][0]["rca"]["status"],"UNKNOWN")
        with self.assertRaises(ValueError):
            ingest([dict(a,synthetic=False)])
        with self.assertRaises(ValueError):
            ingest([a,dict(a,severity="warning")])

    def test_observation_integrity(self):
        a=dict(id="m1",kind="metric",source="monitor",resource="NODE-CI-ROOT",severity="critical",tenant="synthetic-demo",synthetic=True,
               observation={"metric":"latency_ms","phase":"baseline","value":40})
        b=dict(a,id="m2",observation=dict(a["observation"],phase="incident",value=160))
        evidence=ingest([a,b,a])["incidents"][0]["evidence"]
        self.assertEqual([x["observation"]["value"] for x in evidence],[40,160])
        changed=dict(a,observation=dict(a["observation"],value=41))
        self.assertNotEqual(evidence[0]["sha256"],ingest([changed])["incidents"][0]["evidence"][0]["sha256"])
        with self.assertRaises(ValueError):
            ingest([a,changed])
        for value in (True,0,-1,float("nan"),float("inf"),1e10,"40"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                ingest([dict(a,observation=dict(a["observation"],value=value))])
        with self.assertRaises(ValueError):
            ingest([dict(a,kind="log")])
        with self.assertRaises(ValueError):
            ingest([dict(a,observation=dict(a["observation"],metric="unknown"))])

    def test_recovery_requires_measured_samples(self):
        a=dict(id="r1",kind="metric",source="monitor",resource="NODE-CI-ROOT",severity="critical",tenant="synthetic-demo",synthetic=True,
               observation={"metric":"latency_ms","phase":"recovery","value":11})
        with self.assertRaises(ValueError):ingest([a])
        a["enterprise"]={"asset_id":"NODE-CI-ENT-ASSET-PAR","application_id":"NODE-CI-ENT-APP-PAY","occurred_at":"2026-01-01T09:00:00Z",
                         "measurement":{"classification":"MEASURED_SYNTHETIC_LAB","method":"HTTP_MONOTONIC_MEDIAN_5","samples_ms":[10,11,11,12,13]}}
        self.assertEqual(ingest([a])["incidents"][0]["evidence"][0]["observation"]["phase"],"recovery")
        with self.assertRaises(ValueError):ingest([dict(a,observation=dict(a["observation"],value=12))])

    def test_http(self):
        import json
        import threading
        from urllib.request import Request,urlopen
        from urllib.error import HTTPError
        from http_demo import server
        a=dict(id="m1",kind="metric",source="monitor",resource="demo-node",severity="critical",tenant="synthetic-demo",synthetic=True)
        with server() as http:
            thread=threading.Thread(target=http.serve_forever,daemon=True)
            thread.start()
            origin="http://127.0.0.1:%d"%http.server_port
            def send(rows):
                return urlopen(Request(origin+"/api/v1/ingest",data=json.dumps(rows).encode(),headers={"Origin":origin,"Content-Type":"application/json"}),timeout=5)
            try:
                with send([a,dict(a,id="l1",kind="log")]) as response:
                    result=json.load(response)
                    self.assertEqual(result["incidents"][0]["alert_count"],2)
                with self.assertRaises(HTTPError) as err:
                    send([dict(a,synthetic=False)])
                self.assertEqual(err.exception.code,503)
            finally:
                http.shutdown()
                thread.join(5)


class IngestionPolicyWiringTest(unittest.TestCase):
    def fixture(self):
        import hashlib, json
        records=[dict(id="m1",kind="metric",source="monitor",resource="NODE-CI-ROOT",
                      severity="critical",tenant="synthetic-demo",synthetic=True)]
        correlation=ingest(records)
        incident=correlation["incidents"][0]
        digest=lambda value: hashlib.sha256(json.dumps(value,sort_keys=True,separators=(",",":")).encode()).hexdigest()
        rid="RUN-0123456789ABCDEF"
        iid="INC-CI-INGEST-"+digest(incident)[:32]
        run={"run_id":rid,"incident_id":iid,"mode":"DEMO","status":"CREATED"}
        event=incident["evidence"][0]
        doc={"run_id":rid,"incident_id":iid,"signal":event,"correlation_id":incident["id"],"resource":incident["resource"]}
        ref={"evidence_id":"EVD-0123456789ABCDEF","payload_hash":digest(doc)}
        row={**ref,"source":"v3-synthetic-ingestion","provenance":{"run_id":rid,"synthetic":True},"payload":doc}
        return records,correlation,run,ref,row

    def test_exact_readback_before_policy_and_stable_publication_shape(self):
        from unittest.mock import patch
        from core_ingest import create_and_persist
        records,correlation,run,ref,row=self.fixture()
        created={"core":{"run":run},"correlation":correlation,"production_authorized":False}
        with patch("core_ingest.create_run",return_value=created), patch("ingestion_store.persist",return_value={"stored_evidence":[ref]}) as persist, patch("bounded_http_transport.get_ingestion_evidence",return_value={"items":[row]}) as read, patch("core_ingest.record_ingestion_policy") as policy:
            result=create_and_persist(records,1810,"t"*32,1815)
            persist.assert_called_once_with(records,1815,run["run_id"],core_config=(1810,"t"*32),token="t"*32)
            read.assert_called_once_with(1815,run["run_id"],token="t"*32)
            policy.assert_called_once_with(1810,"t"*32,run,[ref],[ref])
            self.assertEqual(set(result),{"core","correlation","production_authorized","stored_evidence"})

    def test_foreign_or_missing_evidence_never_calls_policy(self):
        from unittest.mock import patch
        from core_ingest import create_and_persist
        records,correlation,run,ref,row=self.fixture()
        for rows in ([],[row,row],[dict(row,provenance={"synthetic":True,"run_id":"foreign"})],
                     [dict(row,payload=dict(row["payload"],resource="foreign"))]):
            with self.subTest(rows=rows), patch("core_ingest.create_run",return_value={"core":{"run":run},"correlation":correlation,"production_authorized":False}), patch("ingestion_store.persist",return_value={"stored_evidence":[ref]}), patch("bounded_http_transport.get_ingestion_evidence",return_value={"items":rows}), patch("core_ingest.record_ingestion_policy") as policy:
                with self.assertRaises(ValueError):
                    create_and_persist(records,1810,"t"*32,1815)
                policy.assert_not_called()

    def test_oversize_correlation_rejected_before_core_write(self):
        from unittest.mock import patch
        from core_ingest import create_and_persist
        records,_,_,_,_=self.fixture()
        batch=[dict(records[0],id="m"+str(i)) for i in range(21)]
        with patch("core_ingest.create_run") as create:
            with self.assertRaises(ValueError):
                create_and_persist(batch,1810,"t"*32,1815)
            create.assert_not_called()
