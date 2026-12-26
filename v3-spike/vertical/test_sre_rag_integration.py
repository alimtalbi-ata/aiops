import unittest
from unittest.mock import Mock, patch
from enterprise_context import digest
from enterprise_hybrid import METHOD
from historical_rag_context import build
from sre_skill_candidate import candidate

class SreRagIntegrationTests(unittest.TestCase):
    def test_opt_in_and_collision(self):
        resource="NODE-CI-ENT-K8S-PAR"
        rid="RUN-"+"A"*16
        row=candidate(resource)
        history={"groups":[{"resource":resource,"signals":[{"evidence_refs":[{"run_id":rid,"evidence_id":"EV-1"}]}]}],"run_ids":[rid],"undated":[]}
        baseline={"analyst":{"candidates_truncated":False,"correlation_sha256":"a"*64,"graph_sha256":"b"*64}}
        query=" ".join(resource.lower().split("-")[3:])+" triage runbook"
        retrieval={"classification":"SYNTHETIC_HYBRID_RETRIEVAL_E9","method":METHOD,"logical_tick":3,"query_sha256":digest(query),"operational_decision":"DENY","production_authorized":False,"llm_inference_performed":False,"citations":[]}
        clock=Mock()
        clock.historical_documents.return_value={"state":"HISTORICAL_LOGICAL_VERSION","logical_tick":3,"catalog_sha256":"c"*64,"hybrid_retrieval":retrieval,"case_retrieval":retrieval}
        ref={"reference_id":row["id"],"version":1,"sha256":row["sha256"],"approval_effective_tick":3,"approved_excerpt":row["text"],"observed_evidence":False}
        with patch("historical_rag_context.assess",return_value=baseline), patch("sre_catalog_activation.approved_excerpts",return_value={"references":[ref]}) as approval:
            original=build(history,clock,approved_excerpts=True)
            self.assertEqual(original,build(history,clock,approved_excerpts=True,include_sre=False))
            approval.assert_not_called()
            enabled=build(history,clock,approved_excerpts=True,include_sre=True)
            self.assertEqual(enabled["reference_count"],1)
            self.assertFalse(enabled["runs"][0]["references"][0]["observed_evidence"])
            self.assertEqual(enabled["operational_decision"],"DENY")
            approval.assert_called_once_with(clock,resource,3)
            ref["reference_id"]="EV-1"
            with self.assertRaises(ValueError):
                build(history,clock,approved_excerpts=True,include_sre=True)
        with self.assertRaises(ValueError):
            build(history,clock,include_sre=True)

    def test_ledger_opt_in(self):
        from ai_invocation_ledger import InvocationLedger
        ledger=InvocationLedger.__new__(InvocationLedger)
        ledger.clock=Mock()
        history={}
        context={"context":"fixture"}
        def review(*args,**kwargs):
            kwargs["context_sink"](context)
            return {"state":"UNKNOWN"}
        def execute(history,perform,*,rag_context):
            result=perform()
            self.assertEqual(rag_context,[context])
            return result
        with patch.object(ledger,"_execute",side_effect=execute), patch("rag_model_advisory.review_with_rag",side_effect=review) as model:
            ledger.execute_rag(history,{}, {})
            self.assertNotIn("include_sre",model.call_args.kwargs)
            ledger.execute_rag(history,{}, {},include_sre=True)
            self.assertIs(model.call_args.kwargs["include_sre"],True)
            with self.assertRaises(ValueError):
                ledger.execute_rag(history,{}, {},include_sre="true")
            self.assertEqual(model.call_count,2)

    def test_sre_decision_projection(self):
        from learned_decision_projection import project_sre_references,validate_sre_projection
        from copy import deepcopy
        resource="NODE-CI-ENT-K8S-PAR"
        rid="RUN-"+"A"*16
        doc=candidate(resource)
        cid="REF-"+digest({"run_id":rid,"reference_id":doc["id"],"sha256":doc["sha256"]})
        ref={"citation_id":cid,"reference_id":doc["id"],"run_id":rid,"resource":resource,
             "sha256":doc["sha256"],"version":1,"observed_evidence":False}
        context={"production_authorized":False,"candidates":[{"candidate_id":"C1","reference_context":[ref]}]}
        record={"context_sha256":digest(context)}
        assessment={**record,"reference_reviews":{"ANALYST":{cid:"APPLICABLE_CHECK"},"CRITIC":{cid:"NOT_APPLICABLE"}}}
        decision={"run_ids":[rid],"analyst":{"candidate_id":"C1","reference_ids":[cid]},
                  "critic":{"candidate_id":"C1","reference_ids":[]}}
        result=project_sre_references(record,assessment,context,decision)
        self.assertEqual(result,[{**ref,"model_reviews":{"ANALYST":"APPLICABLE_CHECK","CRITIC":"NOT_APPLICABLE"}}])
        decision["sre_references"]=result
        validate_sre_projection(decision)
        for key,value in (("sha256","b"*64),("observed_evidence",True),("resource","NODE-CI-ENT-FOREIGN")):
            bad=deepcopy(decision)
            bad["sre_references"][0][key]=value
            with self.assertRaises(ValueError):validate_sre_projection(bad)
        bad=deepcopy(decision)
        bad["sre_references"][0]["model_reviews"]["CRITIC"]="APPLICABLE_CHECK"
        with self.assertRaises(ValueError):validate_sre_projection(bad)

    def test_sre_sqlite_readback(self):
        import tempfile,json
        from contextlib import closing
        from datetime import datetime,timezone
        from ai_invocation_ledger import InvocationLedger
        with tempfile.TemporaryDirectory() as root,tempfile.TemporaryDirectory() as restored:
            ledger=InvocationLedger(root)
            rid="RUN-"+"A"*16
            review_id="AI-"+"a"*32
            record={"classification":"SYNTHETIC_AI_INVOCATION_LEDGER_E23","review_id":review_id,
                    "recorded_at":datetime.now(timezone.utc).isoformat(),"run_ids":[rid,"RUN-"+"B"*16],
                    "correlation_sha256":"a"*64,"context_sha256":"b"*64,"state":"UNKNOWN",
                    "invocations":[],"production_authorized":False,"operational_decision":"DENY"}
            doc=candidate("NODE-CI-ENT-K8S-PAR")
            cid="REF-"+digest({"run_id":rid,"reference_id":doc["id"],"sha256":doc["sha256"]})
            ref={"citation_id":cid,"reference_id":doc["id"],"run_id":rid,"resource":"NODE-CI-ENT-K8S-PAR",
                 "sha256":doc["sha256"],"version":1,"observed_evidence":False,"model_reviews":{"ANALYST":"UNCERTAIN"}}
            # Storage fixture only: no claim of actual validated model invocation.
            decision={"classification":"SYNTHETIC_AI_DECISION_HANDOFF","review_id":review_id,
                      "receipt_sha256":digest(record),"run_ids":record["run_ids"],"context_sha256":record["context_sha256"],
                      "state":"UNKNOWN","analyst":{"candidate_id":"C1","reference_ids":[]},"critic":None,
                      "observed_evidence":[],"action_authorized":False,"production_authorized":False,
                      "operational_decision":"DENY","sre_references":[ref]}
            ledger._store(record,decision)
            reopened=InvocationLedger(root)
            expected=reopened.read_decision(review_id)
            self.assertEqual(expected["decision"],decision)
            from gamma_ai_telemetry import decision_snapshot
            self.assertEqual(decision_snapshot(reopened.clock,review_id,record["run_ids"])["decision"],decision)
            backup=InvocationLedger(restored)
            with closing(reopened.clock.connect()) as src,closing(backup.clock.connect()) as dest:src.backup(dest)
            self.assertEqual(backup.read_decision(review_id),expected)
            ref["observed_evidence"]=True
            with closing(backup.clock.connect()) as db,db:
                db.execute("UPDATE ai_decision_handoffs SET payload=?,payload_hash=? WHERE review_id=?",
                           (json.dumps(decision),digest(decision),review_id))
            with self.assertRaises(ValueError):backup.read_decision(review_id)
            with self.assertRaises(ValueError):
                decision_snapshot(backup.clock,review_id,record["run_ids"])


    def test_runtime_sre_opt_in(self):
        from ai_runtime import AdvisoryRuntime
        from threading import Lock
        for enabled in (False, True):
            with self.subTest(enabled=enabled):
                runtime=AdvisoryRuntime.__new__(AdvisoryRuntime)
                runtime.include_sre=enabled
                runtime.lock=Lock()
                runtime.providers=({}, {})
                runtime.ledger=Mock()
                history={"run_ids":["RUN-"+"A"*16]}
                result={"review_id":"AI-"+"a"*32,"receipt_sha256":"a"*64,
                        "assessment":{"invocations":[]}}
                runtime.ledger.execute_rag.return_value=result
                runtime.ledger.read.return_value={"receipt_sha256":result["receipt_sha256"],
                    "record":{"invocations":[],"run_ids":history["run_ids"]}}
                response=runtime.execute(lambda:history)
                options={"include_sre":True} if enabled else {}
                runtime.ledger.execute_rag.assert_called_once_with(history,{}, {},timeout_seconds=120,**options)
                self.assertEqual(response["operational_decision"],"DENY")
                self.assertIs(response["production_authorized"],False)
                self.assertFalse(runtime.lock.locked())
                runtime.ledger.read.return_value["receipt_sha256"]="b"*64
                with self.assertRaises(ValueError):
                    runtime.execute(lambda:history)
                self.assertFalse(runtime.lock.locked())
        for invalid in ("true",1,None,[]):
            with self.assertRaisesRegex(ValueError,"invalid SRE mode"):
                AdvisoryRuntime(None,{},include_sre=invalid)

    def test_runtime_default_sre_disabled(self):
        from ai_runtime import AdvisoryRuntime
        from pathlib import Path
        clock=Mock()
        clock.path=Path("/tmp/sre-test/clock/ledger.sqlite")
        with patch("ai_runtime.provider_pair",return_value=({},{})), patch("ai_runtime.InvocationLedger") as ledger:
            ledger.return_value.clock.path=clock.path
            self.assertIs(AdvisoryRuntime(clock,{}).include_sre,False)
            self.assertIs(AdvisoryRuntime(clock,{},include_sre=True).include_sre,True)


    def test_http_sre_startup_opt_in(self):
        from http_demo import server
        from ai_invocation_ledger import InvocationLedger
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as root:
            clock=InvocationLedger(root).clock
            config=dict(enterprise_clock=clock,ai_providers={},
                        core_config=(18001,"fixture","fixture"),
                        context_config=(18002,18003,"fixture","fixture"))
            with patch("ai_runtime.AdvisoryRuntime") as runtime:
                for enabled in (False,True):
                    with server(**config,include_sre=enabled) as http:
                        self.assertEqual(http.server_address[0],"127.0.0.1")
                        runtime.assert_called_with(clock,{},(http.server_port,18001,18002,18003,None),
                                                   include_sre=enabled)
                for overrides in ({"port":18080},{"container_lab":True},
                                  {"historical_container_lab":True},{"enterprise_proxy_history":object()},
                                  {"enterprise_clock":None},{"ai_providers":None}):
                    with self.subTest(overrides=overrides):
                        with self.assertRaisesRegex(ValueError,"explicit isolated advisory LAB"):
                            server(**dict(config,**overrides),include_sre=True)
                for invalid in (1,"true",None):
                    with self.assertRaisesRegex(ValueError,"explicit isolated advisory LAB"):
                        server(**config,include_sre=invalid)
                with patch.object(clock,"_historical_read_only",True,create=True):
                    with self.assertRaisesRegex(ValueError,"explicit isolated advisory LAB"):
                        server(**config,include_sre=True)


    def test_kubernetes_durable_campaign(self):
        from enterprise_clock import EnterpriseClock
        from sre_catalog_activation import persist_candidate,record_approval
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as root:
            clock=EnterpriseClock(root)
            calls=[]
            def publish(rows):
                calls.append(rows)
                number=len(calls)
                return {"production_authorized":False,
                        "core":{"run":{"mode":"DEMO","run_id":f"RUN-{number:016X}",
                                       "incident_id":f"INC-CI-INGEST-{number:032x}"}},
                        "stored_evidence":[{"evidence_id":f"E{number}-{i}","payload_hash":str(i)*64}
                                           for i in range(4)]}
            resources=("NODE-CI-ENT-K8S-PAR","NODE-CI-ENT-POD-PAY")
            clock.advance(1,publish)
            for resource in resources: persist_candidate(clock,resource)
            clock.advance(2,publish)
            for resource in resources: record_approval(clock,resource)
            clock.advance(3,publish)
            result=clock.capture_scenarios(3,publish,campaign="SRE_K8S")
            self.assertEqual(result["state"],"PUBLISHED")
            self.assertEqual([r["scenario_id"] for r in result["incidents"]],
                             ["K8S_CAPACITY","POD_CRASH_LOOP"])
            self.assertEqual([r["resource"] for r in result["incidents"]],list(resources))
            self.assertEqual(sum(len(r["evidence"]) for r in result["incidents"]),8)
            self.assertEqual(len({r["run_id"] for r in result["incidents"]}),2)
            count=len(calls)
            clock=EnterpriseClock(root)
            self.assertEqual(clock.capture_scenarios(3,publish,campaign="SRE_K8S"),result)
            self.assertEqual(clock.status()["latest"]["scenario_capture"],result)
            with self.assertRaises(ValueError): clock.capture_scenarios(3,publish)
            with self.assertRaises(ValueError): clock.capture_scenarios(3,publish,campaign="unknown")
            self.assertEqual(len(calls),count)


    def test_http_kubernetes_campaign_selection(self):
        import json
        import threading
        from urllib.request import Request,urlopen
        from urllib.error import HTTPError
        from tempfile import TemporaryDirectory
        from enterprise_clock import EnterpriseClock
        from http_demo import server
        with TemporaryDirectory() as root:
            clock=EnterpriseClock(root)
            config=dict(enterprise_clock=clock,ai_providers={},
                        core_config=(18001,"fixture","fixture"),
                        context_config=(18002,18003,"fixture","fixture"))
            with patch("ai_runtime.AdvisoryRuntime"), patch.object(clock,"capture_scenarios",
                    return_value={"state":"PUBLISHED"}) as capture:
                for enabled,campaign in ((False,"LEGACY"),(True,"SRE_K8S")):
                    with server(**config,include_sre=enabled) as http:
                        thread=threading.Thread(target=http.serve_forever,daemon=True)
                        thread.start()
                        base=f"http://127.0.0.1:{http.server_port}"
                        def post(payload):
                            req=Request(base+"/api/v1/enterprise-clock/capture-scenarios",
                                        data=json.dumps(payload).encode(),
                                        headers={"Origin":base,"Content-Type":"application/json"})
                            with urlopen(req,timeout=5) as response:
                                return json.load(response)
                        try:
                            capture.reset_mock()
                            self.assertEqual(post({"expected_tick":3}),{"state":"PUBLISHED"})
                            args,kwargs=capture.call_args
                            self.assertEqual(args[0],3)
                            self.assertTrue(callable(args[1]))
                            self.assertEqual(kwargs,{"campaign":campaign})
                            with self.assertRaises(HTTPError):
                                post({"expected_tick":3,"campaign":"SRE_K8S"})
                            self.assertEqual(capture.call_count,1)
                        finally:
                            http.shutdown()
                            thread.join(5)


    def test_dgx_default_provider_contract(self):
        import json
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from ai_runtime import read_config,provider_pair
        from dual_model_advisory import config,DGX_ENDPOINT,DGX_MODEL
        dgx={"endpoint":DGX_ENDPOINT,"model":DGX_MODEL}
        with TemporaryDirectory() as root:
            root=Path(root)
            default=read_config(root)
            self.assertEqual(default,{"analyst":dgx,"critic":dgx})
            self.assertEqual(provider_pair(default),(dgx,dgx))
            with self.assertRaises(ValueError):provider_pair(default,(8000,))
            for invalid in (dict(dgx,endpoint="http://10.79.94.32:8000/v1/chat/completions"),
                            dict(dgx,model="unreviewed"),dict(dgx,endpoint=DGX_ENDPOINT+"/")):
                with self.assertRaises(ValueError):config(invalid)
            local={role:{"endpoint":f"http://127.0.0.1:{port}/v1/chat/completions","model":role}
                   for role,port in (("analyst",18011),("critic",18012))}
            path=root/"ai-runtime.json"
            path.write_text(json.dumps(local))
            path.chmod(0o600)
            self.assertEqual(read_config(root),local)
            with self.assertRaises(ValueError):
                provider_pair({"analyst":local["analyst"],"critic":local["analyst"]})
            path.chmod(0o644)
            with self.assertRaises(ValueError):read_config(root)
