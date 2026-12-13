import unittest
from novashop_lab import catalog, collect, records, fresh_records, SCENARIOS, READY, API_RAW, topology, topology_impact, verify_topology
from ingestion_demo import ingest
from enterprise_catalog_contract import catalog_projection

class NovaShopLabTests(unittest.TestCase):
    def sample(self,scenario,value,oldest=995,**kwargs):
        return collect(scenario,reader=lambda p,q,t: oldest if q.startswith("min(timestamp(") else value,clock=lambda:1000,**kwargs)
    def test_catalog_binding(self):
        projection=catalog_projection()
        self.assertEqual(projection["novashop_lab"]["scenarios"],catalog())
        ids={row["incident_type"] for row in projection["items"]}
        self.assertEqual(len(catalog()),10)
        for row in catalog():
            self.assertIn(row["incident_type"],ids)
            self.assertIs(row["action_authorized"],False)
            self.assertIs(row["production_authorized"],False)
    def test_thresholds_and_existing_ingestion(self):
        for scenario,row in SCENARIOS.items():
            value=1 if row[6]=="boolean" and row[4]=="gt" else row[5]+1 if row[4]=="gt" else 0
            with self.subTest(scenario=scenario):
                observation=self.sample(scenario,value)
                batch=records(observation)
                self.assertEqual(batch,records(observation))
                result=ingest(batch)["incidents"][0]
                self.assertEqual(result["resource"],observation["resource"])
                self.assertEqual(result["rca"]["status"],"UNKNOWN")
                self.assertEqual(result["policy"],"DENY")
                self.assertIs(result["production_authorized"],False)
                self.assertIn(scenario,result["evidence"][0]["enterprise"]["message"])
    def test_normal_no_incident(self):
        for scenario,row in SCENARIOS.items():
            result=self.sample(scenario,row[5])
            self.assertFalse(result["triggered"])
            with self.assertRaises(ValueError): records(result)
    def test_stale_nonfinite_and_future(self):
        for value,oldest in ((1,900),(1,1001),(float("nan"),995),(-1,995)):
            with self.assertRaises(ValueError): self.sample("NOVASHOP_LATENCY",value,oldest)
    def test_live_publication_freshness(self):
        row=self.sample("NOVASHOP_REDIS_DOWN",0)
        self.assertEqual(fresh_records(row,clock=lambda:1015),records(row))
        for now in (999,1015.001,1021,float("nan")):
            with self.subTest(now=now), self.assertRaises(ValueError):
                fresh_records(row,clock=lambda:now)
        # Historical evidence stays reproducible but cannot be republished live.
        self.assertEqual(records(row),records(row))
    def test_novashop_publication_evidence_binding(self):
        import hashlib, json
        from unittest.mock import patch
        from core_ingest import create_and_persist
        snapshot=self.sample("NOVASHOP_REDIS_DOWN",0)
        batch=fresh_records(snapshot,clock=lambda:1001)
        correlation=ingest(batch)
        incident=correlation["incidents"][0]
        digest=lambda value: hashlib.sha256(json.dumps(value,sort_keys=True,separators=(",",":")).encode()).hexdigest()
        rid="RUN-0123456789ABCDEF"
        iid="INC-CI-INGEST-"+digest(incident)[:32]
        run={"run_id":rid,"incident_id":iid,"mode":"DEMO","status":"CREATED"}
        event=incident["evidence"][0]
        doc={"run_id":rid,"incident_id":iid,"signal":event,"correlation_id":incident["id"],"resource":incident["resource"]}
        ref={"evidence_id":"EVD-0123456789ABCDEF","payload_hash":digest(doc)}
        row={**ref,"source":"v3-synthetic-ingestion","provenance":{"run_id":rid,"synthetic":True},"payload":doc}
        created={"core":{"run":run},"correlation":correlation,"production_authorized":False}
        with patch("core_ingest.create_run",return_value=created) as create, patch("ingestion_store.persist",return_value={"stored_evidence":[ref]}) as store, patch("bounded_http_transport.get_ingestion_evidence",return_value={"items":[row]}) as read, patch("core_ingest.record_ingestion_policy") as policy:
            result=create_and_persist(batch,1810,"t"*32,1815)
            create.assert_called_once_with(batch,1810,"t"*32)
            store.assert_called_once_with(batch,1815,rid,core_config=(1810,"t"*32))
            read.assert_called_once_with(1815,rid)
            policy.assert_called_once_with(1810,"t"*32,run,[ref],[ref])
            self.assertEqual(result["stored_evidence"],[ref])
            self.assertEqual(incident["resource"],"novashop-redis")
            self.assertEqual(incident["rca"]["status"],"UNKNOWN")
            self.assertIs(result["production_authorized"],False)
    def test_collection_combined_age_and_clock_rollback(self):
        for end in (1006,999):
            times=iter((1000,end))
            with self.subTest(end=end), self.assertRaises(ValueError):
                collect("NOVASHOP_REDIS_DOWN",
                        reader=lambda p,q,t: 985 if q.startswith("min(timestamp(") else 0,
                        clock=lambda:next(times))
    def test_replica_target(self):
        self.assertTrue(self.sample("NOVASHOP_API_LOSS",3,expected_replicas=4)["triggered"])
        self.assertFalse(self.sample("NOVASHOP_API_LOSS",3,expected_replicas=3)["triggered"])
        with self.assertRaises(ValueError): self.sample("NOVASHOP_API_LOSS",3,expected_replicas=99)
    def test_health_is_not_scrape(self):
        self.assertEqual(READY,'sum(probe_success{job="shop-api-health"})')
        self.assertEqual(API_RAW,'probe_success{job="shop-api-health"}')
        self.assertNotIn("up{",READY)
    def test_invalid_observation_binding(self):
        for field,value in (("unit","ms"),("threshold",0),("value",0),("comparison","lt"),("oldest_sample_at",900),("production_authorized",True),("classification","MODEL_GENERATED")):
            with self.subTest(field=field):
                row=self.sample("NOVASHOP_LATENCY",1)
                row[field]=value
                with self.assertRaises(ValueError): records(row)
    def test_modeled_topology_scope(self):
        graph=topology()
        self.assertEqual(len(graph["nodes"]),10)
        self.assertEqual(len(graph["edges"]),16)
        self.assertEqual(verify_topology(graph),graph)
        projection=catalog_projection()["novashop_lab"]
        self.assertEqual(projection["topology"],graph)
        self.assertEqual(len(projection["impact_links"]),len(SCENARIOS))
        for scenario in SCENARIOS:
            link=topology_impact(scenario)
            self.assertIn(link["twin_root"],{n["node_id"] for n in graph["nodes"]})
            self.assertFalse(link["observed_outage_established"])
            self.assertFalse(link["action_authorized"])
        impact=topology_impact("NOVASHOP_S3_DOWN")
        self.assertEqual({n["node_id"].rsplit("-",1)[1] for n in impact["potential_capabilities"]},{"IMAGES","TEXTS","VIDEOS"})
    def test_topology_rejects_foreign_missing_and_duplicate(self):
        graph=topology()
        graph["edges"][0]["target_id"]="NODE-CI-ROOT"
        with self.assertRaises(ValueError): verify_topology(graph)
        graph=topology(); graph["nodes"].pop()
        with self.assertRaises(ValueError): verify_topology(graph)
        graph=topology(); graph["edges"].append(dict(graph["edges"][0]))
        with self.assertRaises(ValueError): verify_topology(graph)
    def test_novashop_ledger_replay_and_foreign_evidence(self):
        import tempfile
        from copy import deepcopy
        from enterprise_context import digest
        from ai_invocation_ledger import InvocationLedger
        from test_dual_model_advisory import provider
        from contextlib import closing
        obs=self.sample("NOVASHOP_S3_LATENCY",0.9)
        incident=ingest(records(obs))["incidents"][0]
        run={"run_id":"RUN-1234567890ABCDEF","incident_id":"INC-CI-INGEST-"+digest(incident)[:32],"mode":"DEMO","status":"CREATED"}
        payload={"run_id":run["run_id"],"incident_id":run["incident_id"],"signal":incident["evidence"][0],
                 "correlation_id":incident["id"],"resource":incident["resource"]}
        case={"observation":obs,"impact":topology_impact(obs["scenario_id"]),"run":run,
              "evidence":[{"evidence_id":"EVD-1234567890ABCDEF","payload_hash":digest(payload)}],"rca":"UNKNOWN","policy":"DENY"}
        def reader(rid):
            if rid!=run["run_id"]: raise ValueError("foreign Run")
            return deepcopy(case)
        with tempfile.TemporaryDirectory() as root,provider("fixture-a","ANALYST") as (a,ar),provider("fixture-c","CRITIC") as (c,cr):
            ledger=InvocationLedger(root)
            saved=ledger.execute_novashop(reader,run["run_id"],a,c)
            self.assertEqual(saved["assessment"]["state"],"OBSERVATION_SUPPORTED")
            self.assertEqual(InvocationLedger(root).read_novashop(saved["review_id"],reader,run["run_id"],a,c),saved)
            self.assertEqual(ledger.execute_novashop(reader,run["run_id"],a,c),saved)
            self.assertEqual((len(ar),len(cr)),(1,1))
            old=case["evidence"][0]["payload_hash"]
            case["evidence"][0]["payload_hash"]="0"*64
            with self.assertRaises(ValueError): ledger.read_novashop(saved["review_id"],reader,run["run_id"],a,c)
            case["evidence"][0]["payload_hash"]=old
            with closing(ledger.clock.connect()) as db,db:
                db.execute("UPDATE ai_novashop_reviews SET payload_hash=?",("0"*64,))
            with self.assertRaises(ValueError): ledger.read_novashop(saved["review_id"],reader,run["run_id"],a,c)
    def test_novashop_versioned_numeric_wire_and_historical_readback(self):
        from unittest.mock import patch
        from copy import deepcopy
        from enterprise_context import digest
        from novashop_ai_review import candidate,wire_context,review,validate_assessment,PROMPT_DOMAINS
        obs=self.sample("NOVASHOP_S3_MEDIA_MISSING",1)
        incident=ingest(records(obs))["incidents"][0]
        run={"run_id":"RUN-1234567890ABCDEF","incident_id":"INC-CI-INGEST-"+digest(incident)[:32],"mode":"DEMO","status":"CREATED"}
        payload={"run_id":run["run_id"],"incident_id":run["incident_id"],"signal":incident["evidence"][0],
                 "correlation_id":incident["id"],"resource":incident["resource"]}
        case={"observation":obs,"impact":topology_impact(obs["scenario_id"]),"run":run,
              "evidence":[{"evidence_id":"EVD-1234567890ABCDEF","payload_hash":digest(payload)}],"rca":"UNKNOWN","policy":"DENY"}
        item,_=candidate(case)
        old={"classification":"NOVASHOP_HISTORICAL_THRESHOLD_ONLY","candidates":[item]}
        self.assertEqual(wire_context(item,"E33_V1"),old)
        self.assertEqual(wire_context(item,"E33_V2"),old)
        self.assertEqual(wire_context(item,"E33_V3"),{"classification":"HISTORICAL_NUMERIC_PREDICATE_ONLY","candidates":[
            {"candidate_id":"C001","evidence_ids":["E001"],"left":1,"operator":">","right":0}]})
        providers=[{"model":"fixture-a","endpoint":"http://127.0.0.1:18001/v1/chat/completions"},
                   {"model":"fixture-c","endpoint":"http://127.0.0.1:18002/v1/chat/completions"}]
        for version in PROMPT_DOMAINS:
            for verdict,state in (("AGREE_CANDIDATE","OBSERVATION_SUPPORTED"),("CHALLENGE_CANDIDATE","DISPUTED"),("ABSTAIN","UNKNOWN")):
                def fake(role,provider,payload,timeout,domain):
                    self.assertEqual(domain,PROMPT_DOMAINS[version])
                    self.assertEqual({k:v for k,v in payload.items() if k!="analyst_selection"},wire_context(item,version))
                    answer={"candidate_id":"C001","evidence_ids":["E001"],"verdict":"SELECT_CANDIDATE" if role=="ANALYST" else verdict}
                    if answer["verdict"]=="ABSTAIN":answer.update(candidate_id=None,evidence_ids=[])
                    return answer,{"role":role,"model":provider["model"],"prompt_version":version,
                        "request_bytes":100,"request_count":1,"retry_count":0,"cost":None,"ttft_ms":None,
                        "provider_identity_attested":False,"usage_source":"unavailable","prompt_tokens":None,
                        "completion_tokens":None,"total_tokens":None,"latency_ms":1,"status":"RECEIVED"}
                with patch("novashop_ai_review.PROMPT_VERSION",version),patch("novashop_ai_review.call",side_effect=fake):
                    out=review(case,*providers)
                self.assertEqual(out["state"],state)
                self.assertEqual(validate_assessment(case,out,providers),out)
                self.assertFalse(out["action_authorized"])
                tampered=deepcopy(out);tampered["context_sha256"]="0"*64
                tampered["review_sha256"]=digest({k:v for k,v in tampered.items() if k!="review_sha256"})
                with self.assertRaises(ValueError):validate_assessment(case,tampered,providers)
    def test_foreign_resource(self):
        row=self.sample("NOVASHOP_LATENCY",1)
        row["resource"]="production"
        with self.assertRaises(ValueError): records(row)

if __name__=="__main__": unittest.main()
