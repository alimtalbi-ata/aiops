import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch
from ai_invocation_ledger import InvocationLedger,validate_receipt
from test_dual_model_advisory import provider,change
from test_historical_analyst_critic import HistoricalAnalystCriticTest

class LedgerTest(unittest.TestCase):
    def setUp(self):
        self.root=tempfile.TemporaryDirectory()
        self.addCleanup(self.root.cleanup)
        self.ledger=InvocationLedger(self.root.name)
        self.history=HistoricalAnalystCriticTest().history()
    def execute(self,am=None,cm=None):
        with provider("fixture-a","ANALYST",am) as (a,ar),provider("fixture-c","CRITIC",cm) as (c,cr):
            return self.ledger.execute(self.history,a,c),ar,cr
    def test_completed_and_rejected_persist_after_restart_and_backup(self):
        ok,_,_=self.execute()
        fail,_,cr=self.execute(am=lambda p,r:change(p,r,evidence_ids=["invented"]))
        self.assertEqual(cr,[])
        ids=[ok["review_id"],fail["review_id"]]
        reopened=InvocationLedger(self.root.name)
        good=reopened.read(ids[0])
        self.assertEqual(good["receipt_sha256"],ok["receipt_sha256"])
        self.assertEqual(reopened.read(ids[1])["record"]["invocations"][0]["status"],"REJECTED")
        self.assertNotIn("invented",json.dumps(reopened.read(ids[1])))
        self.assertNotIn("messages",json.dumps(good))
        s=reopened.summary(ids)
        self.assertEqual(s["invocations"],3)
        self.assertEqual(s["groups"][0]["total_tokens"],30)
        with tempfile.TemporaryDirectory() as restored:
            copy=InvocationLedger(restored)
            with closing(reopened.clock.connect()) as src,closing(copy.clock.connect()) as dest:src.backup(dest)
            self.assertEqual(copy.summary(ids),s)
            self.assertEqual(copy.read(ids[0]),good)
    def test_partial_usage_is_not_total(self):
        a,_,_=self.execute()
        b,_,_=self.execute(am=lambda p,r:p.pop("usage"))
        groups=self.ledger.summary([a["review_id"],b["review_id"]])["groups"]
        self.assertEqual(groups[0]["usage_reported_count"],1)
        self.assertIsNone(groups[0]["total_tokens"])
        self.assertEqual(groups[0]["reported_partial_total_tokens"],15)
        self.assertIsNone(groups[0]["cost"])
    def test_out_of_bounds_usage_persists_without_fabricated_tokens(self):
        def oversized(payload, result):
            payload["usage"]={"prompt_tokens":10**9,"completion_tokens":1,"total_tokens":10**9+1}
        out, ar, cr = self.execute(am=oversized)
        self.assertEqual((len(ar),len(cr)),(1,1))
        saved=InvocationLedger(self.root.name).read(out["review_id"])
        self.assertEqual(saved["receipt_sha256"],out["receipt_sha256"])
        analyst,critic=saved["record"]["invocations"]
        self.assertEqual(analyst["status"],"VALIDATED")
        self.assertEqual(analyst["usage_source"],"unavailable")
        for field in ("prompt_tokens","completion_tokens","total_tokens","cost","ttft_ms"):
            self.assertIsNone(analyst[field])
        self.assertEqual(critic["total_tokens"],15)
        self.assertEqual(saved["record"]["state"],"CANDIDATE_ONLY")

    def test_usage_boundary_matches_ledger(self):
        from dual_model_advisory import usage
        out,_,_=self.execute()
        template=self.ledger.read(out["review_id"])["record"]["invocations"][0]
        for p,c,total,expected in ((0,0,0,"provider_reported"),
            (10**9,0,10**9,"provider_reported"),
            (10**9,1,10**9+1,"unavailable"),
            (True,0,1,"unavailable"),(-1,1,0,"unavailable"),
            (1,2,4,"unavailable")):
            with self.subTest(p=p,c=c,total=total):
                counters=usage({"usage":{"prompt_tokens":p,"completion_tokens":c,"total_tokens":total}})
                self.assertEqual(counters["usage_source"],expected)
                validate_receipt(dict(template,**counters))

    def test_tampering_and_missing_id_fail(self):
        a,_,_=self.execute()
        ident=a["review_id"]
        with self.assertRaises(KeyError):self.ledger.read("AI-"+"0"*32)
        with closing(self.ledger.clock.connect()) as db,db:
            db.execute("UPDATE ai_invocation_reviews SET payload_hash=? WHERE review_id=?",("0"*64,ident))
        with self.assertRaises(ValueError):self.ledger.read(ident)
        with self.assertRaises(ValueError):self.ledger.summary([ident])
    def test_capacity_prevents_calls(self):
        with patch("ai_invocation_ledger.MAX_RECORDS",0),patch("ai_invocation_ledger.review") as call:
            with self.assertRaises(ValueError):self.ledger.execute(self.history,{}, {})
            call.assert_not_called()
    def test_invalid_receipts_rejected(self):
        a,_,_=self.execute()
        r=self.ledger.read(a["review_id"])["record"]["invocations"][0]
        for fields in ({"raw_prompt":"secret"},{"cost":1},{"total_tokens":99},{"latency_ms":float("nan")},{"provider_identity_attested":True}):
            with self.assertRaises(ValueError):validate_receipt(dict(r,**fields))

    def test_decision_handoff_persists_with_bound_evidence(self):
        out,_,_=self.execute()
        saved=InvocationLedger(self.root.name).read_decision(out["review_id"])
        decision=saved["decision"]
        self.assertEqual(decision["state"],"CANDIDATE_ONLY")
        self.assertEqual(decision["receipt_sha256"],out["receipt_sha256"])
        self.assertEqual(decision["analyst"]["candidate_id"],decision["critic"]["candidate_id"])
        self.assertEqual(set(decision["analyst"]["evidence_ids"]),{r["evidence_id"] for r in decision["observed_evidence"]})
        self.assertTrue(all(r["run_id"] in decision["run_ids"] and len(r["payload_hash"])==64 for r in decision["observed_evidence"]))
        self.assertIs(decision["action_authorized"],False)
        self.assertEqual(decision["operational_decision"],"DENY")
        with tempfile.TemporaryDirectory() as restored:
            copy=InvocationLedger(restored)
            with closing(self.ledger.clock.connect()) as src,closing(copy.clock.connect()) as dst:src.backup(dst)
            self.assertEqual(copy.read_decision(out["review_id"]),saved)

    def test_learn_reference_projection_survives_reopen(self):
        from enterprise_context import digest
        from learned_decision_projection import project_learned_references,validate_learned_projection
        from gamma_ai_telemetry import decision_snapshot
        import copy
        out,_,_=self.execute()
        record=self.ledger.read(out["review_id"])["record"]
        decision=self.ledger.read_decision(out["review_id"])["decision"]
        ident="LEARN-"+"a"*64;sha="b"*64;resource="NODE-CI-ENT-LINUX-PAR"
        cid="REF-"+digest({"learned_case":ident,"sha256":sha,"resource":resource})
        prior=next("RUN-"+x*16 for x in "ABCDEF" if "RUN-"+x*16 not in decision["run_ids"])
        ref={"citation_id":cid,"reference_id":ident,"run_id":prior,"resource":resource,
             "version":1,"sha256":sha,"observed_evidence":False,"excerpt":"fixture only"}
        ctx={"production_authorized":False,"candidates":[{"candidate_id":decision["analyst"]["candidate_id"],"reference_context":[ref]}]}
        record["context_sha256"]=decision["context_sha256"]=digest(ctx)
        decision["analyst"]["reference_ids"]=[cid]
        assessment={"context_sha256":digest(ctx),"reference_reviews":{"ANALYST":{cid:"APPLICABLE_CHECK"},"CRITIC":{cid:"UNCERTAIN"}}}
        projected=project_learned_references(record,assessment,ctx,decision)
        self.assertEqual(projected[0]["model_reviews"],{"ANALYST":"APPLICABLE_CHECK","CRITIC":"UNCERTAIN"})
        self.assertNotIn("excerpt",projected[0])
        decision["learned_references"]=projected
        record["review_id"]=decision["review_id"]="AI-"+"f"*32
        decision["receipt_sha256"]=digest(record)
        self.ledger._store(record,decision)
        reopened=InvocationLedger(self.root.name)
        self.assertEqual(reopened.read_decision(record["review_id"])["decision"],decision)
        self.assertEqual(decision_snapshot(reopened.clock,record["review_id"],record["run_ids"])["decision"],decision)
        # A pre-guard receipt can be valid and still have a unilateral Learn vote.
        # Preserve its original state and hash, but never turn it into a proposal.
        from incident_resolution_plan import propose
        self.assertEqual(decision["state"], "CANDIDATE_ONLY")
        view = propose(reopened, record["review_id"], self.history, self._plan_target())
        plan = view["plan"]
        self.assertEqual(plan["state"], "ESCALATE")
        self.assertEqual(plan["reason"], "LEARN_REFERENCE_DISPUTE")
        self.assertEqual(plan["max_attempts"], 0)
        self.assertIsNone(plan["lab_action"])
        self.assertFalse(plan["action_authorized"])
        self.assertEqual(plan["operational_decision"], "DENY")
        self.assertEqual(view["plan_sha256"], digest(plan))
        self.assertEqual(reopened.read_decision(record["review_id"])["decision"], decision)
        for mutate in (lambda x:x[0].update(run_id=decision["run_ids"][0]),
                       lambda x:x[0].update(observed_evidence=True),
                       lambda x:x[0]["model_reviews"].update(CRITIC="APPLICABLE_CHECK"),
                       lambda x:x[0].update(sha256="0"*64)):
            altered=copy.deepcopy(projected);mutate(altered)
            with self.assertRaises(ValueError):validate_learned_projection({**decision,"learned_references":altered})
        self.assertNotIn("learned_references",reopened.read_decision(out["review_id"])["decision"])

    def test_rejected_review_has_no_action_authority(self):
        out,_,_=self.execute(am=lambda p,r:change(p,r,evidence_ids=["invented"]))
        decision=self.ledger.read_decision(out["review_id"])["decision"]
        self.assertEqual(decision["state"],"UNKNOWN")
        self.assertIsNone(decision["analyst"])
        self.assertEqual(decision["observed_evidence"],[])
        self.assertIs(decision["action_authorized"],False)

    def test_decision_tamper_and_missing_fail_closed(self):
        out,_,_=self.execute()
        ident=out["review_id"]
        with closing(self.ledger.clock.connect()) as db,db:
            db.execute("UPDATE ai_decision_handoffs SET payload_hash=? WHERE review_id=?",("0"*64,ident))
        with self.assertRaises(ValueError):self.ledger.read_decision(ident)
        with closing(self.ledger.clock.connect()) as db,db:
            db.execute("DELETE FROM ai_decision_handoffs WHERE review_id=?",(ident,))
        with self.assertRaises(KeyError):self.ledger.read_decision(ident)
        self.assertEqual(self.ledger.read(ident)["receipt_sha256"],out["receipt_sha256"])

    def _plan_target(self):
        from historical_analyst_critic import assess
        h=assess(self.history)["analyst"]["hypotheses"][0]
        ref=h["dependency_evidence"][0]
        return {"run_id":ref["run_id"],"incident_id":ref["incident_id"],"mode":"DEMO",
                "evidence":[{"evidence_id":ref["evidence_id"],"payload_hash":ref["payload_hash"]}],
                "lab_action":{"action":"RESET_LAB_HTTP_DELAY","resource":h["candidate"]["dependency_resource"],"target_id":"c"*32}}

    def test_resolution_proposal_is_bound_and_never_authorizes(self):
        from incident_resolution_plan import propose
        from enterprise_context import digest
        out,_,_=self.execute()
        target=self._plan_target()
        view=propose(self.ledger,out["review_id"],self.history,target)
        plan=view["plan"]
        self.assertEqual(plan["state"],"PROPOSED")
        self.assertEqual(plan["lab_action"],target["lab_action"])
        self.assertEqual(plan["run_id"],target["run_id"])
        self.assertEqual(view["plan_sha256"],digest(plan))
        self.assertEqual(plan["max_attempts"],1)
        self.assertIs(plan["action_authorized"],False)
        self.assertIs(plan["approval_required"],True)
        self.assertEqual(plan["operational_decision"],"DENY")
        self.assertEqual(propose(InvocationLedger(self.root.name),out["review_id"],self.history,target),view)

    def test_resolution_proposal_abstention_and_wrong_target(self):
        from incident_resolution_plan import propose
        target=self._plan_target()
        bad,_,_=self.execute(am=lambda p,r:change(p,r,evidence_ids=["invented"]))
        no=propose(self.ledger,bad["review_id"],self.history,target)["plan"]
        self.assertEqual(no["state"],"ESCALATE")
        self.assertIsNone(no["lab_action"])
        out,_,_=self.execute()
        for changed in (dict(target,lab_action=dict(target["lab_action"],resource="NODE-CI-OTHER")),
                        dict(target,evidence=[dict(target["evidence"][0],payload_hash="0"*64)]),
                        dict(target,incident_id="INC-CI-INGEST-"+"d"*32)):
            with self.subTest(changed=changed):
                plan=propose(self.ledger,out["review_id"],self.history,changed)["plan"]
                self.assertEqual(plan["state"],"ESCALATE")
                self.assertIsNone(plan["lab_action"])
                self.assertEqual(plan["max_attempts"],0)

    def test_payment_probe_can_propose_for_actual_e17_resource(self):
        from enterprise_context import P,ROOT
        from enterprise_historical_correlation import historical_preview
        from test_enterprise_context import graph
        from test_enterprise_correlation import row,T
        from test_enterprise_historical_correlation import A,B,fixture
        from incident_resolution_plan import propose
        a=row("service",ROOT,T,"APP-PAY")
        b=row("payment",P+"APP-PAY","2026-01-01T09:00:10Z","APP-PAY")
        for item,value in ((a,120),(b,130)):
            item["enterprise"].update(asset_id=P+"ASSET-PAR",measurement={
                "classification":"MEASURED_SYNTHETIC_LAB","method":"HTTP_MONOTONIC_MEDIAN_5","samples_ms":[value]*5})
            item["observation"]={"metric":"latency_ms","phase":"incident","value":value}
        runs={A:fixture(A,a,"E1"),B:fixture(B,b,"E2")}
        self.history=historical_preview([A,B],120,graph(),runs.__getitem__)
        out,_,_=self.execute()
        target=self._plan_target()
        self.assertEqual(target["lab_action"]["resource"],ROOT)
        plan=propose(self.ledger,out["review_id"],self.history,target)["plan"]
        self.assertEqual(plan["state"],"PROPOSED")
        self.assertEqual(plan["run_id"],A)
        self.assertIs(plan["action_authorized"],False)
        self.assertIs(plan["approval_required"],True)

    def test_resolution_proposal_rejects_stale_review_and_context(self):
        from incident_resolution_plan import propose
        from datetime import datetime,timezone,timedelta
        from enterprise_context import digest
        target=self._plan_target()
        out,_,_=self.execute()
        with self.assertRaises(ValueError):
            propose(self.ledger,out["review_id"],HistoricalAnalystCriticTest().history(dependent_at="2026-01-01T09:00:02Z"),target)
        with self.assertRaises(ValueError):
            propose(self.ledger,out["review_id"],self.history,dict(target,mode="LIVE"))
        future=datetime.now(timezone.utc)+timedelta(seconds=301)
        with patch("incident_resolution_plan.datetime") as mocked:
            mocked.now.return_value=future
            mocked.fromisoformat.side_effect=datetime.fromisoformat
            with self.assertRaises(ValueError):
                propose(self.ledger,out["review_id"],self.history,target)

    def test_pre_action_review_and_readback(self):
        from incident_preaction_review import review_before_action, readback
        from test_rag_model_advisory import provider as rag_provider
        target=self._plan_target()
        with rag_provider("fixture-a","ANALYST") as (a,ar),rag_provider("fixture-c","CRITIC") as (c,cr):
            proof=review_before_action(self.ledger,lambda:self.history,lambda:target,a,c)
        self.assertEqual((len(ar),len(cr)),(1,1))
        self.assertEqual(proof["plan"]["state"],"PROPOSED")
        self.assertIs(proof["action_authorized"],False)
        self.assertEqual(readback(InvocationLedger(self.root.name),proof)["review_id"],proof["review_id"])
        with self.assertRaises(ValueError):
            readback(self.ledger,dict(proof,plan_sha256="0"*64))

    def test_pre_action_review_refuses_changed_target(self):
        from incident_preaction_review import review_before_action
        from test_rag_model_advisory import provider as rag_provider
        from unittest.mock import Mock
        target=self._plan_target()
        load=Mock(side_effect=[target,dict(target,mode="LIVE")])
        with rag_provider("fixture-a","ANALYST") as (a,ar),rag_provider("fixture-c","CRITIC") as (c,cr):
            with self.assertRaises(ValueError):
                review_before_action(self.ledger,lambda:self.history,load,a,c)
        self.assertEqual((len(ar),len(cr)),(1,1))

    def test_pre_action_review_abstention_escalates(self):
        from incident_preaction_review import review_before_action
        from test_rag_model_advisory import provider as rag_provider
        target=self._plan_target()
        def abstain(out):
            out.update(candidate_id=None,evidence_ids=[],reference_reviews={},verdict="ABSTAIN")
        with rag_provider("fixture-a","ANALYST",abstain) as (a,ar),rag_provider("fixture-c","CRITIC") as (c,cr):
            proof=review_before_action(self.ledger,lambda:self.history,lambda:target,a,c)
        self.assertEqual((len(ar),len(cr)),(1,0))
        self.assertEqual(proof["plan"]["state"],"ESCALATE")
        self.assertIsNone(proof["plan"]["lab_action"])

    def test_persisted_preaction_plan_is_policy_input_not_authority(self):
        from incident_preaction_review import review_before_action,load_plan,revalidate_for_policy
        from test_rag_model_advisory import provider as rag_provider
        target=self._plan_target()
        with rag_provider("fixture-a","ANALYST") as (a,ar),rag_provider("fixture-c","CRITIC") as (c,cr):
            proof=review_before_action(self.ledger,lambda:self.history,lambda:target,a,c)
        reopened=InvocationLedger(self.root.name)
        self.assertEqual(load_plan(reopened,proof["review_id"]),proof)
        result=revalidate_for_policy(reopened,proof["review_id"],lambda:self.history,lambda:target)
        self.assertEqual(result["decision"],"POLICY_REVIEW_REQUIRED")
        self.assertIs(result["action_authorized"],False)
        self.assertEqual(result["plan_sha256"],proof["plan_sha256"])
        with tempfile.TemporaryDirectory() as restored:
            copy=InvocationLedger(restored)
            with closing(reopened.clock.connect()) as src,closing(copy.clock.connect()) as dst:src.backup(dst)
            self.assertEqual(load_plan(copy,proof["review_id"]),proof)
        changed=dict(target,lab_action=dict(target["lab_action"],target_id="d"*32))
        with self.assertRaises(ValueError):
            revalidate_for_policy(reopened,proof["review_id"],lambda:self.history,lambda:changed)

    def test_preaction_storage_tamper_and_missing_fail_closed(self):
        from incident_preaction_review import review_before_action,load_plan
        from test_rag_model_advisory import provider as rag_provider
        target=self._plan_target()
        with self.assertRaises(KeyError):load_plan(self.ledger,"AI-"+"0"*32)
        with rag_provider("fixture-a","ANALYST") as (a,ar),rag_provider("fixture-c","CRITIC") as (c,cr):
            proof=review_before_action(self.ledger,lambda:self.history,lambda:target,a,c)
        with closing(self.ledger.clock.connect()) as db,db:
            db.execute("UPDATE ai_preaction_plans SET payload_hash=?",("0"*64,))
        with self.assertRaises(ValueError):load_plan(self.ledger,proof["review_id"])
        with closing(self.ledger.clock.connect()) as db,db:
            db.execute("DELETE FROM ai_preaction_plans")
        with self.assertRaises(KeyError):load_plan(self.ledger,proof["review_id"])

if __name__=="__main__":unittest.main()
