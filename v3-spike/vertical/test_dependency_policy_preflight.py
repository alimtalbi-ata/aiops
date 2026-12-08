import tempfile
import unittest
from copy import deepcopy
from unittest.mock import patch
from ai_invocation_ledger import InvocationLedger
from dependency_preaction import PreactionOwner,MAX_AGE_NS
from dependency_policy_preflight import preflight,prepare_admission_input
from policy.lab_autonomy import evaluate_dependency_preflight
from lab_service_dependency_fixtures import DependencyFixture,KINDS
from test_dependency_preaction_review import A,C,fake
from test_dependency_preaction_evidence import context
from test_dependency_verify_readback import RID
from dependency_component_archive import digest

class PolicyPreflightTests(unittest.TestCase):
    def episode(self,ledger,target,mode="agree"):
        owner=PreactionOwner(target);target.inject();receipt=owner.observe();stored={}
        def publish(rows):
            stored["context"]=context(rows)
            return RID
        def read(_):return deepcopy(stored["context"])
        def response(*args,**kwargs):
            answer,inv=fake(*args,**kwargs)
            if mode=="challenge" and args[0]=="CRITIC":answer["verdict"]="CHALLENGE_CANDIDATE"
            if mode=="abstain":answer={"candidate_id":None,"evidence_ids":[],"verdict":"ABSTAIN"}
            return answer,inv
        with patch("dependency_preaction_review.call",side_effect=response):
            record=ledger.execute_preaction(owner,receipt,publish,read,A,C)
        return owner,receipt,record,read

    def test_both_families_current_fault_but_no_grant(self):
        for kind in KINDS:
            with tempfile.TemporaryDirectory() as root,DependencyFixture(kind) as target:
                ledger=InvocationLedger(root)
                owner,receipt,record,read=self.episode(ledger,target)
                result=preflight(ledger,owner,receipt,record["review_id"],RID,read)
                self.assertEqual(result["decision"],"PREFLIGHT_PASSED")
                self.assertEqual(result["max_attempts"],0)
                self.assertIs(result["action_authorized"],False)
                self.assertIs(result["production_authorized"],False)
                self.assertEqual(result["operational_decision"],"DENY")
                self.assertEqual(target.attempts,0)
                self.assertEqual(result["receipt_sha256"],record["receipt_sha256"])

    def test_dispute_and_abstention(self):
        for mode in ("challenge","abstain"):
            with tempfile.TemporaryDirectory() as root,DependencyFixture("CACHE_CONNECTION_FAILURE") as target:
                ledger=InvocationLedger(root)
                owner,receipt,record,read=self.episode(ledger,target,mode)
                result=preflight(ledger,owner,receipt,record["review_id"],RID,read)
                self.assertEqual(result["decision"],"ESCALATE")
                self.assertEqual(result["reason"],"ADVISORY_NOT_SUPPORTED")

    def test_expired_or_restored_owner_and_foreign_run(self):
        with tempfile.TemporaryDirectory() as root,DependencyFixture("BROKER_CONSUMER_FAILURE") as target:
            ledger=InvocationLedger(root)
            owner,receipt,record,read=self.episode(ledger,target)
            rid=record["review_id"]
            self.assertEqual(preflight(ledger,owner,receipt,rid,"RUN-0000000000000002",read)["decision"],"ESCALATE")
            with patch("dependency_preaction.time.monotonic_ns",return_value=owner._fault_ns+MAX_AGE_NS+1):
                self.assertEqual(preflight(ledger,owner,receipt,rid,RID,read)["decision"],"ESCALATE")
            target.restore(target_id=target.target_id)
            self.assertEqual(preflight(ledger,owner,receipt,rid,RID,read)["decision"],"ESCALATE")

    def test_policy_rejects_malformed_snapshot(self):
        with tempfile.TemporaryDirectory() as root,DependencyFixture("CACHE_CONNECTION_FAILURE") as target:
            ledger=InvocationLedger(root)
            owner,receipt,record,read=self.episode(ledger,target)
            snapshot={"record":record,"live":owner.read_for_review(receipt)}
            rid=record["review_id"]
            for mutate in (
                lambda s:s["live"].update(target_id="0"*32),
                lambda s:s["record"].update(action_authorized=True),
                lambda s:s["record"]["binding"]["bindings"]["O003"].update(evidence_id=s["record"]["binding"]["bindings"]["O001"]["evidence_id"]),
                lambda s:s["live"]["fresh_probe"]["samples"][0].update(status="SUCCESS"),
                lambda s:s["record"]["assessment"]["critic"].update(verdict="ABSTAIN"),
            ):
                bad=deepcopy(snapshot);mutate(bad)
                result=evaluate_dependency_preflight(rid,lambda _:bad)
                self.assertEqual(result["decision"],"ESCALATE")
                self.assertEqual(result["max_attempts"],0)
            self.assertEqual(evaluate_dependency_preflight(rid,lambda _:None)["decision"],"ESCALATE")


    def test_guarded_preflight_rechecks_witness_and_never_grants_action(self):
        import sqlite3
        from pathlib import Path
        from contextlib import closing
        from authority_restore_guard_candidate import provision_witness
        from collector_admission_fence import initialize, provision
        from dependency_guarded_publication import GuardedReviewPublisher
        from ingestion_demo import ingest
        from test_enterprise_catalog_v2 import expanded_graph
        for kind, execute in ((k,e) for k in KINDS for e in (False,True)):
            with self.subTest(kind=kind,execute=execute),tempfile.TemporaryDirectory() as root,DependencyFixture(kind) as target:
                owner=PreactionOwner(target);target.inject();receipt=owner.observe()
                ledger=InvocationLedger(root)
                scope=("synthetic-demo",receipt["observation"]["resource"],"COLLECTOR-e32")
                key="a"*64
                stored={}
                def publish(rows):
                    core,ctx=context(rows)
                    core["run"]["incident_id"]="INC-CI-INGEST-"+digest(ingest(rows)["incidents"][0])[:32]
                    if execute:core["run"].update(scenario_id="CI-INGEST",status="CREATED")
                    stored["context"]=(core,ctx)
                    return RID
                def read(_):return deepcopy(stored["context"])
                with closing(sqlite3.connect(Path(root)/"authority.db",check_same_thread=False)) as authority, closing(sqlite3.connect(Path(root)/"witness.db",check_same_thread=False)) as witness:
                    initialize(authority);provision(authority,scope,key);provision_witness(authority,witness)
                    guard=GuardedReviewPublisher(authority,witness,scope,key,0,expanded_graph())
                    with patch("dependency_preaction_review.call",side_effect=fake):
                        record=ledger.execute_preaction(owner,receipt,publish,read,A,C,publication_guard=guard)
                    rid=record["review_id"]
                    def check(g):
                        result=preflight(ledger,owner,receipt,rid,RID,read,publication_guard=g)
                        self.assertIs(result["action_authorized"],False)
                        self.assertEqual(result["max_attempts"],0)
                        return result["decision"]
                    self.assertEqual(check(guard),"PREFLIGHT_PASSED")
                    def prepare(g,enabled=True,run=RID):
                        return prepare_admission_input(ledger,owner,receipt,rid,run,read,
                                                       publication_guard=g,enabled=enabled)
                    candidate=prepare(guard)
                    self.assertEqual(candidate["classification"],"E32_PRIVATE_ADMISSION_INPUT_ONLY")
                    self.assertEqual(candidate["deadline_monotonic_ns"],owner._fault_ns+MAX_AGE_NS)
                    self.assertEqual(candidate["binding_sha256"],record["binding"]["binding_sha256"])
                    self.assertEqual(candidate["receipt_sha256"],record["receipt_sha256"])
                    self.assertEqual(candidate["observation_sha256"],receipt["observation_sha256"])
                    self.assertEqual(candidate["max_attempts"],0)
                    self.assertIs(candidate["action_authorized"],False)
                    self.assertEqual(prepare(guard),candidate)
                    from dependency_admission_journal import DependencyAdmissionJournal,PROFILE
                    def connect():return sqlite3.connect(Path(root)/"admission.db")
                    state={"enabled":True}
                    def journal(own=owner):
                        return DependencyAdmissionJournal(connect,ledger=ledger,owner=own,receipt=receipt,
                            review_id=rid,run_id=RID,read_context=read,publication_guard=guard,
                            enabled=lambda:state["enabled"])
                    j=journal()
                    if execute:
                        grant=j.issue(rid)
                        args={**grant,"review_id":rid,"plan_sha256":digest(candidate)}
                        with self.assertRaises(ValueError):
                            j.execute_fixture_once(args,execution_enabled=lambda:False)
                        with self.assertRaises(ValueError):
                            j.execute_fixture_once(dict(args,plan_sha256="0"*64),execution_enabled=lambda:True)
                        self.assertIsNone(j.read(grant["admission_id"])["consumed_at"])
                        self.assertEqual(target.attempts,0)
                        from dependency_owner_http import dependency_owner_server
                        from worker.v3_dependency_transport import execute_dependency_transport
                        from http.client import HTTPConnection
                        import json
                        action_token,read_token="b"*64,"c"*64
                        with dependency_owner_server(j,action_token=action_token,read_token=read_token,enabled=lambda:True) as port:
                            calls=[]
                            def transport(method,path,body,token=None):
                                token=token or (action_token if method=="POST" else read_token)
                                calls.append((method,path))
                                c=HTTPConnection("127.0.0.1",port,timeout=5)
                                try:
                                    c.request(method,path,body=None if body is None else json.dumps(body),
                                              headers={"Authorization":"Bearer "+token,"Content-Type":"application/json"})
                                    response=c.getresponse()
                                    raw=response.read(65537)
                                    if response.status!=200 or len(raw)>65536:raise ValueError("owner rejected")
                                    return json.loads(raw)
                                finally:c.close()
                            with self.assertRaises(ValueError):
                                transport("POST","/internal/dependency/restore",{"workflow_id":RID,**args},read_token)
                            with self.assertRaises(ValueError):
                                transport("GET","/internal/dependency/plan/"+grant["admission_id"],None,action_token)
                            with self.assertRaises(ValueError):
                                transport("POST","/internal/dependency/restore",{"workflow_id":"RUN-0000000000000002",**args})
                            self.assertEqual(target.attempts,0)
                            calls.clear()
                            result=execute_dependency_transport(RID,args,lambda _:read(RID)[0]["run"],transport)
                            self.assertEqual([method for method,path in calls],["GET","POST","GET","GET"])
                            with self.assertRaises(ValueError):
                                execute_dependency_transport(RID,args,lambda _:read(RID)[0]["run"],transport)
                            self.assertEqual(sum(m=="POST" for m,p in calls),1)
                            self.assertEqual(target.attempts,1)
                        self.assertEqual(result["status"],"FIXTURE_ACTION_COMPLETED")
                        self.assertIs(result["worker_action_verified"],False)
                        self.assertIs(result["learn_eligible"],False)
                        self.assertEqual(target.attempts,1)
                        self.assertEqual(target.probe()["successes"],5)
                        self.assertIsNotNone(j.read(grant["admission_id"])["consumed_at"])
                        with self.assertRaises(ValueError):
                            journal().execute_fixture_once(args,execution_enabled=lambda:True)
                        with closing(connect()) as db:
                            self.assertEqual(db.execute("SELECT COUNT(*) FROM dependency_fixture_actions").fetchone()[0],1)
                        # Read both durable records independently of the effect's return value.
                        import json
                        from worker.v3_autonomous_contract import validate_dependency_result
                        state_after=j.read(grant["admission_id"])
                        consumed={"classification":"LAB_POLICY_ADMISSION_CONSUMED",
                            **grant,"binding":state_after["record"]["binding"],
                            "consumed_at":state_after["consumed_at"],"execution_status":"NOT_EXECUTED",
                            "production_authorized":False,"operational_decision":"DENY","executed_on_host":False}
                        with closing(connect()) as db:
                            raw,sha=db.execute("SELECT payload,payload_hash FROM dependency_fixture_actions WHERE admission_id=?",
                                (grant["admission_id"],)).fetchone()
                        persisted=json.loads(raw)
                        self.assertEqual(digest(persisted),sha)
                        self.assertEqual(persisted,result)
                        run=read(RID)[0]["run"]
                        self.assertIsNone(validate_dependency_result(persisted,run,args,consumed,candidate,kind))
                        for mutate in (
                            lambda x:x.update(worker_action_verified=True),
                            lambda x:x.update(learn_eligible=True),
                            lambda x:x.update(production_authorized=True),
                            lambda x:x.update(executed_on_host=True),
                            lambda x:x.update(status="RECOVERED"),
                            lambda x:x.update(policy_readback_sha256="0"*64),
                            lambda x:x.update(completed_at="2000-01-01T00:00:00+00:00"),
                            lambda x:x.update(completed_at="9999-01-01T00:00:00+00:00"),
                            lambda x:x["binding"].update(run_id="RUN-0000000000000002"),
                            lambda x:x["binding"].update(max_attempts=True),
                            lambda x:x["binding"]["lab_action"].update(target_id="0"*32),
                        ):
                            altered=deepcopy(persisted);mutate(altered)
                            with self.assertRaises(ValueError):
                                validate_dependency_result(altered,run,args,consumed,candidate,kind)
                        with self.assertRaises(ValueError):
                            validate_dependency_result(persisted,run,args,dict(consumed,consumed_at="2000-01-01T00:00:00+00:00"),candidate,kind)
                        from recovery_verify import verify_dependency_fixture
                        # UTC remains current, but monotonic elapsed time exceeds the window.
                        completed_ns=j._live_completion[2]
                        with patch("dependency_admission_journal.time.monotonic_ns",return_value=completed_ns+60_000_000_001):
                            with patch.object(target,"probe",side_effect=AssertionError("expired Verify must not probe")):
                                with self.assertRaisesRegex(ValueError,"monotonic post-action"):
                                    verify_dependency_fixture(journal=j,args=args,prepared=candidate)
                        with patch.object(target,"probe",side_effect=AssertionError("reopened journal must not probe")):
                            with self.assertRaisesRegex(ValueError,"missing live completion witness"):
                                verify_dependency_fixture(journal=journal(),args=args,prepared=candidate)
                        probe=target.probe
                        def late_probe():
                            result=probe()
                            j._live_completion=(args["admission_id"],digest(persisted),completed_ns-61_000_000_000)
                            return result
                        with patch.object(target,"probe",side_effect=late_probe):
                            with self.assertRaisesRegex(ValueError,"monotonic post-action"):
                                verify_dependency_fixture(journal=j,args=args,prepared=candidate)
                        j._live_completion=(args["admission_id"],digest(persisted),completed_ns)
                        verified=verify_dependency_fixture(journal=j,args=args,prepared=candidate)
                        self.assertEqual(verified["component_verdict"],"RECOVERED")
                        self.assertEqual(verified["action_receipt_sha256"],digest(persisted))
                        self.assertEqual(verified["measurements"]["after"]["successes"],5)
                        self.assertIs(verified["fresh_post_action_observation"],True)
                        for flag in ("worker_action_verified","learn_eligible","causality_established",
                                     "production_authorized","action_authorized"):
                            self.assertIs(verified[flag],False)
                        def late_commit(**kwargs):
                            result=verify_dependency_fixture(**kwargs)
                            j._live_completion=(args["admission_id"],digest(persisted),completed_ns-61_000_000_000)
                            return result
                        with patch("recovery_verify.verify_dependency_fixture",side_effect=late_commit):
                            with self.assertRaisesRegex(ValueError,"monotonic post-action"):
                                j.verify_and_record_fixture(args,prepared=candidate)
                        j._live_completion=(args["admission_id"],digest(persisted),completed_ns)
                        saved=j.verify_and_record_fixture(args,prepared=candidate)
                        self.assertEqual(saved["record"]["verification"]["component_verdict"],"RECOVERED")
                        self.assertEqual(saved["record_sha256"],digest(saved["record"]))
                        self.assertIs(saved["live_freshness_attested"],False)
                        with patch.object(target,"probe",side_effect=AssertionError("historical read must not probe")):
                            self.assertEqual(journal().read_fixture_verify(grant["admission_id"]),saved)
                            with self.assertRaises(ValueError):
                                journal().verify_and_record_fixture(args,prepared=candidate)
                        with closing(connect()) as db,db:
                            tampered=deepcopy(saved["record"])
                            tampered["verification"]["learn_eligible"]=True
                            db.execute("UPDATE dependency_fixture_verify SET payload=?,payload_hash=? WHERE admission_id=?",
                                (json.dumps(tampered),digest(tampered),grant["admission_id"]))
                        with self.assertRaises(ValueError):j.read_fixture_verify(grant["admission_id"])
                        with closing(connect()) as db,db:
                            db.execute("UPDATE dependency_fixture_verify SET payload=?,payload_hash=? WHERE admission_id=?",
                                (json.dumps(saved["record"]),saved["record_sha256"],grant["admission_id"]))
                        self.assertEqual(j.read_fixture_verify(grant["admission_id"]),saved)
                        from dependency_verify_evidence import comparison_rows,publish_comparison,bind_comparison
                        cid="RUN-0000000000000002"
                        comparison={}
                        def publish_verify(rows):
                            c,x=context(rows)
                            c["run"].update(run_id=cid,incident_id="INC-CI-INGEST-"+digest(ingest(rows)["incidents"][0])[:32])
                            x["run_id"]=cid
                            for i,(ref,signal) in enumerate(zip(x["evidence"],x["verified_signals"]),10):
                                ref["evidence_id"]=signal["evidence_id"]="EVD-"+format(i,"016X")
                            comparison[cid]=(c,x)
                            return cid
                        def compare_reader(rid):
                            return deepcopy(comparison[rid]) if rid in comparison else read(rid)
                        history,rows=comparison_rows(j,grant["admission_id"])
                        self.assertEqual(history,saved)
                        self.assertEqual(len(rows),3)
                        linked=publish_comparison(j,grant["admission_id"],publish_verify,compare_reader)
                        self.assertEqual(linked["comparison_run_id"],cid)
                        self.assertEqual(linked["original_run_id"],RID)
                        self.assertEqual(linked["verify_record_sha256"],saved["record_sha256"])
                        self.assertEqual(linked["component_verdict"],"RECOVERED")
                        self.assertIs(linked["learn_eligible"],False)
                        self.assertEqual(bind_comparison(j,grant["admission_id"],cid,compare_reader),linked)
                        with self.assertRaises(ValueError):
                            bind_comparison(j,grant["admission_id"],RID,compare_reader)
                        comparison[cid][1]["verified_signals"][0]["signal"]["enterprise"]["message"]="altered"
                        with self.assertRaises(ValueError):
                            bind_comparison(j,grant["admission_id"],cid,compare_reader)
                        # A controller claiming RESTORED is not proof of recovery.
                        if target.server is not None:
                            with target.server.state_lock:target.server.failed=True
                        else:target.consumer_paused.set()
                        failed=verify_dependency_fixture(journal=j,args=args,prepared=candidate)
                        self.assertEqual(failed["component_verdict"],"NOT_RECOVERED")
                        self.assertEqual(failed["measurements"]["after"]["successes"],0)
                        self.assertIs(failed["learn_eligible"],False)
                        with self.assertRaises(ValueError):
                            verify_dependency_fixture(journal=j,args=args,prepared=dict(candidate,target_id="0"*32))
                        with self.assertRaises(ValueError):
                            verify_dependency_fixture(journal=j,args=dict(args,admission_sha256="0"*64),prepared=candidate)
                        with patch.object(j,"read_fixture_action",side_effect=[persisted,dict(persisted,status="RECOVERED")]):
                            with self.assertRaises(ValueError):
                                verify_dependency_fixture(journal=j,args=args,prepared=candidate)
                        self.assertEqual(target.attempts,1)
                        continue
                    def reject_physical_recovery_at_begin(operation):
                        # A healthy physical probe while the controller still says FAULT.
                        # Trace BEGIN, after preflight but before the journal write.
                        observed=[]
                        def recover_on_begin(sql):
                            if sql=="BEGIN IMMEDIATE":
                                observed.append(sql)
                                if target.server is not None:
                                    with target.server.state_lock:
                                        target.server.failed=False
                                else:
                                    target.consumer_paused.clear()
                        def traced_connect():
                            db=connect()
                            db.set_trace_callback(recover_on_begin)
                            return db
                        try:
                            with patch.object(j,"_connect",side_effect=traced_connect):
                                with self.assertRaises(ValueError):operation()
                            self.assertEqual(observed,["BEGIN IMMEDIATE"])
                            self.assertEqual(target.state,"FAULT")
                            self.assertEqual(target.attempts,0)
                        finally:
                            if target.server is not None:
                                with target.server.state_lock:
                                    target.server.failed=True
                            else:
                                target.consumer_paused.set()
                    reject_physical_recovery_at_begin(lambda:j.issue(rid))
                    with closing(connect()) as db:
                        self.assertEqual(db.execute("SELECT COUNT(*) FROM lab_admissions").fetchone()[0],0)
                    grant=j.issue(rid)
                    reject_physical_recovery_at_begin(lambda:j.consume(grant["admission_id"],grant["admission_sha256"],RID))
                    self.assertIsNone(j.read(grant["admission_id"])["consumed_at"])
                    with self.assertRaises(ValueError):j.issue(rid)
                    with self.assertRaises(ValueError):j.consume(grant["admission_id"],"0"*64,RID)
                    with self.assertRaises(ValueError):j.consume(grant["admission_id"],grant["admission_sha256"],"RUN-0000000000000002")
                    state["enabled"]=False
                    with self.assertRaises(ValueError):j.consume(grant["admission_id"],grant["admission_sha256"],RID)
                    state["enabled"]=True
                    with patch("dependency_preaction.time.monotonic_ns",return_value=owner._fault_ns+MAX_AGE_NS+1):
                        with self.assertRaises(ValueError):j.consume(grant["admission_id"],grant["admission_sha256"],RID)
                    self.assertIsNone(j.read(grant["admission_id"])["consumed_at"])
                    used=j.consume(grant["admission_id"],grant["admission_sha256"],RID)
                    self.assertEqual(used["binding"]["profile"],PROFILE)
                    self.assertEqual(used["binding"]["deadline_monotonic_ns"],candidate["deadline_monotonic_ns"])
                    self.assertEqual(used["execution_status"],"NOT_EXECUTED")
                    self.assertIs(used["production_authorized"],False)
                    # Worker contract only; real journal receipt plus independent
                    # owner preparation and explicit synthetic Core run state.
                    from worker.v3_autonomous_contract import validate_dependency_consumption
                    run=dict(read(RID)[0]["run"],scenario_id="CI-INGEST",status="CREATED")
                    args={**grant,"review_id":rid,"plan_sha256":digest(candidate)}
                    self.assertIsNone(validate_dependency_consumption(run,args,used,candidate,kind))
                    for mutate in (
                        lambda x:x.update(execution_status="EXECUTED"),
                        lambda x:x.update(production_authorized=True),
                        lambda x:x.update(admission_sha256="0"*64),
                        lambda x:x["binding"].update(workflow_id="RUN-0000000000000002"),
                        lambda x:x["binding"].update(review_receipt_sha256="0"*64),
                        lambda x:x["binding"].update(observation_sha256="0"*64),
                        lambda x:x["binding"].update(deadline_monotonic_ns=candidate["deadline_monotonic_ns"]+1),
                        lambda x:x["binding"].update(max_attempts=True),
                        lambda x:x["binding"]["lab_action"].update(action="FOREIGN"),
                        lambda x:x["binding"]["lab_action"].update(target_id="0"*32),
                        lambda x:x["binding"].update(profile="CAPACITY_DISPOSABLE_LAB_V1"),
                    ):
                        changed=deepcopy(used);mutate(changed)
                        with self.assertRaises(ValueError):
                            validate_dependency_consumption(run,args,changed,candidate,kind)
                    with self.assertRaises(ValueError):
                        validate_dependency_consumption(dict(run,mode="LIVE"),args,used,candidate,kind)
                    with self.assertRaises(ValueError):
                        validate_dependency_consumption(run,args,used,dict(candidate,action_authorized=True),kind)
                    with self.assertRaises(ValueError):
                        validate_dependency_consumption(run,args,used,candidate,"CPU_SATURATION")
                    self.assertEqual(target.attempts,0)
                    with self.assertRaises(ValueError):journal().consume(grant["admission_id"],grant["admission_sha256"],RID)

                    for bad in (None,object()):
                        with self.assertRaises(ValueError):prepare(bad)
                    for disabled in (False,1,"true"):
                        with self.assertRaises(ValueError):prepare(guard,disabled)
                    with self.assertRaises(ValueError):prepare(guard,run="RUN-0000000000000002")
                    with patch("dependency_preaction.time.monotonic_ns",return_value=owner._fault_ns+MAX_AGE_NS+1):
                        with self.assertRaises(ValueError):prepare(guard)

                    wrong=GuardedReviewPublisher(authority,witness,scope,"b"*64,0,expanded_graph())
                    self.assertEqual(check(wrong),"ESCALATE")
                    with self.assertRaises(ValueError):prepare(wrong)
                    self.assertEqual(check(object()),"ESCALATE")
                    with witness:
                        witness.execute("UPDATE guard SET state='BUSY',lease=?",("b"*64,))
                    self.assertEqual(check(guard),"ESCALATE")
                    with self.assertRaises(ValueError):prepare(guard)
                    self.assertEqual(witness.execute("SELECT state FROM guard").fetchone()[0],"BUSY")
                    self.assertEqual(authority.execute("SELECT state FROM collector_fence").fetchone()[0],"COMMITTED")
                    self.assertEqual(target.attempts,0)

if __name__=="__main__":
    unittest.main()
