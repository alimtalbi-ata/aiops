"""Existing measured owner, real SQLite authority/witness, fixture model and product I/O."""
from contextlib import closing,ExitStack
from copy import deepcopy
from pathlib import Path
import sqlite3,tempfile,unittest
from unittest.mock import patch
from collector_admission_fence import initialize,provision
from authority_restore_guard_candidate import provision_witness
from enterprise_proxy_guarded_publication import GuardedEnterpriseProxyPublisher
from enterprise_context import Graph
from enterprise_proxy_preaction_review import review
from core.v3_n8n_admission import project_admission
from test_n8n_measured_handoff import RID,ROW,TOKEN
from test_n8n_review_transport import provider
import n8n_measured_handoff as handoff
import n8n_guarded_evidence as m

class GuardedEvidenceContract(unittest.TestCase):
    def exercise(self,partial=False,integrated=False):
        admission=project_admission(RID,ROW)
        with tempfile.TemporaryDirectory() as root,ExitStack() as stack:
            authority=stack.enter_context(closing(sqlite3.connect(Path(root)/"authority.db")))
            witness=stack.enter_context(closing(sqlite3.connect(Path(root)/"witness.db")))
            resource="NODE-CI-ENT-ESXI-PAR"
            scope=("synthetic-demo",resource,"COLLECTOR-n8n-proxy")
            nodes=[{"node_id":k,"type":v,"name":k,"site":"LAB"} for k,v in
                   (("NODE-CI-ROOT","service"),("NODE-CI-CHILD","service"),("NODE-CI-ENT-COMPANY","enterprise"),(resource,"esxi_host"))]
            initialize(authority);provision(authority,scope,TOKEN);provision_witness(authority,witness)
            guard=GuardedEnterpriseProxyPublisher(authority,witness,scope,TOKEN,0,Graph({"nodes":nodes,"edges":[]}))
            items=[]
            def read(port,rid):
                self.assertEqual((port,rid),(18112,RID))
                return {"items":deepcopy(items)}
            def write(port,doc):
                self.assertEqual(port,18112)
                self.assertEqual(doc["payload"]["run_id"],RID)
                self.assertEqual(doc["payload"]["incident_id"],ROW[1])
                ref={"evidence_id":"EVD-"+format(len(items)+1,"016X"),"payload_hash":m.digest(doc["payload"])}
                items.append({**deepcopy(doc),**ref})
                if partial and len(items)==2:raise ValueError("uncertain write")
                return {**ref,"synthetic":True}
            stack.enter_context(patch.object(handoff,"get_json",return_value=admission))
            stack.enter_context(patch.object(m,"read_admission",return_value=admission))
            stack.enter_context(patch.object(m,"get_ingestion_evidence",side_effect=read))
            post=stack.enter_context(patch.object(m,"post_legacy_evidence_json",side_effect=write))
            a,ar=stack.enter_context(provider("fixture-a","SELECT_CANDIDATE"))
            c,cr=stack.enter_context(provider("fixture-c","CHALLENGE_CANDIDATE"))
            if integrated:
                from ai_invocation_ledger import InvocationLedger
                from enterprise_clock import EnterpriseClock
                from hitl_demo import DurableApprovalGate
                ledger=InvocationLedger(Path(root))
                def run():return ledger.execute_n8n_review_with_evidence(18110,TOKEN,RID,a,c,guard=guard,evidence_port=18112)
                if partial:
                    with self.assertRaises(ValueError):run()
                    self.assertEqual(InvocationLedger.n8n_evidence_attempt_state(ledger.clock,RID),"RESERVED")
                    self.assertEqual(witness.execute("SELECT state FROM guard").fetchone()[0],"BUSY")
                else:
                    joined=run()
                    self.assertEqual(joined["record"]["binding"]["persisted_evidence_count"],4)
                    self.assertEqual(InvocationLedger.n8n_evidence_attempt_state(ledger.clock,RID),"COMPLETED")
                    self.assertEqual(joined,InvocationLedger.n8n_evidence_snapshot(EnterpriseClock.open_historical(Path(root)),RID,guard,18110,TOKEN,18112))
                snap=InvocationLedger.n8n_review_snapshot(ledger.clock,RID)
                self.assertEqual(snap["review"]["state"],"DISPUTED")
                with self.assertRaises(ValueError):run()
                gate=DurableApprovalGate(ledger.clock)
                with self.assertRaises(ValueError):gate.refer_n8n_review(RID,18110,TOKEN,18113)
                from test_n8n_review_referral import policy_endpoint
                if partial:
                    with self.assertRaises(ValueError):gate.refer_n8n_review(RID,18110,TOKEN,18113,guard=guard,evidence_port=18112)
                else:
                    with policy_endpoint() as (port,seen):
                        referral=gate.refer_n8n_review(RID,18110,TOKEN,port,guard=guard,evidence_port=18112)
                        self.assertEqual(referral["record"]["persisted_evidence_count"],4)
                        self.assertEqual(referral["record"]["action_eligible_evidence_count"],0)
                        self.assertEqual(seen[0][1]["evidence_count"],0)
                        self.assertEqual(referral["record"]["policy"]["response"]["decision"],"HUMAN_APPROVAL")
                    from n8n_gamma_referral import project
                    d=project(ledger.clock,18110,TOKEN,RID,guard=guard,evidence_port=18112)
                    self.assertEqual(d["persisted_evidence_count"],4)
                    self.assertEqual(set(d["evidence_references"]),{"metadata","O001","O002","O003"})
                    self.assertEqual(d["review_state"],"DISPUTED")
                    self.assertFalse(d["action_authorized"])
                    items[0]["payload"]["incident_id"]="INC-foreign"
                    with self.assertRaises(ValueError):project(ledger.clock,18110,TOKEN,RID,guard=guard,evidence_port=18112)
                self.assertEqual((len(ar),len(cr),post.call_count),(1,1,2 if partial else 4))
                return
            with handoff.open_measured_handoff(18110,TOKEN,RID) as (owner,receipt,_):
                bundle=review(owner,receipt,a,c)
                if partial:
                    with self.assertRaises(ValueError):m.publish_existing_run(guard,owner,receipt,bundle,18110,TOKEN,18112,RID)
                    self.assertEqual(witness.execute("SELECT state FROM guard").fetchone()[0],"BUSY")
                    with self.assertRaises(ValueError):m.publish_existing_run(guard,owner,receipt,bundle,18110,TOKEN,18112,RID)
                    self.assertEqual(post.call_count,2)
                    return
                result=m.publish_existing_run(guard,owner,receipt,bundle,18110,TOKEN,18112,RID)
                self.assertEqual(post.call_count,4)
                self.assertEqual(result["review_state"],"DISPUTED")
                self.assertEqual(result["incident_id"],ROW[1])
                self.assertFalse(result["policy_gate_created"])
                self.assertFalse(result["action_authorized"])
                with self.assertRaises(ValueError):m.publish_existing_run(guard,owner,receipt,bundle,18110,TOKEN,18112,RID)
            self.assertEqual(m.verify_existing_run(guard,receipt,bundle,18110,TOKEN,18112,RID),result)
            self.assertEqual((len(ar),len(cr),post.call_count),(1,1,4))
            items[0]["payload"]["incident_id"]="INC-foreign"
            with self.assertRaises(ValueError):m.verify_existing_run(guard,receipt,bundle,18110,TOKEN,18112,RID)
    def test_exact_run_and_historical_readback(self):self.exercise()
    def test_partial_write_blocks_replay(self):self.exercise(partial=True)
    def test_integrated_journal_readback(self):self.exercise(integrated=True)
    def test_integrated_partial_preserves_diagnosis(self):self.exercise(partial=True,integrated=True)
