import tempfile
from http.client import HTTPConnection
import json
import threading
from http.server import ThreadingHTTPServer
from http_demo import Handler
import unittest
from contextlib import closing
from enterprise_clock import EnterpriseClock
from enterprise_parametric import plan,validate_graph,PUBLIC_OBSERVATION_FIELDS
from test_enterprise_context import graph

CFG={"seed":42,"horizon":32,"frequency_pct":100,"min_duration":1,"max_duration":5,"max_users":5}

class ParametricTest(unittest.TestCase):
    def test_public_observations_real_clock_and_http(self):
        with tempfile.TemporaryDirectory() as root:
            clock=EnterpriseClock(root)
            cfg=dict(CFG,horizon=32)
            clock.configure_parametric(cfg,graph())
            calls=[]
            def publish(rows):
                calls.append(rows)
                n=format(len(calls),"x").upper()
                return {"production_authorized":False,"core":{"run":{"mode":"DEMO","run_id":"RUN-"+n*16,"incident_id":"INC-CI-INGEST-"+n.lower()*32}},
                        "stored_evidence":[{"evidence_id":f"E{n}-{i}","payload_hash":str(i)*64} for i in range(4)]}
            self.assertEqual(clock.parametric_observations(),[])
            for tick in range(1,33):
                clock.advance(tick,publish)
            before=len(calls)
            private=clock.parametric_timeline()["records"]
            public=clock.parametric_observations()
            self.assertGreaterEqual(len({r["family"] for r in private}),3)
            self.assertGreater(len(private),len({r["episode_id"] for r in private}))
            self.assertGreater(len({r["resource"] for r in public}),2)
            self.assertEqual(len(private),len(public))
            for original,row in zip(private,public):
                self.assertEqual(set(row),set(PUBLIC_OBSERVATION_FIELDS))
                self.assertEqual(row,{k:original[k] for k in PUBLIC_OBSERVATION_FIELDS})
                self.assertFalse(row["production_authorized"])
                self.assertEqual(row["classification"],"MODEL_GENERATED_OBSERVATION")
            self.assertEqual(public,EnterpriseClock(root).parametric_observations())
            from enterprise_observation_correlation import correlate_observations
            for tick in (8,16,24,32):
                expected=correlate_observations([r for r in public if r["tick"]<=tick],graph(),through_tick=tick)
                self.assertEqual(clock.parametric_correlation(graph(),through_tick=tick),expected)
                self.assertEqual(EnterpriseClock(root).parametric_correlation(graph(),through_tick=tick),expected)
            with self.assertRaises(ValueError):clock.parametric_correlation(graph(),through_tick=33)
            self.assertEqual(len(calls),before)
            http=ThreadingHTTPServer(("127.0.0.1",0),Handler)
            http.enterprise_clock=clock
            thread=threading.Thread(target=http.serve_forever,daemon=True);thread.start()
            def read(headers=None):
                conn=HTTPConnection("127.0.0.1",http.server_port,timeout=5)
                try:
                    conn.request("GET","/api/v1/enterprise-parametric/observations",headers=headers or {})
                    resp=conn.getresponse();return resp.status,json.loads(resp.read())
                finally:conn.close()
            try:
                status,data=read()
                self.assertEqual(status,200)
                self.assertEqual(data["records"],public)
                self.assertEqual(set(data),{"classification","records","observed_outage_established","observed_recovery_established","production_authorized","operational_decision"})
                self.assertFalse(data["observed_outage_established"])
                self.assertFalse(data["observed_recovery_established"])
                self.assertEqual(data["operational_decision"],"DENY")
                self.assertEqual(read(),(200,data))
                for headers in ({"Origin":"https://foreign.invalid"},{"Host":"foreign.invalid"}):
                    status,error=read(headers)
                    self.assertEqual(status,503)
                    self.assertNotIn("records",error)
                with closing(clock.connect()) as db,db:
                    db.execute("UPDATE parametric_ticks SET payload='[]' WHERE tick=1")
                self.assertEqual(read()[0],503)
                with self.assertRaises(ValueError):clock.parametric_observations()
                self.assertEqual(len(calls),before)
            finally:http.shutdown();http.server_close();thread.join(5)

    def test_http_correlation_read_only_and_graph_bound(self):
        from http.server import BaseHTTPRequestHandler
        from enterprise_context import digest
        g=graph()
        raw={"nodes":list(g.nodes.values()),"edges":[{"source_id":a,"target_id":b,"relation_type":r} for a,b,r in g.edges]}
        class Twin(BaseHTTPRequestHandler):
            def do_GET(self):
                if self.path!="/api/twin/graph":
                    self.send_error(404);return
                payload=json.dumps(raw).encode()
                self.send_response(200);self.send_header("Content-Length",str(len(payload)))
                self.end_headers();self.wfile.write(payload)
        with tempfile.TemporaryDirectory() as root:
            clock=EnterpriseClock(root)
            clock.configure_parametric(CFG,g)
            calls=[]
            def publish(rows):
                calls.append(rows)
                n=format(len(calls),"x").upper()
                return {"production_authorized":False,"core":{"run":{"mode":"DEMO","run_id":"RUN-"+n*16,"incident_id":"INC-CI-INGEST-"+n.lower()*32}},
                        "stored_evidence":[{"evidence_id":f"E{n}-{i}","payload_hash":str(i)*64} for i in range(4)]}
            for tick in range(1,17):clock.advance(tick,publish)
            before=len(calls)
            snapshot=clock.parametric_observations()
            twin=ThreadingHTTPServer(("127.0.0.1",0),Twin)
            http=ThreadingHTTPServer(("127.0.0.1",0),Handler)
            http.enterprise_clock=clock
            http.context_config=(twin.server_port,None,None,None)
            threads=[threading.Thread(target=s.serve_forever,daemon=True) for s in (twin,http)]
            for thread in threads:thread.start()
            base="/api/v1/enterprise-parametric/correlation"
            query=base+"?through_tick=16&lookback_ticks=4"
            def read(path=query,headers=None):
                conn=HTTPConnection("127.0.0.1",http.server_port,timeout=5)
                try:
                    conn.request("GET",path,headers=headers or {})
                    resp=conn.getresponse();return resp.status,json.loads(resp.read())
                finally:conn.close()
            try:
                status,data=read()
                self.assertEqual(status,200)
                self.assertEqual(data,clock.parametric_correlation(g,through_tick=16))
                self.assertEqual(data["projection_sha256"],digest({k:v for k,v in data.items() if k!="projection_sha256"}))
                self.assertFalse(data["production_authorized"])
                self.assertFalse(data["action_authorized"])
                self.assertFalse(data["incidents_created"])
                self.assertFalse(data["inference_performed"])
                self.assertFalse(data["causality_established"])
                self.assertGreater(data["unique"],0)
                self.assertEqual(data["detection_review"]["root_cause"],"UNKNOWN")
                self.assertEqual(data["detection_review"]["operational_decision"],"DENY")
                self.assertEqual(sum(data["detection_review"]["counts"].values()),data["detection_review"]["series_count"])
                for invalid in (base,base+"?through_tick=17&lookback_ticks=4",
                                base+"?through_tick=16&lookback_ticks=9",
                                query+"&tenant=other",query+"&through_tick=15",
                                query+"&scenario=CPU_SATURATION",query+"&records=[]",
                                base+"?through_tick=121&lookback_ticks=4"):
                    status,error=read(invalid)
                    self.assertEqual(status,503)
                    self.assertEqual(error["operational_decision"],"DENY")
                    self.assertNotIn("signals",error)
                for headers in ({"Origin":"https://foreign.invalid"},{"Host":"foreign.invalid"},
                                {"Content-Length":"1"},{"Transfer-Encoding":"chunked"}):
                    self.assertEqual(read(headers=headers)[0],503)
                http.enterprise_clock=EnterpriseClock(root)
                self.assertEqual(read(),(200,data))
                self.assertEqual(clock.parametric_observations(),snapshot)
                self.assertEqual(len(calls),before)
                # Graph and journal failures must not return partial candidate data.
                saved=raw["nodes"][:]
                raw["nodes"].clear()
                self.assertEqual(read()[0],503)
                raw["nodes"][:]=saved
                self.assertEqual(read(),(200,data))
                with closing(clock.connect()) as db,db:
                    db.execute("UPDATE parametric_ticks SET payload='[]' WHERE tick=1")
                self.assertEqual(read()[0],503)
                self.assertEqual(len(calls),before)
            finally:
                for s in (http,twin):s.shutdown();s.server_close()
                for thread in threads:thread.join(5)

    def test_canonical_modeled_observation_correlation(self):
        from enterprise_observation_correlation import correlate_observations
        from enterprise_parametric import materialize,PUBLIC_OBSERVATION_FIELDS
        from enterprise_context import digest
        from ingestion_demo import ingest
        from core_ingest import create_and_persist
        from ingestion_store import persist
        rows=plan(CFG)
        private=[r for tick in range(1,33)
                 for r in materialize({"plan":rows},{"tick":tick,"simulated_at":f"2026-01-01T00:{tick:02d}:00Z"})]
        public=[{k:r[k] for k in PUBLIC_OBSERVATION_FIELDS} for r in private]
        g=graph()
        total=set();unsupported=0;counts=0
        for tick in range(4,33,4):
            observed=[r for r in public if r["tick"]<=tick]
            result=correlate_observations(observed,g,through_tick=tick)
            self.assertEqual(result,correlate_observations(observed,g,through_tick=tick))
            self.assertEqual(result["projection_sha256"],digest({k:v for k,v in result.items() if k!="projection_sha256"}))
            self.assertFalse(result["action_authorized"])
            self.assertFalse(result["incidents_created"])
            self.assertFalse(result["inference_performed"])
            unsupported+=len(result["unsupported"])
            counts+=result["unique"]
            for row in result["signals"]:
                self.assertEqual(set(row["enterprise"]),{"occurred_at","asset_id","modeled_observation"})
                total.add(g.nodes[row["resource"]]["type"])
                stored={k:v for k,v in row.items() if k!="resource"}
                raw={"id":row["event_id"],"source":"enterprise-parametric-observation","kind":"metric",
                    "resource":row["resource"],"tenant":"synthetic-demo","synthetic":True,"severity":"warning",
                    "enterprise":row["enterprise"]}
                self.assertEqual(ingest([raw],allow_modeled_observation=True)["incidents"][0]["evidence"][0],stored)
                with self.assertRaises(ValueError):ingest([raw])
                with self.assertRaises(ValueError):create_and_persist([raw],0,"unused",0)
                with self.assertRaises(ValueError):persist([raw],0,"RUN-CI-TEST")
            if result["correlation"]:
                self.assertEqual(result["unique"],result["correlation"]["unique"])
                self.assertFalse(result["correlation"]["causality_established"])
        self.assertGreaterEqual(len(total),3)
        self.assertGreater(counts,0)
        self.assertGreater(unsupported,0)
        known=next(r for r in public if r["metric"]=="cpu_utilization")
        duplicate=correlate_observations([known,known],g,through_tick=known["tick"])
        self.assertEqual((duplicate["received"],duplicate["unique"]),(2,1))
        for bad in (dict(known,scenario_id="CPU_SATURATION"),dict(known,production_authorized=True),
                    dict(known,classification="MEASURED_ISOLATED_WORKLOAD"),dict(known,value=True),
                    dict(known,resource="NODE-CI-ENT-WAN"),dict(known,unit="ms")):
            with self.assertRaises(ValueError):
                correlate_observations([bad],g,through_tick=known["tick"])
        with self.assertRaises(ValueError):
            correlate_observations([dict(known,tick=known["tick"]+1)],g,through_tick=known["tick"])

    def test_threshold_review_multidomain_and_abstention(self):
        from enterprise_observation_correlation import correlate_observations
        from enterprise_context import P,digest
        cases=[
            ("WAN","packet_loss","percent",5),
            ("STORAGE-PAR","capacity_used","percent",90),
            ("IDENTITY","auth_failure_rate","percent",10),
            ("DB-PAY","lock_wait_ms","ms",500),
            ("LINUX-PAR","cpu_utilization","percent",90),
            ("WIN-LYO","memory_utilization","percent",90),
            ("STORAGE-LYO","io_wait_ms","ms",100),
            ("DB-CRM","connection_pool_used","percent",90),
            ("DB-HR","replication_lag_s","seconds",60),
        ]
        def row(case,value,tick=4):
            resource,metric,unit,_=case
            return {"resource":P+resource,"metric":metric,"unit":unit,"tick":tick,
                    "occurred_at":f"2026-01-01T09:0{tick}:00Z","value":value,
                    "classification":"MODEL_GENERATED_OBSERVATION","production_authorized":False}
        g=graph()
        def project(rows):
            return correlate_observations(rows,g,through_tick=4)
        alerts=[row(c,c[3]) for c in cases]
        normal=[row(c,c[3]-1) for c in cases]
        result=project(alerts)
        review=result["detection_review"]
        self.assertEqual(review["series_count"],9)
        self.assertEqual(review["counts"]["UNCORROBORATED_ALERT"],9)
        self.assertEqual(review["alert_correlation"]["unique"],9)
        self.assertEqual(len({a["domain"] for a in review["assessments"]}),5)
        self.assertEqual(project(normal)["detection_review"]["counts"]["BELOW_REVIEW_THRESHOLD"],9)
        self.assertIsNone(project(normal)["detection_review"]["alert_correlation"])
        self.assertEqual(project(alerts+alerts)["detection_review"],review)
        self.assertEqual(project(list(reversed(alerts)))["detection_review"],review)
        self.assertEqual(project(alerts+normal)["detection_review"]["counts"]["CONFLICTING_SAMPLES"],9)
        self.assertIsNone(project(alerts+normal)["detection_review"]["alert_correlation"])
        old=[row(c,c[3],3) for c in cases]
        self.assertEqual(project(old)["detection_review"]["counts"]["NO_CURRENT_SAMPLE"],9)
        self.assertEqual(project(old+normal)["detection_review"]["counts"]["BELOW_REVIEW_THRESHOLD"],9)
        mixed=project([alerts[0],normal[1],alerts[2],normal[2],old[3]])
        mr=mixed["detection_review"]
        self.assertEqual(list(mr["counts"].values()),[1,1,1,1,0])
        self.assertEqual(mr["alert_correlation"]["unique"],1)
        self.assertEqual(project([])["detection_review"]["series_count"],0)
        refs={s["event_id"]:s["sha256"] for s in result["signals"]}
        for a in review["assessments"]:
            self.assertEqual(a["root_cause"],"UNKNOWN")
            self.assertFalse(a["independent_sources_verified"])
            for r in a["signal_refs"]:self.assertEqual(refs[r["event_id"]],r["sha256"])
        for flag in ("observed_outage_established","observed_recovery_established",
                     "action_authorized","production_authorized","thresholds_calibrated"):
            self.assertFalse(review[flag])
        self.assertEqual(result["projection_sha256"],digest({k:v for k,v in result.items() if k!="projection_sha256"}))
        self.assertEqual(review["operational_decision"],"DENY")

    def test_datacenter_profile_directional_alerts_and_persistence(self):
        from enterprise_parametric import DATACENTER_PROFILE,PUBLIC_OBSERVATION_FIELDS
        from enterprise_datacenter_scenarios import SCENARIOS
        from test_enterprise_datacenter_scenarios import graph as dc_graph
        from enterprise_observation_correlation import correlate_observations
        from enterprise_context import P,normalize
        from ingestion_demo import ingest
        g=dc_graph()
        cfg=dict(CFG,catalog_profile=DATACENTER_PROFILE,horizon=120)
        rows=plan(cfg)
        self.assertEqual(rows,plan(cfg))
        self.assertTrue({r[0] for r in SCENARIOS}<={r["scenario_id"] for r in rows})
        validate_graph(rows,g)
        with self.assertRaises((ValueError,KeyError)):validate_graph(rows,graph())
        def row(s,value):
            return {"resource":P+s[1],"metric":s[3],"unit":s[4],"tick":1,
                    "occurred_at":"2026-01-01T09:01:00Z","value":value,
                    "classification":"MODEL_GENERATED_OBSERVATION","production_authorized":False}
        alerts=[row(s,s[6]) for s in SCENARIOS]
        normal=[row(s,s[5]) for s in SCENARIOS]
        result=correlate_observations(alerts,g,through_tick=1)
        review=result["detection_review"]
        self.assertEqual(review["counts"]["UNCORROBORATED_ALERT"],8)
        self.assertEqual(review["alert_correlation"]["unique"],8)
        self.assertEqual(sum("threshold_lte" in a for a in review["assessments"]),5)
        nominal=correlate_observations(normal,g,through_tick=1)["detection_review"]
        self.assertEqual(nominal["counts"]["WITHIN_REVIEW_RANGE"],5)
        self.assertEqual(nominal["counts"]["BELOW_REVIEW_THRESHOLD"],3)
        self.assertIsNone(nominal["alert_correlation"])
        self.assertEqual(correlate_observations(alerts+normal,g,through_tick=1)["detection_review"]["counts"]["CONFLICTING_SAMPLES"],8)
        for signal in result["signals"]:
            raw={"id":signal["event_id"],"kind":"metric","source":"enterprise-parametric-observation",
                 "resource":signal["resource"],"tenant":"synthetic-demo","synthetic":True,"severity":"warning","enterprise":signal["enterprise"]}
            with self.assertRaises(ValueError):ingest([raw])
            with self.assertRaises(ValueError):g.validate_signal(signal["resource"],normalize(signal["enterprise"],"metric"))
        for bad in (dict(alerts[0],value=0.5),dict(alerts[0],resource=P+"NOVA-LYO"),dict(alerts[0],scenario_id="ESXI_HOST_DOWN")):
            with self.assertRaises(ValueError):correlate_observations([bad],g,through_tick=1)
        with tempfile.TemporaryDirectory() as root:
            clock=EnterpriseClock(root)
            cfg=dict(cfg,horizon=32)
            clock.configure_parametric(cfg,g)
            calls=[]
            def publish(records):
                calls.append(records)
                n=format(len(calls),"x").upper()
                return {"production_authorized":False,"core":{"run":{"mode":"DEMO","run_id":"RUN-"+n*16,"incident_id":"INC-CI-INGEST-"+n.lower()*32}},
                        "stored_evidence":[{"evidence_id":f"E{n}-{i}","payload_hash":str(i)*64} for i in range(4)]}
            for tick in range(1,33):clock.advance(tick,publish)
            before=len(calls)
            public=clock.parametric_observations()
            self.assertTrue(all(set(r)==set(PUBLIC_OBSERVATION_FIELDS) for r in public))
            self.assertTrue(any(r["metric"]=="host_health" or r["metric"]=="service_health" for r in public))
            seen=set()
            for tick in range(1,33):
                expected=clock.parametric_correlation(g,through_tick=tick)
                self.assertEqual(EnterpriseClock(root).parametric_correlation(g,through_tick=tick),expected)
                seen.update(a["metric"] for a in expected["detection_review"]["assessments"])
                self.assertFalse(expected["action_authorized"])
            self.assertGreaterEqual(len(seen&{r[3] for r in SCENARIOS}),3)
            self.assertEqual(len(calls),before)
            self.assertEqual(EnterpriseClock(root).parametric_observations(),public)

    def test_seed_bounds_and_population(self):
        rows=plan(CFG)
        self.assertEqual(rows,plan(dict(CFG)))
        self.assertNotEqual(rows,plan(dict(CFG,seed=43)))
        self.assertEqual(len(rows),31)
        self.assertEqual(plan(dict(CFG,frequency_pct=0)),[])
        self.assertGreater(len({x["duration_ticks"] for x in rows}),1)
        self.assertEqual({x["severity"] for x in rows},{"warning","critical"})
        self.assertGreater(len({x["family"] for x in rows}),3)
        validate_graph(rows,graph())
        validate_graph(plan(dict(CFG,max_users=1)),graph())
        self.assertTrue(all(len(x["modeled_exposed_user_ids"])==1 for x in plan(dict(CFG,max_users=1))))
        self.assertTrue(all(x["recovery_tick"]<=CFG["horizon"] for x in rows))
        for bad in (dict(CFG,seed=True),dict(CFG,horizon=121),dict(CFG,min_duration=6),dict(CFG,max_users=6)):
            with self.assertRaises(ValueError): plan(bad)

    def test_config_immutable_restart_and_no_extra_publication(self):
        with tempfile.TemporaryDirectory() as root:
            clock=EnterpriseClock(root)
            calls=[]
            def publish(rows):
                calls.append(rows)
                n=str(len(calls))
                return {"production_authorized":False,"core":{"run":{"mode":"DEMO","run_id":"RUN-"+n*16,"incident_id":"INC-CI-INGEST-"+n*32}},
                        "stored_evidence":[{"evidence_id":f"E{n}-{i}","payload_hash":str(i)*64} for i in range(4)]}
            self.assertEqual(clock.parametric_timeline()["state"],"DISABLED")
            cfg=dict(CFG,horizon=8)
            initial=clock.configure_parametric(cfg,graph())
            self.assertEqual(initial["records"],[])
            self.assertEqual(initial,clock.configure_parametric(cfg,graph()))
            with self.assertRaises(ValueError): clock.configure_parametric(dict(cfg,seed=43),graph())
            for tick in range(1,10):
                clock.advance(tick,publish)
                data=clock.parametric_timeline()
                self.assertEqual(data,EnterpriseClock(root).parametric_timeline())
                self.assertTrue(all(r["tick"]<=tick and not r["observed_outage_established"] for r in data["records"]))
            self.assertEqual(len(calls),2)
            self.assertEqual(data["state"],"HORIZON_COMPLETE")
            self.assertEqual(len({r["episode_id"] for r in data["records"]}),7)
            self.assertEqual(sum(r["phase"]=="MODEL_RECOVERY" for r in data["records"]),7)
            self.assertEqual(data["plan_sha256"],initial["plan_sha256"])
            with closing(clock.connect()) as db,db:
                db.execute("UPDATE parametric_ticks SET payload='[]' WHERE tick=1")
            with self.assertRaises(ValueError): clock.parametric_timeline()
        with tempfile.TemporaryDirectory() as root:
            clock=EnterpriseClock(root)
            clock.advance(1,lambda _:self.fail("nominal cannot publish"))
            with self.assertRaises(ValueError): clock.configure_parametric(CFG,graph())

if __name__=="__main__": unittest.main()
