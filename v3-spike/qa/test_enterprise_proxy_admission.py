"""Real SQLite journal/guard and local probes; model/product transport fixtures."""
from contextlib import closing,ExitStack
from copy import deepcopy
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"vertical"))
from enterprise_proxy_guarded_publication import GuardedEnterpriseProxyPublisher
from enterprise_proxy_preaction import EnterprisePreactionOwner
from enterprise_proxy_archive import ROOTS
from enterprise_proxy_policy_preflight import prepare,SCOPES
from enterprise_proxy_admission_journal import EnterpriseProxyAdmissionJournal,EnterpriseProxyHistoryReader
from worker.v3_autonomous_contract import validate_enterprise_proxy_consumption
from worker.v3_enterprise_proxy_transport import execute_enterprise_proxy_transport
from enterprise_proxy_owner_http import enterprise_proxy_owner_server
from enterprise_proxy_verify_evidence import comparison_rows,bind_comparison,publish_comparison,persist_comparison,read_persisted_comparison
from collector_admission_fence import initialize,provision
from authority_restore_guard_candidate import provision_witness
from ai_invocation_ledger import InvocationLedger
from lab_enterprise_component_proxies import EnterpriseProxy,KINDS,digest
from ingestion_demo import ingest
from test_enterprise_proxy_guarded_publication import graph
from test_enterprise_proxy_preaction_binding import context
from test_enterprise_proxy_preaction_review import answer
from test_enterprise_proxy_ai_review import A,C,RID


class AdmissionTests(unittest.TestCase):
    def exercise(self,kind,mode):
        with tempfile.TemporaryDirectory() as root,ExitStack() as stack:
            authority=stack.enter_context(closing(sqlite3.connect(Path(root)/"authority.db",check_same_thread=False)))
            witness=stack.enter_context(closing(sqlite3.connect(Path(root)/"witness.db",check_same_thread=False)))
            scope=("synthetic-demo",ROOTS[kind],"COLLECTOR-enterprise-proxy")
            target=stack.enter_context(EnterpriseProxy(kind))
            import hmac,hashlib
            key=hmac.new(bytes.fromhex("a"*64),f"enterprise-proxy:{'b'*40}:{target.target_id}".encode(),hashlib.sha256).hexdigest()
            initialize(authority);provision(authority,scope,key);provision_witness(authority,witness)
            guard=GuardedEnterpriseProxyPublisher(authority,witness,scope,key,0,graph())
            ledger=InvocationLedger(root)
            owner=EnterprisePreactionOwner(target);target.inject();observation=owner.observe()
            ctx=None
            def load(rid):
                if rid!=RID or ctx is None:raise ValueError("unavailable")
                return deepcopy(ctx)
            def write(rows,*args):
                nonlocal ctx
                ctx=context(rows)
                ctx[0]["run"].update(incident_id="INC-CI-INGEST-"+digest(ingest(rows)["incidents"][0])[:32],scenario_id="CI-INGEST",status="CREATED")
                return {"core":ctx[0],"production_authorized":False,"stored_evidence":ctx[1]["evidence"]}
            def respond(*args,**kwargs):
                o,v=answer(*args,**kwargs)
                if mode=="dispute" and args[0]=="CRITIC":o["verdict"]="CHALLENGE_CANDIDATE"
                return o,v
            with patch("enterprise_proxy_preaction_review.call",side_effect=respond),patch("core_ingest.create_and_persist",side_effect=write):
                record=ledger.execute_enterprise_preaction(owner,observation,18110,"fixture",18112,load,A,C,
                    publication_guard=None if mode=="unguarded" else guard)
            enabled=True
            def connect():return sqlite3.connect(Path(root)/"admission.db")
            def journal():
                return EnterpriseProxyAdmissionJournal(connect,ledger=ledger,owner=owner,receipt=observation,
                    review_id=record["review_id"],run_id=RID,read_context=load,publication_guard=guard,enabled=lambda:enabled)
            j=journal()
            if mode in ("dispute","unguarded"):
                with self.assertRaises((ValueError,KeyError)):j.issue(record["review_id"])
                return
            if mode=="witness":
                witness.execute("UPDATE guard SET digest=?",("0"*64,));witness.commit()
                with self.assertRaises(ValueError):j.issue(record["review_id"])
                return
            with self.assertRaises(ValueError):
                prepare(ledger,owner,observation,record["review_id"],RID,load,publication_guard=guard)
            prepared=prepare(ledger,owner,observation,record["review_id"],RID,load,publication_guard=guard,enabled=True)
            self.assertEqual(prepared["max_attempts"],0)
            self.assertFalse(prepared["action_authorized"])
            self.assertEqual(prepared["deadline_monotonic_ns"],owner.admission_deadline(observation))
            with self.assertRaises(ValueError):j.issue("EPAI-"+"f"*32)
            grant=j.issue(record["review_id"])
            with self.assertRaises(ValueError):journal().issue(record["review_id"])
            if mode=="expired":
                with patch("enterprise_proxy_preaction.time.monotonic_ns",return_value=prepared["deadline_monotonic_ns"]):
                    with self.assertRaises(ValueError):j.consume(grant["admission_id"],grant["admission_sha256"],RID)
                self.assertIsNone(j.read(grant["admission_id"])["consumed_at"])
                return
            if mode=="disabled":
                enabled=False
                with self.assertRaises(ValueError):j.consume(grant["admission_id"],grant["admission_sha256"],RID)
                self.assertIsNone(j.read(grant["admission_id"])["consumed_at"])
                return
            if mode=="transport":
                import json
                from http.client import HTTPConnection
                args={**grant,"review_id":record["review_id"],"plan_sha256":digest(prepared)}
                calls=[]
                with enterprise_proxy_owner_server(j,action_token="b"*64,read_token="c"*64,enabled=lambda:True) as port:
                    def transport(method,path,body,token=None):
                        calls.append((method,path))
                        conn=HTTPConnection("127.0.0.1",port,timeout=25)
                        try:
                            auth=token or ("b"*64 if method=="POST" else "c"*64)
                            conn.request(method,path,None if body is None else json.dumps(body),
                                         {"Authorization":"Bearer "+auth,"Content-Type":"application/json"})
                            res=conn.getresponse();data=json.loads(res.read())
                            if res.status!=200:raise ValueError("private owner rejected request")
                            return data
                        finally:conn.close()
                    with self.assertRaises(ValueError):
                        transport("GET","/internal/enterprise-proxy/plan/"+grant["admission_id"],None,"b"*64)
                    with self.assertRaises(ValueError):
                        transport("POST","/internal/enterprise-proxy/restore",{"workflow_id":RID,**args},"c"*64)
                    calls.clear()
                    result=execute_enterprise_proxy_transport(RID,args,lambda _:deepcopy(ctx[0]["run"]),transport)
                    self.assertEqual([x[0] for x in calls],["GET","POST","GET","GET"])
                    self.assertEqual(result["status"],"FIXTURE_ACTION_COMPLETED")
                    self.assertFalse(result["worker_action_verified"])
                    with self.assertRaises(ValueError):
                        execute_enterprise_proxy_transport(RID,args,lambda _:deepcopy(ctx[0]["run"]),transport)
                    self.assertEqual(sum(m=="POST" for m,_ in calls),1)
                self.assertEqual(target.state,"RESTORED")
                self.assertEqual(j.read_fixture_action(grant["admission_id"]),result)
                return
            if mode.startswith("action"):
                args={**grant,"review_id":record["review_id"],"plan_sha256":digest(prepared)}
                with self.assertRaises(ValueError):j.execute_fixture_once(args,execution_enabled=lambda:False)
                self.assertIsNone(j.read(grant["admission_id"])["consumed_at"])
                if mode=="action_failure":
                    with patch.object(target,"restore",side_effect=ValueError("uncertain effect")) as effect:
                        with self.assertRaises(ValueError):j.execute_fixture_once(args,execution_enabled=lambda:True)
                        effect.assert_called_once()
                        self.assertIsNotNone(j.read(grant["admission_id"])["consumed_at"])
                        with self.assertRaises(ValueError):journal().execute_fixture_once(args,execution_enabled=lambda:True)
                        effect.assert_called_once()
                    with self.assertRaises(ValueError):j.read_fixture_action(grant["admission_id"])
                    return
                with patch.object(target,"restore",wraps=target.restore) as effect:
                    result=j.execute_fixture_once(args,execution_enabled=lambda:True)
                    effect.assert_called_once_with(target_id=target.target_id)
                    self.assertEqual(target.state,"RESTORED")
                    self.assertEqual(result["status"],"FIXTURE_ACTION_COMPLETED")
                    self.assertFalse(result["worker_action_verified"])
                    self.assertFalse(result["learn_eligible"])
                    self.assertEqual(journal().read_fixture_action(grant["admission_id"]),result)
                    with self.assertRaises(ValueError):journal().execute_fixture_once(args,execution_enabled=lambda:True)
                    effect.assert_called_once()
                if mode.startswith("action_verify"):
                    if mode=="action_verify_not_recovered":
                        # Independent residual fault injected by the test controller,
                        # after completion receipt, never by the Verify algorithm.
                        if kind=="NAS_PROTOCOL_UNAVAILABLE":
                            target.path.rename(target.path.with_suffix(".offline"))
                        else:target.fault.set()
                    if mode=="action_verify_expired":
                        with patch("enterprise_proxy_admission_journal.time.monotonic_ns",return_value=j._live_completion[2]+60_000_000_001):
                            with self.assertRaises(ValueError):j.verify_and_record_fixture(args)
                        return
                    with self.assertRaises(ValueError):journal().verify_and_record_fixture(args)
                    with patch.object(target,"restore",side_effect=AssertionError("Verify must not restore")) as effect:
                        verified=j.verify_and_record_fixture(args)
                        effect.assert_not_called()
                    v=verified["record"]["verification"]
                    expected="NOT_RECOVERED" if mode=="action_verify_not_recovered" else "RECOVERED"
                    self.assertEqual(v["component_verdict"],expected)
                    self.assertEqual(len(v["measurements"]["after"]["samples"]),5)
                    self.assertFalse(v["worker_action_verified"])
                    self.assertFalse(v["learn_eligible"])
                    self.assertFalse(v["causality_established"])
                    with patch.object(target,"probe",side_effect=AssertionError("historical read must not probe")):
                        self.assertEqual(journal().read_fixture_verify(grant["admission_id"]),verified)
                    with self.assertRaises(ValueError):j.verify_and_record_fixture(args)
                    if mode=="action_verify_compare_failure":
                        with patch("enterprise_proxy_verify_evidence.publish_comparison",side_effect=ValueError("partial product publication")) as write:
                            with self.assertRaises(ValueError):persist_comparison(j,grant["admission_id"],lambda rows:None,load)
                            with self.assertRaises(ValueError):persist_comparison(j,grant["admission_id"],lambda rows:None,load)
                            write.assert_called_once()
                        with self.assertRaises(ValueError):read_persisted_comparison(j,grant["admission_id"],load)
                        return
                    if mode in ("action_verify_publish","action_verify_not_recovered","action_verify_gamma"):
                        compare_id="RUN-"+"B"*16
                        # Distinct synthetic product readbacks, same trusted original.
                        def publish_rows(rows):
                            nonlocal comparison
                            comparison=context(rows)
                            comparison[0]["run"].update(run_id=compare_id,incident_id="INC-CI-INGEST-"+digest(ingest(rows)["incidents"][0])[:32])
                            comparison[1]["run_id"]=compare_id
                            for field in ("evidence","verified_signals"):
                                for i,item in enumerate(comparison[1][field]):
                                    item["evidence_id"]="EVD-"+format(i+101,"016X")
                            return compare_id
                        comparison=None
                        def reader(rid):
                            if rid==RID:return load(rid)
                            if rid==compare_id and comparison is not None:return deepcopy(comparison)
                            raise ValueError("foreign run")
                        with patch.object(target,"probe",side_effect=AssertionError("historical comparison must not probe")),patch.object(target,"restore",side_effect=AssertionError("historical comparison must not restore")):
                            first=persist_comparison(j,grant["admission_id"],publish_rows,reader)
                            with patch("enterprise_proxy_verify_evidence.publish_comparison",side_effect=AssertionError("completed comparison must not publish")) as write:
                                self.assertEqual(first,persist_comparison(j,grant["admission_id"],publish_rows,reader))
                                write.assert_not_called()
                            def readonly():return sqlite3.connect((Path(root)/"admission.db").as_uri()+"?mode=ro",uri=True)
                            history=EnterpriseProxyHistoryReader(readonly,clock=ledger.clock,review_id=record["review_id"],
                                    run_id=RID,read_context=reader,publication_guard=guard)
                            self.assertFalse(hasattr(history,"_owner"))
                            for name in ("issue","consume","execute_fixture_once","verify_and_record_fixture"):
                                self.assertFalse(hasattr(history,name))
                            self.assertEqual(history.read_fixture_action(grant["admission_id"]),result)
                            self.assertEqual(history.read_fixture_verify(grant["admission_id"]),verified)
                            self.assertEqual(read_persisted_comparison(history,grant["admission_id"],reader),first)
                            with self.assertRaises(ValueError):persist_comparison(history,grant["admission_id"],publish_rows,reader)
                            with self.assertRaises(ValueError):publish_comparison(history,grant["admission_id"],publish_rows,reader)
                            self.assertEqual(first,bind_comparison(j,grant["admission_id"],compare_id,reader))
                            self.assertEqual(first["component_verdict"],expected)
                            # A trusted Temporal reader is a fixture here; the action
                            # and all SQLite/Verify records above are actual local ones.
                            from enterprise_proxy_resolution_memory import (
                                remember_enterprise_proxy,verify_existing_enterprise_proxy_reference)
                            from autonomous_resolution_memory import catalog_for_run
                            from enterprise_clock import EnterpriseClock
                            proof={"classification":"ENTERPRISE_PROXY_TEMPORAL_SERVER_HISTORY",
                                   "workflow_id":RID,"history_event_count":10,"history_sha256":"a"*64,
                                   "event_ids":{"workflow_execution_started":1,"activity_task_scheduled":4,
                                                "activity_task_started":5,"activity_task_completed":6,
                                                "workflow_execution_completed":10},
                                   "activity_attempt":1,"receipt_sha256":digest(result),
                                   "activity_links":{"scheduled_event_id":4,"completed_scheduled_event_id":4,
                                       "completed_started_event_id":5,"maximum_attempts":1,
                                       "workflow_type":"EnterpriseProxyAutonomousRecoveryWorkflow",
                                       "activity_type":"v3_enterprise_proxy_autonomous_restore"},
                                   "production_authorized":False,"worker_identity_attested":False}
                            def temporal(rid):
                                self.assertEqual(rid,RID)
                                return deepcopy((result,proof))
                            if expected=="NOT_RECOVERED":
                                with self.assertRaises(ValueError):
                                    remember_enterprise_proxy(ledger.clock,history,grant["admission_id"],read_workflow=temporal)
                                self.assertEqual(catalog_for_run(ledger.clock,RID)["cases"],[])
                            else:
                                for field,value in (("activity_attempt",2),("receipt_sha256","b"*64),
                                                    ("worker_identity_attested",True),("workflow_id",compare_id)):
                                    invalid=deepcopy(proof);invalid[field]=value
                                    with self.assertRaises(ValueError):
                                        remember_enterprise_proxy(ledger.clock,history,grant["admission_id"],
                                            read_workflow=lambda _:deepcopy((result,invalid)))
                                self.assertEqual(catalog_for_run(ledger.clock,RID)["cases"],[])
                                reference=remember_enterprise_proxy(ledger.clock,history,grant["admission_id"],read_workflow=temporal)
                                self.assertEqual(reference["outcome"],"RECOVERED")
                                self.assertTrue(reference["recurrence_advice_only"])
                                self.assertFalse(reference["action_authorized"])
                                self.assertFalse(reference["causality_established"])
                                self.assertFalse(reference["worker_identity_attested"])
                                self.assertEqual(remember_enterprise_proxy(ledger.clock,history,grant["admission_id"],read_workflow=temporal),reference)
                                self.assertEqual(verify_existing_enterprise_proxy_reference(history,grant["admission_id"],read_workflow=temporal),reference)
                                self.assertEqual(history.read_fixture_verify(grant["admission_id"]),verified)
                                roclock=EnterpriseClock.open_historical(Path(root))
                                with self.assertRaises(ValueError):
                                    remember_enterprise_proxy(roclock,history,grant["admission_id"],read_workflow=temporal)

                            self.assertEqual(len(first["original_evidence"]),4)
                            self.assertEqual(len(first["comparison_evidence"]),3)
                            self.assertFalse(first["learn_eligible"])
                            self.assertEqual(first["comparison_sha256"],digest({k:x for k,x in first.items() if k!="comparison_sha256"}))
                            with self.assertRaises(ValueError):bind_comparison(j,grant["admission_id"],RID,reader)
                            for change in ("signal","reference","scope"):
                                saved=deepcopy(comparison)
                                if change=="signal":comparison[1]["verified_signals"][0]["signal"]["enterprise"]["message"]="{}"
                                elif change=="reference":
                                    for field in ("evidence","verified_signals"):
                                        comparison[1][field][0]["evidence_id"]=ctx[1]["evidence"][0]["evidence_id"]
                                else:comparison[1]["production_authorized"]=True
                                with self.assertRaises(ValueError):bind_comparison(j,grant["admission_id"],compare_id,reader)
                                comparison=saved
                            if mode=="action_verify_gamma":
                                from enterprise_proxy_gamma_history import EnterpriseProxyHistoryCatalog
                                from http_demo import server
                                from http.client import HTTPConnection
                                import threading,json
                                directory=Path(root)/target.target_id
                                directory.mkdir(mode=0o700)
                                for name,source in (("authority.db",authority),("witness.db",witness)):
                                    with closing(sqlite3.connect(directory/name)) as dest:source.backup(dest)
                                with closing(connect()) as source,closing(sqlite3.connect(directory/"admission.db")) as dest:source.backup(dest)
                                ctx[0].update(classification="SYNTHETIC_CANONICAL_RUN",tenant_acl_qualified=False,policy="DENY",rca="UNKNOWN")
                                ctx[1].update(tenant_acl_qualified=False,rca="UNKNOWN",affected=[{"node_id":ctx[1]["root"],"depth":0}])
                                catalog=EnterpriseProxyHistoryCatalog(root,source_sha="b"*40,token="a"*64,
                                        read_context=lambda kind,rid:reader(rid),read_graph=graph)
                                before={p.name:p.read_bytes() for p in directory.iterdir()}
                                with server(enterprise_proxy_history=catalog,enterprise_clock=EnterpriseClock.open_historical(Path(root)),
                                            core_config=(18110,"a"*64,RID),
                                            context_config=(18111,18112,ctx[1]["root"],ctx[0]["run"]["incident_id"])) as http:
                                    t=threading.Thread(target=http.serve_forever,daemon=True);t.start()
                                    def post(payload,host=None,origin=None):
                                        conn=HTTPConnection("127.0.0.1",http.server_port,timeout=10)
                                        try:
                                            headers={"Content-Type":"application/json","Origin":origin or f"http://127.0.0.1:{http.server_port}"}
                                            if host:headers["Host"]=host
                                            conn.request("POST","/api/v1/enterprise-proxy/history",json.dumps(payload),headers)
                                            response=conn.getresponse();return response.status,json.loads(response.read())
                                        finally:conn.close()
                                    def get_context(simulate=False):
                                        conn=HTTPConnection("127.0.0.1",http.server_port,timeout=10)
                                        try:
                                            conn.request("GET","/api/v1/incident-context/dynamic?run_id="+RID+("&decision=simulate" if simulate else ""))
                                            response=conn.getresponse();return response.status,json.loads(response.read())
                                        finally:conn.close()
                                    try:
                                        with patch("http_demo.dynamic_context",side_effect=AssertionError("generic root validator must not be bypassed")),patch("http_demo.simulation_decision",side_effect=AssertionError("historical dossier must not simulate")) as simulate:
                                            code,opened=get_context()
                                            self.assertEqual(code,200)
                                            self.assertIs(opened["historical_proxy_only"],True)
                                            self.assertEqual(opened["core"]["run"]["run_id"],RID)
                                            self.assertEqual(opened["context"]["evidence"],ctx[1]["evidence"])
                                            self.assertNotIn("verified_signals",opened["context"])
                                            self.assertEqual(get_context(True)[0],403)
                                            simulate.assert_not_called()
                                        code,body=post({"run_id":RID})
                                        self.assertEqual(code,200)
                                        self.assertEqual(body["comparison_run_id"],compare_id)
                                        self.assertEqual(body["verify"]["verdict"],expected)
                                        self.assertEqual([body["verify"]["measurements"][k]["successes"] for k in ("baseline","incident","after")],[5,0,5])
                                        self.assertEqual(len(body["original_evidence"])+len(body["comparison_evidence"]),7)
                                        self.assertEqual(body["dossier_sha256"],digest({k:x for k,x in body.items() if k!="dossier_sha256"}))
                                        self.assertFalse(body["action_authorized"])
                                        self.assertEqual(post({"run_id":RID}),(200,body))
                                        for payload in ({"run_id":compare_id},{"run_id":RID,"command":"bad"},{"run_id":RID,"path":"/tmp"}):
                                            self.assertEqual(post(payload)[0],503)
                                        self.assertEqual(post({"run_id":RID},host="foreign.invalid")[0],403)
                                        self.assertEqual(post({"run_id":RID},origin="http://foreign.invalid")[0],403)
                                    finally:http.shutdown();t.join(2)
                                self.assertEqual(before,{p.name:p.read_bytes() for p in directory.iterdir()})
                            import json
                            with closing(connect()) as db,db:
                                forged=deepcopy(first);forged["worker_action_verified"]=True
                                db.execute("UPDATE enterprise_proxy_comparisons SET payload=?,payload_hash=?",
                                           (json.dumps(forged),digest(forged)))
                            with self.assertRaises(ValueError):read_persisted_comparison(history,grant["admission_id"],reader)
                    if mode=="action_verify_tamper":
                        import json
                        with closing(connect()) as db,db:
                            saved=deepcopy(verified["record"])
                            saved["verification"]["component_verdict"]="NOT_RECOVERED"
                            db.execute("UPDATE enterprise_proxy_verify SET payload=?,payload_hash=?",
                                       (json.dumps(saved),digest(saved)))
                        with self.assertRaises(ValueError):j.read_fixture_verify(grant["admission_id"])
                if mode=="action_tamper":
                    import json
                    with closing(connect()) as db,db:
                        result["worker_action_verified"]=True
                        db.execute("UPDATE enterprise_proxy_actions SET payload=?,payload_hash=?",
                                   (json.dumps(result),digest(result)))
                    with self.assertRaises(ValueError):journal().read_fixture_action(grant["admission_id"])
                return
            used=j.consume(grant["admission_id"],grant["admission_sha256"],RID)
            args={**grant,"review_id":record["review_id"],"plan_sha256":used["binding"]["plan_sha256"]}
            validate_enterprise_proxy_consumption(ctx[0]["run"],args,used,prepared)
            for field,value in (("owner_id","f"*32),("deadline_monotonic_ns",prepared["deadline_monotonic_ns"]+1),
                                ("profile","E17_DISPOSABLE_LAB_V1"),("max_attempts",True)):
                altered=deepcopy(used);altered["binding"][field]=value
                with self.assertRaises(ValueError):validate_enterprise_proxy_consumption(ctx[0]["run"],args,altered,prepared)
            altered=deepcopy(used);altered["binding"]["lab_action"]["resource"]="NODE-CI-ROOT"
            with self.assertRaises(ValueError):validate_enterprise_proxy_consumption(ctx[0]["run"],args,altered,prepared)
            altered=deepcopy(args);altered["command"]="not permitted"
            with self.assertRaises(ValueError):validate_enterprise_proxy_consumption(ctx[0]["run"],altered,used,prepared)
            self.assertEqual(used["execution_status"],"NOT_EXECUTED")
            self.assertEqual(used["binding"]["lab_action"]["action"],SCOPES[kind][0])
            self.assertEqual(used["binding"]["deadline_monotonic_ns"],prepared["deadline_monotonic_ns"])
            self.assertFalse(used["production_authorized"])
            self.assertEqual(target.state,"FAULT")
            with self.assertRaises(ValueError):journal().consume(grant["admission_id"],grant["admission_sha256"],RID)

    def test_three_fixed_admissions_once(self):
        for kind in KINDS:
            with self.subTest(kind=kind):self.exercise(kind,"normal")
    def test_three_local_actions_once(self):
        for kind in KINDS:
            with self.subTest(kind=kind):self.exercise(kind,"action")
    def test_three_family_private_http_transport(self):
        for kind in KINDS:
            with self.subTest(kind=kind):self.exercise(kind,"transport")
    def test_three_family_verify_recovered(self):
        for kind in KINDS:
            with self.subTest(kind=kind):self.exercise(kind,"action_verify")
    def test_three_family_verify_not_recovered(self):
        for kind in KINDS:
            with self.subTest(kind=kind):self.exercise(kind,"action_verify_not_recovered")
    def test_three_family_verify_publication(self):
        for kind in KINDS:
            with self.subTest(kind=kind):self.exercise(kind,"action_verify_publish")
    def test_comparison_partial_failure_never_retries(self):
        self.exercise("NAS_PROTOCOL_UNAVAILABLE","action_verify_compare_failure")
    def test_gamma_history_http(self):
        self.exercise("NAS_PROTOCOL_UNAVAILABLE","action_verify_gamma")
    def test_verify_expired(self):self.exercise("NAS_PROTOCOL_UNAVAILABLE","action_verify_expired")
    def test_verify_tamper(self):self.exercise("VCENTER_API_DOWN","action_verify_tamper")
    def test_action_failure_terminal(self):self.exercise("NAS_PROTOCOL_UNAVAILABLE","action_failure")
    def test_action_tamper(self):self.exercise("VCENTER_API_DOWN","action_tamper")
    def test_expired_after_issue(self):self.exercise("NAS_PROTOCOL_UNAVAILABLE","expired")
    def test_disabled_after_issue(self):self.exercise("VCENTER_API_DOWN","disabled")
    def test_dispute_denied(self):self.exercise("NAS_PROTOCOL_UNAVAILABLE","dispute")
    def test_unguarded_denied(self):self.exercise("VCENTER_API_DOWN","unguarded")
    def test_witness_tamper_denied(self):self.exercise("NETWORK_PACKET_LOSS","witness")


if __name__=="__main__":
    unittest.main()
