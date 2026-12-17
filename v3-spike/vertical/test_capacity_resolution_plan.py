"""Persisted model-decision contract fixtures for all three real CMDB edges."""
import json,tempfile,unittest
from datetime import datetime,timezone,timedelta
from copy import deepcopy
from enterprise_context import P,digest
from enterprise_historical_correlation import historical_preview
from ingestion_demo import ingest
from ai_invocation_ledger import InvocationLedger
from test_dual_model_advisory import provider,change
from test_enterprise_context import graph
from test_enterprise_historical_correlation import A,B
from test_enterprise_correlation import row
from incident_resolution_plan import propose_capacity
from policy.lab_autonomy import evaluate_capacity_admission,CAPACITY_SCOPES
from policy.test_capacity_admission import PROBES

class CapacityProposalTest(unittest.TestCase):
    def exercise(self,kind,abstain=False):
        action,resource,classification=CAPACITY_SCOPES[kind]
        at=datetime.now(timezone.utc)-timedelta(seconds=5)
        target_id="a"*32
        fault=PROBES[kind]
        baselines={"CPU_SATURATION":{"load_process_active":False},
            "DISK_CAPACITY":{"used_bytes":0,"free_bytes":65536,"quota_bytes":65536},
            "DB_CONNECTION_SATURATION":{"active_connections":0,"query_ok":True}}
        pre=[]
        for i,(phase,probe) in enumerate((("baseline",baselines[kind]),("fault",fault))):
            stamp=at+timedelta(seconds=i)
            msg=json.dumps({"p":phase,"t":target_id,"m":probe,"at":stamp.isoformat()},separators=(",",":"))
            pre.append({"id":"cap-"+phase,"kind":"event","source":"lab-capacity-live-probe","resource":resource,
                "tenant":"synthetic-demo","synthetic":True,"severity":"critical",
                "enterprise":{"asset_id":resource,"occurred_at":stamp.strftime("%Y-%m-%dT%H:%M:%SZ"),"message":msg}})
        stamp=(at+timedelta(seconds=3)).strftime("%Y-%m-%dT%H:%M:%SZ")
        dependent={"CPU_SATURATION":P+"APP-PAY","DISK_CAPACITY":P+"DB-PAY","DB_CONNECTION_SATURATION":P+"APP-PAY"}[kind]
        support=row("support",dependent,stamp)
        if kind in ("CPU_SATURATION","DB_CONNECTION_SATURATION"):
            support["enterprise"].update(asset_id=P+"ASSET-PAR",application_id=dependent,
                measurement={"classification":"MEASURED_SYNTHETIC_LAB","method":"HTTP_MONOTONIC_MEDIAN_5","samples_ms":[100]*5})
            support["observation"]={"metric":"latency_ms","phase":"incident","value":100}
        def context(rid,rows):
            refs=[];signals=[]
            for idx,sig in enumerate(ingest(rows)["incidents"][0]["evidence"]):
                ref={"evidence_id":"EVD-"+("A" if rid==A else "B")*15+str(idx),"payload_hash":digest(sig)}
                refs.append(ref);signals.append({**ref,"signal":sig})
            return ({"run":{"run_id":rid,"incident_id":"INC-CI-INGEST-"+rid[-1].lower()*32,
                    "mode":"DEMO","status":"CREATED"},"production_authorized":False},
                {"run_id":rid,"root":rows[0]["resource"],"classification":"SYNTHETIC_LAB_CONTEXT","policy":"DENY",
                 "production_authorized":False,"evidence":refs,"verified_signals":signals})
        runs={A:context(A,pre),B:context(B,[support])}
        history=historical_preview([A,B],120,graph(),runs.__getitem__)
        self.assertEqual(history["candidate_count"],1)
        observation={"classification":"SYNTHETIC_LAB_CAPACITY_LIVE_OBSERVATION","incident_type":kind,
            "measurement_classification":classification,"target_id":target_id,"resource":resource,
            "run_id":A,"incident_id":runs[A][0]["run"]["incident_id"],"phase":"FAULT",
            "measured_at":(at+timedelta(seconds=1)).isoformat(),"probe":fault,
            "production_authorized":False,"operational_decision":"DENY"}
        with tempfile.TemporaryDirectory() as root:
            ledger=InvocationLedger(root)
            mutate=(lambda p,r:change(p,r,evidence_ids=["invented"])) if abstain else None
            with provider("fixture-a","ANALYST",mutate) as (a,_),provider("fixture-c","CRITIC") as (c,_):
                review=ledger.execute(history,a,c)["review_id"]
            result=propose_capacity(ledger,review,history,runs.__getitem__,observation)
            if abstain:
                self.assertEqual(result["plan"]["state"],"ESCALATE")
                self.assertIsNone(result["plan"]["lab_action"])
            else:
                self.assertEqual(result["plan"]["state"],"PROPOSED")
                self.assertEqual(result["plan"]["decision_sha256"],ledger.read_decision(review)["decision_sha256"])
                self.assertEqual(result["plan"]["review_receipt_sha256"],ledger.read(review)["receipt_sha256"])
                self.assertEqual(evaluate_capacity_admission(review,lambda _:result,enabled=True)["decision"],"LAB_ELIGIBLE")
                self.assertEqual(result,propose_capacity(InvocationLedger(root),review,history,runs.__getitem__,observation))
            self.assertFalse(result["action_authorized"])
            changed=deepcopy(runs)
            changed[A][1]["verified_signals"][0]["signal"]["source"]="event:lab-component-archive"
            with self.assertRaises(ValueError):propose_capacity(ledger,review,history,changed.__getitem__,observation)
            with self.assertRaises(ValueError):propose_capacity(ledger,review,history,runs.__getitem__,dict(observation,target_id="b"*32))
    def test_all_capacity_scopes(self):
        for kind in PROBES:
            with self.subTest(kind=kind):self.exercise(kind)
    def test_abstention_all_scopes(self):
        for kind in PROBES:
            with self.subTest(kind=kind):self.exercise(kind,True)

if __name__=="__main__":unittest.main()
