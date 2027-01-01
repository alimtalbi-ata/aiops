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
    def test_legacy_empty_window_real_seed_topology(self):
        from enterprise_legacy_observation_review import review_legacy,PAIRS
        from enterprise_context import digest
        g=graph()
        report=review_legacy([],g,through_tick=5,lookback_ticks=3)
        self.assertEqual(report["series"],6)
        self.assertEqual(report["counts"]["NO_CURRENT_SAMPLE"],6)
        self.assertEqual(report["occurrences"],0)
        self.assertEqual({(a["resource"],a["metric"]) for a in report["assessments"]},set(PAIRS))
        for a in report["assessments"]:
            self.assertIsNone(a["latest_tick"])
            self.assertIsNone(a["application_id"])
            self.assertIsNone(a["user_id"])
            self.assertEqual(a["sample_values"],[])
            self.assertEqual(a["sample_sha256"],[])
            self.assertEqual(a["sample_status"],"ABSENT_IN_WINDOW")
        self.assertFalse(report["observed_recovery_established"])
        self.assertFalse(report["action_authorized"])
        self.assertEqual(report["projection_sha256"],digest({k:v for k,v in report.items() if k!="projection_sha256"}))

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
                legacy_query=query.replace("/correlation?","/legacy-review?")
                status,legacy=read(legacy_query)
                self.assertEqual(status,200)
                self.assertEqual(legacy["canonical_projection_sha256"],data["projection_sha256"])
                self.assertEqual(legacy["unsupported_occurrences"],len(data["unsupported"]))
                self.assertEqual(legacy["review"]["occurrences"],len(data["unsupported"]))
                self.assertEqual(legacy["review"]["series"],6)
                self.assertEqual(legacy["review"]["classification"],"LEGACY_MODELED_METRIC_REVIEW_ONLY_V2")
                for assessment in legacy["review"]["assessments"]:
                    samples=[u for u in data["unsupported"] if u["resource"]==assessment["resource"] and u["metric"]==assessment["metric"]]
                    self.assertEqual(assessment["latest_tick"],max((u["tick"] for u in samples),default=None))
                    if not samples:
                        self.assertEqual(assessment["sample_status"],"ABSENT_IN_WINDOW")
                        self.assertEqual(assessment["disposition"],"NO_CURRENT_SAMPLE")
                        self.assertEqual(assessment["sample_values"],[])
                        self.assertEqual(assessment["sample_sha256"],[])
                self.assertEqual(legacy["readback_sha256"],digest({k:v for k,v in legacy.items() if k!="readback_sha256"}))
                self.assertFalse(legacy["action_authorized"])
                self.assertFalse(legacy["review"]["canonical_ingestion_qualified"])
                self.assertEqual(legacy["review"]["exposure"],"UNKNOWN")
                for bad in (legacy_query+"&records=[]",legacy_query.replace("16&","17&"),
                            legacy_query.replace("lookback_ticks=4","lookback_ticks=9")):
                    self.assertEqual(read(bad)[0],503)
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
                    self.assertEqual(read(legacy_query,headers=headers)[0],503)
                http.enterprise_clock=EnterpriseClock(root)
                self.assertEqual(read(),(200,data))
                self.assertEqual(read(legacy_query),(200,legacy))
                self.assertEqual(clock.parametric_observations(),snapshot)
                self.assertEqual(len(calls),before)
                # Graph and journal failures must not return partial candidate data.
                saved=raw["nodes"][:]
                raw["nodes"].clear()
                self.assertEqual(read()[0],503)
                self.assertEqual(read(legacy_query)[0],503)
                raw["nodes"][:]=saved
                self.assertEqual(read(),(200,data))
                with closing(clock.connect()) as db,db:
                    db.execute("UPDATE parametric_ticks SET payload='[]' WHERE tick=1")
                self.assertEqual(read()[0],503)
                self.assertEqual(read(legacy_query)[0],503)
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

    def test_legacy_profile_hashes_unchanged_after_facilities_extension(self):
        from enterprise_context import digest
        from enterprise_parametric import DATACENTER_PROFILE,EXPANDED_PROFILE
        expected={DATACENTER_PROFILE:"9455a44361b3bd06f4e564a3fdd0c6f03f19d666f84e403a8453a27be88e1d51",
                  EXPANDED_PROFILE:"0e65d59a72873146395671d8c34dd92699a6806d9e792764a86ba01c6b64a96e"}
        for profile,want in expected.items():
            self.assertEqual(digest(plan(dict(CFG,horizon=120,catalog_profile=profile))),want)

    def test_datacenter_profile_directional_alerts_and_persistence(self):
        from enterprise_parametric import DATACENTER_PROFILE,PUBLIC_OBSERVATION_FIELDS
        from enterprise_datacenter_scenarios import LEGACY_SCENARIOS as SCENARIOS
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

    def test_modeled_dual_model_transport_and_abstention(self):
        from enterprise_observation_correlation import correlate_observations,review_modeled_projection
        from enterprise_context import P,digest
        from test_dual_model_advisory import provider,change
        from test_enterprise_datacenter_scenarios import graph as dc_graph
        from enterprise_datacenter_scenarios import LEGACY_SCENARIOS as SCENARIOS
        g=dc_graph()
        def obs(s,value):
            return {"resource":P+s[1],"metric":s[3],"unit":s[4],"tick":1,
                    "occurred_at":"2026-01-01T09:01:00Z","value":value,
                    "classification":"MODEL_GENERATED_OBSERVATION","production_authorized":False}
        alerts=[obs(s,s[6]) for s in SCENARIOS]
        normal=[obs(s,s[5]) for s in SCENARIOS]
        def run(rows,am=None,cm=None):
            p=correlate_observations(rows,g,through_tick=1)
            with provider("fixture-a","ANALYST",am) as (a,ar),provider("fixture-c","CRITIC",cm) as (c,cr):
                result=review_modeled_projection(p,a,c)
                return p,result,ar,cr
        p,r,ar,cr=run(alerts)
        self.assertEqual(r["state"],"MODELED_ALERT_REVIEWED")
        self.assertEqual([x["status"] for x in r["invocations"]],["VALIDATED","VALIDATED"])
        self.assertEqual([x["total_tokens"] for x in r["invocations"]],[15,15])
        self.assertEqual((len(ar),len(cr)),(1,1))
        wire=json.loads(ar[0]["messages"][1]["content"])
        self.assertEqual(len(wire["candidates"]),8)
        self.assertEqual(set(wire["candidates"][0]),{"candidate_id","evidence_ids","resource","metric","unit","sample_values","threshold","alert_if","tick"})
        refs={s["event_id"]:s["sha256"] for s in p["signals"]}
        for role in ("analyst","critic"):
            for ref in r[role]["observation_refs"]:self.assertEqual(refs[ref["event_id"]],ref["sha256"])
        self.assertEqual(r["observed_evidence"],[])
        self.assertEqual(r["root_cause"],"UNKNOWN")
        self.assertFalse(r["receipt_persisted"])
        self.assertFalse(r["action_authorized"])
        self.assertEqual(r["operational_decision"],"DENY")
        for rows in (normal,alerts+normal,[]):
            _,result,ar,cr=run(rows)
            self.assertEqual(result["state"],"UNKNOWN")
            self.assertEqual((ar,cr),([],[]))
        _,result,ar,cr=run(alerts,am=lambda p,r:change(p,r,evidence_ids=["invented"]))
        self.assertEqual(result["invocations"][0]["status"],"REJECTED")
        self.assertEqual(cr,[])
        _,result,ar,cr=run(alerts,am=lambda p,r:change(p,r,candidate_id=None,evidence_ids=[],verdict="ABSTAIN"))
        self.assertEqual(result["reason"],"MODEL_ABSTAINED")
        self.assertEqual(cr,[])
        _,result,ar,cr=run(alerts,cm=lambda p,r:change(p,r,verdict="CHALLENGE_CANDIDATE"))
        self.assertEqual(result["state"],"DISPUTED")
        with provider("fixture-a","ANALYST") as (a,ar),provider("fixture-c","CRITIC") as (c,cr):
            p["projection_sha256"]="0"*64
            with self.assertRaises(ValueError):review_modeled_projection(p,a,c)
            self.assertEqual((ar,cr),([],[]))

    def test_modeled_ai_http_uses_server_clock_and_shared_runtime(self):
        from http_demo import server
        from unittest.mock import patch
        from test_dual_model_advisory import provider
        from test_enterprise_datacenter_scenarios import graph as dc_graph
        from enterprise_parametric import DATACENTER_PROFILE
        g=dc_graph()
        raw={"nodes":list(g.nodes.values()),"edges":[{"source_id":a,"target_id":b,"relation_type":r} for a,b,r in g.edges]}
        with tempfile.TemporaryDirectory() as root:
            clock=EnterpriseClock(root)
            clock.configure_parametric(dict(CFG,catalog_profile=DATACENTER_PROFILE),g)
            calls=[]
            def publish(records):
                calls.append(records)
                n=format(len(calls),"x").upper()
                return {"production_authorized":False,"core":{"run":{"mode":"DEMO","run_id":"RUN-"+n*16,"incident_id":"INC-CI-INGEST-"+n.lower()*32}},
                        "stored_evidence":[{"evidence_id":f"E{n}-{i}","payload_hash":str(i)*64} for i in range(4)]}
            for tick in range(1,17):clock.advance(tick,publish)
            tick=next(i for i in range(1,17) if clock.parametric_correlation(g,through_tick=i)["detection_review"]["counts"]["UNCORROBORATED_ALERT"])
            before=len(calls)
            with provider("fixture-a","ANALYST") as (a,ar),provider("fixture-c","CRITIC") as (c,cr):
                with server(core_config=(18001,"unused","unused"),context_config=(18101,18102,"NODE-CI-ROOT","unused"),
                            enterprise_clock=clock,ai_providers={"analyst":a,"critic":c}) as http,patch("http_demo.get",return_value=raw):
                    thread=threading.Thread(target=http.serve_forever,daemon=True);thread.start()
                    origin="http://127.0.0.1:%d"%http.server_port
                    path="/api/v1/enterprise-parametric/ai-review"
                    def post(data,extra=None):
                        conn=HTTPConnection("127.0.0.1",http.server_port,timeout=10)
                        try:
                            conn.request("POST",path,body=json.dumps(data),headers={"Origin":origin,"Content-Type":"application/json",**(extra or {})})
                            resp=conn.getresponse();return resp.status,json.loads(resp.read())
                        finally:conn.close()
                    query={"through_tick":tick,"lookback_ticks":4}
                    try:
                        for bad in (dict(query,records=[]),dict(query,providers={}),dict(query,through_tick=17),dict(query,through_tick=True)):
                            self.assertEqual(post(bad)[0],503)
                        self.assertEqual(post(query,{"Origin":"https://foreign.invalid"})[0],503)
                        self.assertEqual(post(query,{"Host":"foreign.invalid"})[0],503)
                        http.ai_runtime.lock.acquire()
                        try:self.assertEqual(post(query)[0],503)
                        finally:http.ai_runtime.lock.release()
                        self.assertEqual((ar,cr),([],[]))
                        status,result=post(query)
                        self.assertEqual(status,200)
                        self.assertEqual(result["state"],"MODELED_ALERT_REVIEWED")
                        self.assertEqual(result["projection_sha256"],clock.parametric_correlation(g,through_tick=tick)["projection_sha256"])
                        self.assertEqual((len(ar),len(cr)),(1,1))
                        self.assertEqual(len(calls),before)
                        self.assertTrue(result["receipt_persisted"])
                        self.assertEqual(post(query),(200,result))
                        self.assertEqual((len(ar),len(cr)),(1,1))
                        from ai_invocation_ledger import InvocationLedger
                        ledger=InvocationLedger(root)
                        def load(**window):return EnterpriseClock(root).parametric_correlation(g,**window)
                        self.assertEqual(ledger.read_modeled(result["review_id"],load),result)
                        def read_receipt(review_id,headers=None):
                            conn=HTTPConnection("127.0.0.1",http.server_port,timeout=5)
                            try:
                                conn.request("GET",path+"?review_id="+review_id,headers=headers or {})
                                resp=conn.getresponse();return resp.status,json.loads(resp.read())
                            finally:conn.close()
                        self.assertEqual(read_receipt(result["review_id"]),(200,result))
                        self.assertEqual(read_receipt(result["review_id"],{"Host":"foreign.invalid"})[0],503)
                        self.assertEqual(read_receipt("MAI-"+"0"*32)[0],503)
                        with self.assertRaises(ValueError):ledger.read_decision(result["review_id"])
                        with closing(clock.connect()) as db,db:
                            self.assertEqual(db.execute("SELECT COUNT(*) FROM ai_invocation_reviews").fetchone()[0],0)
                            self.assertEqual(db.execute("SELECT COUNT(*) FROM ai_decision_handoffs").fetchone()[0],0)
                            self.assertEqual(db.execute("SELECT COUNT(*) FROM ai_modeled_reviews").fetchone()[0],1)
                            db.execute("UPDATE ai_modeled_reviews SET payload_hash=?",("0"*64,))
                        self.assertEqual(read_receipt(result["review_id"])[0],503)
                        self.assertEqual(post(query)[0],503)
                        self.assertEqual((len(ar),len(cr)),(1,1))
                    finally:http.shutdown();thread.join(5)

    def test_modeled_ledger_admission_does_not_lock_clock_database(self):
        from ai_invocation_ledger import InvocationLedger
        from enterprise_observation_correlation import correlate_observations,review_modeled_projection
        from test_dual_model_advisory import provider
        from enterprise_context import P
        from unittest.mock import patch
        import sqlite3
        row={"resource":P+"WAN","metric":"packet_loss","unit":"percent","tick":1,
             "occurred_at":"2026-01-01T09:01:00Z","value":35,
             "classification":"MODEL_GENERATED_OBSERVATION","production_authorized":False}
        projection=correlate_observations([row],graph(),through_tick=1)
        with tempfile.TemporaryDirectory() as root:
            ledger=InvocationLedger(root)
            other=InvocationLedger(root)
            with provider("fixture-a","ANALYST") as (a,ar),provider("fixture-c","CRITIC") as (c,cr):
                def checked(*args,**kwargs):
                    with self.assertRaises(BlockingIOError):other.execute_modeled(projection,a,c)
                    with closing(sqlite3.connect(ledger.clock.path,timeout=0.1)) as db,db:
                        db.execute("BEGIN IMMEDIATE")
                        db.execute("CREATE TABLE IF NOT EXISTS test_concurrent_clock_write(id INTEGER)")
                        db.execute("INSERT INTO test_concurrent_clock_write VALUES(1)")
                    return review_modeled_projection(*args,**kwargs)
                with patch("enterprise_observation_correlation.review_modeled_projection",side_effect=checked):
                    receipt=ledger.execute_modeled(projection,a,c)
                self.assertEqual(other.execute_modeled(projection,a,c),receipt)
                self.assertEqual((len(ar),len(cr)),(1,1))
                with closing(ledger.clock.connect()) as db:
                    self.assertEqual(db.execute("SELECT COUNT(*) FROM test_concurrent_clock_write").fetchone()[0],1)

    def test_modeled_prompt_version_preserves_old_receipts_and_explicit_requalification(self):
        from ai_invocation_ledger import InvocationLedger
        from enterprise_observation_correlation import correlate_observations
        from enterprise_context import P,digest
        from test_dual_model_advisory import provider
        from test_enterprise_datacenter_scenarios import graph as dc_graph
        from unittest.mock import patch
        row={"resource":P+"NAS-LYO","metric":"quota_free_bytes","unit":"bytes","tick":1,
             "occurred_at":"2026-01-01T09:01:00Z","value":0,
             "classification":"MODEL_GENERATED_OBSERVATION","production_authorized":False}
        projection=correlate_observations([row],dc_graph(),through_tick=1)
        with tempfile.TemporaryDirectory() as root:
            ledger=InvocationLedger(root)
            with provider("fixture-a","ANALYST") as (a,ar),provider("fixture-c","CRITIC") as (c,cr):
                with patch("ai_invocation_ledger.MODELED_PROMPT_VERSION","E30_V1"),patch("dual_model_advisory.MODELED_PROMPT_VERSION","E30_V1"):
                    old=ledger.execute_modeled(projection,a,c)
                # Reconstruct the original record shape, before explicit prompt field.
                with closing(ledger.clock.connect()) as db,db:
                    raw=db.execute("SELECT payload FROM ai_modeled_reviews WHERE review_id=?",(old["review_id"],)).fetchone()[0]
                    record=json.loads(raw);record.pop("prompt_version")
                    db.execute("UPDATE ai_modeled_reviews SET payload=?,payload_hash=? WHERE review_id=?",(json.dumps(record),digest(record),old["review_id"]))
                reopened=InvocationLedger(root)
                read=reopened.read_modeled(old["review_id"],lambda **kwargs:projection)
                self.assertEqual(read["invocations"][0]["prompt_version"],"E30_V1")
                new=reopened.execute_modeled(projection,a,c)
                self.assertNotEqual(new["review_id"],old["review_id"])
                self.assertEqual(new["invocations"][0]["prompt_version"],"E30_V2")
                self.assertEqual(reopened.execute_modeled(projection,a,c),new)
                self.assertEqual((len(ar),len(cr)),(2,2))
                self.assertIn("zero equals zero",cr[-1]["messages"][0]["content"])
                self.assertEqual(new["root_cause"],"UNKNOWN")
                self.assertFalse(new["action_authorized"])

    def test_expanded_profile_all_sixteen_catalog_observations(self):
        from enterprise_parametric import EXPANDED_PROFILE,DATACENTER_PROFILE
        from enterprise_catalog_v2 import SCENARIOS
        from enterprise_datacenter_scenarios import LEGACY_SCENARIOS as DC
        from enterprise_observation_correlation import correlate_observations
        from test_enterprise_datacenter_scenarios import graph as dc_graph
        from enterprise_context import P,normalize
        from ingestion_demo import ingest
        g=dc_graph()
        cfg=dict(CFG,catalog_profile=EXPANDED_PROFILE,horizon=120)
        ids=set()
        for seed in (42,43,44):
            rows=plan(dict(cfg,seed=seed))
            self.assertEqual(rows,plan(dict(cfg,seed=seed)))
            validate_graph(rows,g)
            ids.update(r["scenario_id"] for r in rows)
            self.assertTrue(all(not r["modeled_exposed_user_ids"] and r["application_id"] is None
                for r in rows if r["scenario_id"] in {s[0] for s in SCENARIOS}))
        self.assertTrue({r[0] for r in SCENARIOS+list(DC)}<=ids)
        def obs(s,value):
            return {"resource":P+s[1],"metric":s[3],"unit":s[4],"tick":1,
                    "occurred_at":"2026-01-01T09:01:00Z","value":value,
                    "classification":"MODEL_GENERATED_OBSERVATION","production_authorized":False}
        alerts=[obs(s,s[6]) for s in SCENARIOS]
        normal=[obs(s,s[5]) for s in SCENARIOS]
        result=correlate_observations(alerts,g,through_tick=1)
        review=result["detection_review"]
        self.assertEqual(review["profile"],"MODELED_METRIC_REVIEW_V3")
        self.assertEqual(review["counts"]["UNCORROBORATED_ALERT"],16)
        self.assertEqual(review["alert_correlation"]["unique"],16)
        self.assertEqual(sum("threshold_lte" in a for a in review["assessments"]),4)
        self.assertEqual(len(result["unsupported"]),0)
        self.assertEqual(correlate_observations(normal,g,through_tick=1)["detection_review"]["counts"]["UNCORROBORATED_ALERT"],0)
        self.assertEqual(correlate_observations(alerts+normal,g,through_tick=1)["detection_review"]["counts"]["CONFLICTING_SAMPLES"],16)
        self.assertEqual(correlate_observations([obs(DC[0],DC[0][6])],g,through_tick=1)["detection_review"]["profile"],"MODELED_METRIC_REVIEW_V2")
        with self.assertRaises(ValueError):correlate_observations([dict(alerts[0],resource=P+"DNS-PAR")],g,through_tick=1)
        for sig in result["signals"]:
            with self.assertRaises(ValueError):g.validate_signal(sig["resource"],normalize(sig["enterprise"],"metric"))
        with tempfile.TemporaryDirectory() as root:
            clock=EnterpriseClock(root)
            clock.configure_parametric(dict(cfg,horizon=32),g)
            calls=[]
            def publish(records):
                calls.append(records)
                n=format(len(calls),"x").upper()
                return {"production_authorized":False,"core":{"run":{"mode":"DEMO","run_id":"RUN-"+n*16,"incident_id":"INC-CI-INGEST-"+n.lower()*32}},
                        "stored_evidence":[{"evidence_id":f"E{n}-{i}","payload_hash":str(i)*64} for i in range(4)]}
            for tick in range(1,33):clock.advance(tick,publish)
            before=len(calls)
            seen=set()
            for tick in range(1,33):
                expected=clock.parametric_correlation(g,through_tick=tick)
                self.assertEqual(EnterpriseClock(root).parametric_correlation(g,through_tick=tick),expected)
                seen.update(a["metric"] for a in expected["detection_review"]["assessments"])
                self.assertFalse(expected["action_authorized"])
            self.assertGreaterEqual(len(seen&{r[3] for r in SCENARIOS}),3)
            self.assertEqual(len(calls),before)

    def test_full_profile_and_technical_reviews(self):
        from enterprise_parametric import FULL_PROFILE, materialize
        from enterprise_scenarios import CATALOG
        from enterprise_catalog_v2 import SCENARIOS as expanded
        from enterprise_datacenter_scenarios import SCENARIOS, FACILITIES_SCENARIOS, STORAGE_SCENARIOS
        from enterprise_observation_correlation import correlate_observations
        from test_enterprise_datacenter_scenarios import graph as dc_graph
        twin = dc_graph()
        expected = {r[0] for r in [*CATALOG, *expanded, *SCENARIOS]}
        self.assertEqual(len(expected), 59)
        samples = {}
        for seed in range(10):
            cfg = dict(CFG, catalog_profile=FULL_PROFILE, horizon=120, seed=seed)
            rows = plan(cfg)
            self.assertEqual(rows, plan(cfg))
            validate_graph(rows, twin)
            samples.update({r["scenario_id"]: r for r in rows})
        self.assertEqual(set(samples), expected)
        alerts = []
        for definition in FACILITIES_SCENARIOS + STORAGE_SCENARIOS:
            row = samples[definition[0]]
            self.assertIsNone(row["application_id"])
            self.assertEqual(row["modeled_exposed_user_ids"], [])
            step = {"tick": 1, "simulated_at": "2026-01-01T09:01:00Z"}
            item, = materialize({"plan": [dict(row, start_tick=1)]}, step)
            alerts.append({k: item[k] for k in PUBLIC_OBSERVATION_FIELDS})
        self.assertEqual(len(alerts), 19)
        normal = [dict(a, value=r[5]) for a,r in zip(alerts, FACILITIES_SCENARIOS+STORAGE_SCENARIOS)]
        def review(batch):
            result = correlate_observations(batch, twin, through_tick=1)
            self.assertEqual(result["unsupported"], [])
            self.assertFalse(result["action_authorized"])
            return result["detection_review"]
        active = review(alerts)
        self.assertEqual(active["counts"]["UNCORROBORATED_ALERT"], 19)
        self.assertEqual({a["domain"] for a in active["assessments"]
                          if a["metric"]=="replication_lag_seconds"}, {"san_volume","object_bucket"})
        self.assertEqual(review(normal)["counts"]["UNCORROBORATED_ALERT"], 0)
        self.assertEqual(review(alerts+normal)["counts"]["CONFLICTING_SAMPLES"], 19)
        for a in alerts:
            with self.assertRaises(ValueError):
                review([dict(a, unit="invalid")])
            with self.assertRaises(ValueError):
                review([dict(a, resource=next(x["resource"] for x in alerts if x["metric"]=="node_health")
                             if a["metric"]!="node_health" else alerts[0]["resource"])])

    def test_full_profile_reopen(self):
        from enterprise_parametric import FULL_PROFILE
        from test_enterprise_datacenter_scenarios import graph as dc_graph
        twin = dc_graph()
        with tempfile.TemporaryDirectory() as root:
            clock = EnterpriseClock(root)
            clock.configure_parametric(dict(CFG, catalog_profile=FULL_PROFILE, horizon=8), twin)
            clock.advance(1, lambda _: self.fail("no publication expected"))
            first = clock.parametric_correlation(twin, through_tick=1)
            self.assertEqual(first["unsupported"], [])
            self.assertEqual(first["detection_review"]["assessments"][0]["domain"], "object_bucket")
            self.assertEqual(EnterpriseClock(root).parametric_correlation(twin, through_tick=1), first)
            for item in clock.parametric_observations():
                self.assertEqual(set(item), set(PUBLIC_OBSERVATION_FIELDS))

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
