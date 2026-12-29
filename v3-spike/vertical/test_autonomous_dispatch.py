import sqlite3,tempfile,unittest
from pathlib import Path
from copy import deepcopy
from autonomous_dispatch import Dispatch
from enterprise_context import digest

A="RUN-"+"A"*16
B="RUN-"+"B"*16
def fixture():
    def row(k,phase,at,value):
        e={"evidence_id":"EVD-"+k*16,"payload_hash":k.lower()*64}
        ent={"occurred_at":at}
        sig={"enterprise":ent}
        if phase:
            ent.update(asset_id="NODE-CI-ENT-ASSET-PAR",application_id="NODE-CI-ENT-APP-PAY",
                measurement={"classification":"MEASURED_SYNTHETIC_LAB","method":"HTTP_MONOTONIC_MEDIAN_5","samples_ms":[value]*5})
            sig["observation"]={"metric":"latency_ms","phase":phase,"value":value}
        return {**e,"signal":sig}
    original=[row("A","baseline","2026-01-01T10:00:00Z",10),row("B","incident","2026-01-01T10:00:02Z",120),
        row("C",None,"2026-01-01T10:00:02Z",None),row("D",None,"2026-01-01T10:00:02Z",None)]
    app=[row("E","incident","2026-01-01T10:00:03Z",121)]
    data={}
    for rid,key,rows,resource in ((A,"a",original,"NODE-CI-ROOT"),(B,"b",app,"NODE-CI-ENT-APP-PAY")):
        refs=[{k:x[k] for k in ("evidence_id","payload_hash")} for x in rows]
        data[rid]=({"production_authorized":False,"run":{"run_id":rid,"incident_id":"INC-CI-INGEST-"+key*32,"mode":"DEMO","status":"CREATED"}},
          {"classification":"SYNTHETIC_LAB_CONTEXT","run_id":rid,"root":resource,"production_authorized":False,"policy":"DENY",
           "verified_signals":rows,"evidence":refs})
    target={"run_id":A,"incident_id":"INC-CI-INGEST-"+"a"*32,"mode":"DEMO","evidence":data[A][1]["evidence"],
        "lab_action":{"action":"RESET_LAB_HTTP_DELAY","resource":"NODE-CI-ROOT","target_id":"f"*32}}
    return data,target
class DispatchTest(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.db=Path(tmp.name)/"db"
        self.data,self.target=fixture()
        self.d=Dispatch(self)
    def connect(self):return sqlite3.connect(self.db)
    def claim(self):return self.d.claim(self.data.__getitem__,A,B,self.target)
    def review(self,record,state):
        t=record["trigger"]
        p={"run_id":A,"incident_id":t["incident_id"],"review_id":"AI-"+"a"*32,"state":state,
            "target_context_sha256":t["context_sha256"],"lab_action":t["target"],"observed_evidence":t["evidence"]}
        return {"classification":"SYNTHETIC_LAB_PRE_ACTION_AI_REVIEW","action_authorized":False,
            "production_authorized":False,"operational_decision":"DENY","review_id":p["review_id"],"plan":p,"plan_sha256":digest(p)}
    def test_persistent_claim_no_duplicate(self):
        r=self.claim()
        self.assertEqual(Dispatch(self).read(A),r)
        with self.assertRaises(sqlite3.IntegrityError):self.claim()
    def test_reject_nominal_or_foreign(self):
        self.data[B][1]["verified_signals"][0]["signal"]["observation"]["value"]=10
        with self.assertRaises(ValueError):self.claim()
    def test_escalation_terminal(self):
        r=self.claim();self.d.reviewed(A,self.review(r,"ESCALATE"))
        self.assertEqual(Dispatch(self).read(A)["state"],"ESCALATED")
        with self.assertRaises(ValueError):self.d.submitting(A)
    def test_submission_one_shot(self):
        r=self.claim();self.d.reviewed(A,self.review(r,"PROPOSED"))
        self.d.submitting(A)
        with self.assertRaises(ValueError):Dispatch(self).submitting(A)
    def test_tamper(self):
        self.claim()
        with self.connect() as db:db.execute("UPDATE autonomous_dispatch SET payload_hash=?",("0"*64,))
        with self.assertRaises(ValueError):self.d.read(A)
    def test_progress_read_only_and_exact_scope(self):
        from autonomous_dispatch import progress_for_run
        self.assertEqual(progress_for_run(self,A)["state"],"NO_LOCAL_DISPATCH")
        with self.connect() as db:
            self.assertIsNone(db.execute("SELECT name FROM sqlite_master WHERE name='autonomous_dispatch'").fetchone())
        record=self.claim()
        r=progress_for_run(self,A)
        self.assertEqual(r["journal"],record)
        self.assertEqual(r["journal_sha256"],digest(record))
        self.assertIsNone(r["learn"])
        self.assertEqual(progress_for_run(self,B)["state"],"NO_LOCAL_DISPATCH")
        self.d.reviewed(A,self.review(record,"ESCALATE"))
        self.assertEqual(progress_for_run(self,A)["state"],"ESCALATED")
    def test_capacity_history_not_live_dispatch(self):
        from autonomous_dispatch import progress_for_run
        from autonomous_resolution_memory import _remember_reference
        from autonomous_dispatch import CAPACITY_HISTORY_SCOPES
        for i,(kind,(action,resource,measurement)) in enumerate(CAPACITY_HISTORY_SCOPES.items()):
            source="RUN-"+str(i)*16
            comparison="RUN-"+str(i+3)*16
            refresh="RUN-"+str(i+6)*16
            content={"classification":"SYNTHETIC_MEASURED_RESOLUTION_REFERENCE",
                "source_run_id":source,"comparison_run_id":comparison,"refresh_run_id":refresh,
                "incident_type":kind,"action":action,"scope":resource,"measurement_classification":measurement,
                "root_cause":"UNKNOWN","outcome":"RECOVERED","production_authorized":False,
                "action_authorized":False,"observed_evidence":False,"causality_established":False,"operational_decision":"DENY",
                "review_id":"AI-"+"a"*32}
            content.update({k:"a"*64 for k in ("plan_sha256","action_receipt_sha256","policy_readback_sha256",
                "verification_sha256","temporal_history_sha256","decision_sha256","review_receipt_sha256")})
            case=_remember_reference(self,content)
            for role,rid in (("source",source),("comparison",comparison)):
                report=progress_for_run(self,rid)
                self.assertEqual(report["state"],"HISTORICAL_RECOVERY")
                self.assertEqual(report["selected_role"],role)
                self.assertEqual(report["learn"]["case"],case)
                self.assertIsNone(report["journal"])
                self.assertIs(report["live_execution_verified"],False)
            self.assertEqual(progress_for_run(self,refresh)["state"],"NO_LOCAL_DISPATCH")
        with self.connect() as db:
            self.assertIsNone(db.execute("SELECT name FROM sqlite_master WHERE name='autonomous_dispatch'").fetchone())
            db.execute("UPDATE measured_resolution_memory SET payload_hash=?",("0"*64,))
        with self.assertRaises(ValueError):progress_for_run(self,"RUN-"+"0"*16)
    def test_progress_corruption_fails_closed(self):
        from autonomous_dispatch import progress_for_run
        self.claim()
        with self.connect() as db:db.execute("UPDATE autonomous_dispatch SET payload_hash=?",("0"*64,))
        with self.assertRaises(ValueError):progress_for_run(self,A)
    def test_http_progress_and_memory_routes(self):
        import json,threading
        from urllib.request import urlopen
        from unittest.mock import patch
        from http_demo import server
        record=self.claim()
        core={"run":{"run_id":A,"mode":"DEMO"},"production_authorized":False}
        with server(core_config=(18110,"a"*64,A),enterprise_clock=self) as http,patch("http_demo.read_run",return_value=core):
            thread=threading.Thread(target=http.serve_forever,daemon=True)
            thread.start()
            try:
                origin="http://127.0.0.1:%d"%http.server_port
                with urlopen(origin+"/api/v1/autonomous-progress?run_id="+A,timeout=5) as response:
                    data=json.load(response)
                self.assertEqual(data["journal"],record)
                with urlopen(origin+"/api/v1/resolution-memory?run_id="+A,timeout=5) as response:
                    self.assertEqual(json.load(response)["state"],"NO_LOCAL_REFERENCE")
            finally:
                http.shutdown();thread.join(5)


    def test_restored_latency_arithmetic_http(self):
        import json,threading
        from contextlib import closing
        from urllib.error import HTTPError
        from urllib.request import urlopen
        from unittest.mock import patch
        from autonomous_resolution_memory import _remember_reference
        from http_demo import server

        comparison="RUN-"+"C"*16
        source_db=self.db
        positive={"classification":"MEASURED_LAB_RECOVERY_COMPARISON",
            "baseline_ms":10,"incident_ms":120,"recovery_ms":10.25,
            "observed_reduction_ms":109.75,"within_baseline_tolerance":True,
            "baseline_tolerance_multiplier":1.5,"causality_established":False,
            "operational_decision":"DENY","production_authorized":False}
        negative=dict(positive,recovery_ms=120.137,observed_reduction_ms=-0.137,
            within_baseline_tolerance=False)
        cases=[
            ("recovered control",positive,{},(200,200,200)),
            ("negative worsening control",negative,{},(200,200,200)),
            ("false recovered",positive,{"recovery_ms":120,"observed_reduction_ms":0},(503,503,503)),
            ("false not recovered",negative,{"recovery_ms":10,"observed_reduction_ms":110},(503,200,200)),
            ("false reduction",positive,{"observed_reduction_ms":0},(503,503,503)),
            ("false multiplier",positive,{"baseline_tolerance_multiplier":100},(503,503,503)),
            ("nonfinite",positive,{"recovery_ms":float("inf")},(503,503,503)),
            ("boolean latency",positive,{"recovery_ms":True},(503,503,503)),
            ("zero latency",positive,{"recovery_ms":0},(503,503,503)),
            ("rewritten baseline",positive,{"baseline_ms":11},(503,503,503)),
        ]
        for number,(label,measure,mutation,expected_statuses) in enumerate(cases):
            with self.subTest(case=label):
                self.db=source_db.with_name("source-%d"%number)
                initial=self.claim()
                review=self.review(initial,"PROPOSED")
                self.d.reviewed(A,review);self.d.submitting(A)
                receipt={"classification":"SYNTHETIC_LAB_AUTONOMOUS_ACTION_RECEIPT",
                    "status":"SIMULATED","production_authorized":False,"executed_on_host":False,
                    "receipt_id":"ACT-"+"a"*32,
                    "binding":{"run_id":A,"review_id":review["review_id"],
                        "plan_sha256":review["plan_sha256"],"lab_action":initial["trigger"]["target"],
                        "context_sha256":initial["trigger"]["context_sha256"]}}
                status="RECOVERED" if measure["within_baseline_tolerance"] else "NOT_RECOVERED"
                verify={"classification":"SYNTHETIC_LAB_VERIFY","original_run_id":A,
                    "comparison_run_id":comparison,"action_receipt_sha256":digest(receipt),
                    "action_receipt_id":receipt["receipt_id"],"status":status,
                    "production_authorized":False,"causality_established":False,
                    "operational_decision":"DENY","measurements":deepcopy(measure)}
                record=self.d.verified(A,receipt,verify)
                content=None
                if status=="RECOVERED":
                    content={"classification":"SYNTHETIC_MEASURED_RESOLUTION_REFERENCE",
                        "source_run_id":A,"comparison_run_id":comparison,
                        "incident_id":initial["trigger"]["incident_id"],"review_id":record["review_id"],
                        "plan_sha256":record["plan_sha256"],"action_receipt_sha256":digest(receipt),
                        "verification_sha256":digest(verify),"outcome":status,
                        "action":"RESET_LAB_HTTP_DELAY","measurements":deepcopy(measure),
                        "observed_evidence":False,"action_authorized":False,"production_authorized":False,
                        "causality_established":False,"operational_decision":"DENY"}
                    _remember_reference(self,content)
                original=self.db
                restored=source_db.with_name("restored-%d"%number)
                with closing(self.connect()) as src,closing(sqlite3.connect(restored)) as dst:
                    src.backup(dst)
                original_bytes=original.read_bytes()
                self.db=restored
                if mutation:
                    # Re-hash all copies, so only semantic validation can reject.
                    verify["measurements"].update(mutation)
                    record["verification_sha256"]=digest(verify)
                    with closing(self.connect()) as db,db:
                        db.execute("UPDATE autonomous_verification SET payload=?",(json.dumps(verify),))
                        db.execute("UPDATE autonomous_dispatch SET payload=?,payload_hash=?",
                            (json.dumps(record),digest(record)))
                        if content is not None:
                            db.execute("DELETE FROM measured_resolution_memory")
                    if content is not None:
                        content.update(measurements=deepcopy(verify["measurements"]),
                            verification_sha256=digest(verify))
                        _remember_reference(self,content)
                before=restored.read_bytes()
                def core(port,token,rid):
                    return {"run":{"run_id":rid,"mode":"DEMO"},"production_authorized":False}
                with server(core_config=(18110,"a"*64,A),enterprise_clock=self) as http,patch("http_demo.read_run",side_effect=core):
                    thread=threading.Thread(target=http.serve_forever,daemon=True);thread.start()
                    try:
                        origin="http://127.0.0.1:%d"%http.server_port
                        for path,expected in zip(("/autonomous-progress?run_id="+A,
                                "/resolution-memory?run_id="+A,"/resolution-memory?run_id="+comparison),
                                expected_statuses):
                            try:
                                response=urlopen(origin+"/api/v1"+path,timeout=5)
                            except HTTPError as exc:
                                response=exc
                            with response:
                                data=json.load(response)
                                self.assertEqual(response.status,expected)
                            self.assertIs(data["production_authorized"],False)
                            self.assertEqual(data["operational_decision"],"DENY")
                            if expected==200 and path.startswith("/resolution-memory"):
                                self.assertEqual(len(data["cases"]),int(status=="RECOVERED"))
                                if status=="RECOVERED":
                                    self.assertEqual(data["cases"][0]["case"]["measurements"],measure)
                            if expected==200 and path.startswith("/autonomous-progress"):
                                self.assertEqual(data["verification"]["measurements"],measure)
                    finally:
                        http.shutdown();thread.join(5)
                self.assertEqual(restored.read_bytes(),before)
                self.assertEqual(original.read_bytes(),original_bytes)

class CapacityDispatchTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.db=Path(tmp.name)/"db"
        from autonomous_dispatch import CapacityDispatch,CAPACITY_HISTORY_SCOPES
        self.d=CapacityDispatch(self)
        self.rows=[]
        self.proposals=[]
        with self.connect() as db:
            db.execute("CREATE TABLE capacity_dispatch (run_id TEXT PRIMARY KEY, target_id TEXT UNIQUE NOT NULL, witness_run_id TEXT UNIQUE NOT NULL, payload TEXT NOT NULL, payload_hash TEXT NOT NULL)")
            import json
            for i,(kind,(action,resource,_)) in enumerate(CAPACITY_HISTORY_SCOPES.items(),1):
                rid="RUN-"+str(i)*16;target=str(i)*32;review="AI-"+str(i)*32
                record={"run_id":rid,"target_id":target,"witness_run_id":"RUN-"+str(i+3)*16,
                    "incident_id":"INC-"+str(i),"incident_type":kind,"context_sha256":"a"*64,
                    "state":"REVIEWED","review_id":review,"review_sha256":"b"*64,"decision_sha256":"c"*64,
                    "production_authorized":False,"action_authorized":False,"operational_decision":"DENY"}
                db.execute("INSERT INTO capacity_dispatch VALUES(?,?,?,?,?)",(rid,target,record["witness_run_id"],json.dumps(record),digest(record)))
                p={"classification":"SYNTHETIC_LAB_CAPACITY_RESOLUTION_PROPOSAL","run_id":rid,"incident_id":record["incident_id"],
                    "incident_type":kind,"review_id":review,"review_receipt_sha256":record["review_sha256"],
                    "decision_sha256":record["decision_sha256"],"target_context_sha256":record["context_sha256"],"state":"PROPOSED","max_attempts":1,
                    "lab_action":{"action":action,"resource":resource,"target_id":target}}
                self.rows.append(record)
                self.proposals.append({"review_id":review,"plan":p,"plan_sha256":digest(p),
                    "production_authorized":False,"action_authorized":False,"operational_decision":"DENY"})
    def connect(self):return sqlite3.connect(self.db)
    def test_batch_rejects_rehashed_foreign_review_and_decision(self):
        for key in ("review_receipt_sha256","decision_sha256"):
            bad=deepcopy(self.proposals)
            bad[-1]["plan"][key]="f"*64
            bad[-1]["plan_sha256"]=digest(bad[-1]["plan"])
            with self.assertRaises(ValueError):self.d.submitting(bad)
            self.assertEqual([self.d.read(r["run_id"]) for r in self.rows],self.rows)

    def test_review_binds_persisted_inventory_and_excludes_witness(self):
        from unittest.mock import Mock
        r=deepcopy(self.rows[0])
        r.update(state="REVIEWING",review_id=None,review_sha256=None,decision_sha256=None)
        rid=r["run_id"]
        with self.connect() as db:self.d._save(db,r)
        ident="AI-"+"1"*32
        def envelope(ids):
            rec={"review_id":ident,"run_ids":ids,"context_sha256":"d"*64,"state":"CANDIDATE_ONLY"}
            receipt={"record":rec,"receipt_sha256":digest(rec)}
            hand={**rec,"receipt_sha256":receipt["receipt_sha256"],"production_authorized":False,
                  "action_authorized":False,"operational_decision":"DENY"}
            decision={"decision":hand,"decision_sha256":digest(hand)}
            ledger=Mock();ledger.read.return_value=receipt;ledger.read_decision.return_value=decision
            return {"review_id":ident,"receipt":receipt,"handoff":decision,"run_ids":ids},ledger
        for ids in ([self.rows[1]["run_id"]],[rid,r["witness_run_id"]],[rid,rid]):
            view,ledger=envelope(ids)
            view["run_ids"]=[rid] if rid not in ids else ids
            with self.assertRaises(ValueError):self.d.reviewed(rid,view,ledger)
            self.assertEqual(self.d.read(rid),r)
        view,ledger=envelope([rid])
        result=self.d.reviewed(rid,view,ledger)
        self.assertEqual(result["review_sha256"],view["receipt"]["receipt_sha256"])
        self.assertEqual(result["decision_sha256"],view["handoff"]["decision_sha256"])
        self.assertEqual(result["state"],"REVIEWED")

    def test_single_ready_plan_does_not_claim_other_runs(self):
        from autonomous_dispatch import CapacityDispatch
        with self.assertRaises(ValueError):self.d.submitting([self.proposals[0]])
        bad=deepcopy(self.proposals[0])
        bad["plan"]["decision_sha256"]="f"*64
        bad["plan_sha256"]=digest(bad["plan"])
        with self.assertRaises(ValueError):self.d.submitting_one(bad)
        self.assertEqual([self.d.read(r["run_id"]) for r in self.rows],self.rows)
        one=self.d.submitting_one(self.proposals[0])
        self.assertEqual(one["state"],"SUBMITTING")
        self.assertEqual(one["plan_sha256"],self.proposals[0]["plan_sha256"])
        reopened=CapacityDispatch(self)
        self.assertEqual(reopened.read(self.rows[0]["run_id"]),one)
        self.assertEqual([reopened.read(r["run_id"]) for r in self.rows[1:]],self.rows[1:])
        with self.assertRaises(ValueError):reopened.submitting_one(self.proposals[0])
        with self.assertRaises(ValueError):reopened.submitting(self.proposals)
        self.assertEqual([reopened.read(r["run_id"]) for r in self.rows[1:]],self.rows[1:])
        rest=reopened.submitting(self.proposals[1:])
        self.assertTrue(all(r["state"]=="SUBMITTING" for r in rest))

    def test_concurrent_single_claim_has_one_winner(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier
        from autonomous_dispatch import CapacityDispatch
        barrier=Barrier(2)
        def claim():
            barrier.wait(timeout=5)
            try:return CapacityDispatch(self).submitting_one(self.proposals[0])["state"]
            except ValueError:return "REFUSED"
        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes=list(pool.map(lambda _:claim(),range(2)))
        self.assertCountEqual(outcomes,["SUBMITTING","REFUSED"])
        self.assertEqual([self.d.read(r["run_id"]) for r in self.rows[1:]],self.rows[1:])

    def test_batch_is_atomic_and_restart_does_not_retry(self):
        from autonomous_dispatch import CapacityDispatch
        bad=deepcopy(self.proposals);bad[-1]["plan"]["lab_action"]["target_id"]="f"*32
        bad[-1]["plan_sha256"]=digest(bad[-1]["plan"])
        with self.assertRaises(ValueError):self.d.submitting(bad)
        self.assertEqual([self.d.read(r["run_id"]) for r in self.rows],self.rows)
        with self.assertRaises(ValueError):self.d.submitting([self.proposals[0]]*2)
        result=self.d.submitting(self.proposals)
        self.assertTrue(all(r["state"]=="SUBMITTING" for r in result))
        reopened=CapacityDispatch(self)
        self.assertEqual([reopened.read(r["run_id"]) for r in self.rows],result)
        with self.assertRaises(ValueError):reopened.submitting(self.proposals)
    def test_reconciliation_missing_reference_keeps_submission_ambiguous(self):
        from unittest.mock import patch
        self.d.submitting(self.proposals)
        rid=self.rows[0]["run_id"]
        before=self.d.read(rid)
        case={"original_run_id":rid,"plan_sha256":before["plan_sha256"]}
        with patch("autonomous_resolution_memory.verify_existing_capacity_reference",side_effect=KeyError("missing")):
            with self.assertRaises(KeyError):self.d.reconcile_recovered(case)
        self.assertEqual(self.d.read(rid),before)
        with patch("autonomous_resolution_memory.verify_existing_capacity_reference",return_value={
                "review_id":"AI-"+"f"*32}):
            with self.assertRaises(ValueError):self.d.reconcile_recovered(case)
        self.assertEqual(self.d.read(rid),before)
        with self.assertRaises(ValueError):self.d.submitting(self.proposals)

    def test_recovery_checkpoint_rejects_missing_or_changed_reference(self):
        import json
        from unittest.mock import patch
        from autonomous_dispatch import CapacityDispatch
        self.d.submitting(self.proposals)
        rid=self.rows[0]["run_id"]
        r=self.d.read(rid)
        r.update(resource=self.proposals[0]["plan"]["lab_action"]["resource"],
                 review_sha256="b"*64,decision_sha256="c"*64,
                 receipt_sha256=None,history_sha256=None,verification_sha256=None,learn_sha256=None)
        with self.connect() as db:self.d._save(db,r)
        case={k:None for k in CapacityDispatch.CHECKPOINT_FIELDS}
        case.update(original_run_id=rid,review={"review_id":r["review_id"]},plan_sha256=r["plan_sha256"])
        content={"source_run_id":rid,"incident_id":r["incident_id"],"incident_type":r["incident_type"],
                 "scope":r["resource"],"plan_sha256":r["plan_sha256"],"review_id":r["review_id"],
                 "review_receipt_sha256":r["review_sha256"],"decision_sha256":r["decision_sha256"]}
        with patch("autonomous_resolution_memory.validate_capacity_reference",return_value=content):
            checkpoint=self.d.checkpoint_recovery(case)
            self.assertEqual(self.d.checkpoint_recovery(case),checkpoint)
        reopened=CapacityDispatch(self)
        self.assertEqual(reopened.read_checkpoint(rid),checkpoint)
        self.assertEqual(reopened.read(rid),r)
        with patch("autonomous_resolution_memory.validate_capacity_reference",side_effect=ValueError("missing receipt")):
            with self.assertRaises(ValueError):reopened.reconcile_checkpoint(rid)
        with patch("autonomous_resolution_memory.validate_capacity_reference",return_value={**content,"plan_sha256":"0"*64}):
            with self.assertRaises(ValueError):reopened.reconcile_checkpoint(rid)
        with self.connect() as db:
            self.assertIsNone(db.execute("SELECT 1 FROM sqlite_master WHERE name='measured_resolution_memory'").fetchone())
            db.execute("UPDATE capacity_recovery_checkpoint SET payload_hash=?",("0"*64,))
        with self.assertRaises(ValueError):reopened.read_checkpoint(rid)
        self.assertEqual(reopened.read(rid),r)
        with self.assertRaises(ValueError):reopened.submitting(self.proposals)

    def test_capacity_progress_pending_and_recovery(self):
        import json
        from autonomous_dispatch import progress_for_run,CAPACITY_HISTORY_SCOPES
        from autonomous_resolution_memory import _remember_reference
        r=deepcopy(self.rows[0])
        r.update(classification="SYNTHETIC_LAB_CAPACITY_DISPATCH",resource=CAPACITY_HISTORY_SCOPES[r["incident_type"]][1],
                 detection_sha256="b"*64,witness_sha256="c"*64,review_sha256="d"*64,decision_sha256="e"*64,
                 plan_sha256=None,receipt_sha256=None,history_sha256=None,verification_sha256=None,learn_sha256=None)
        rid=r["run_id"]
        with self.connect() as db:self.d._save(db,r)
        progress=progress_for_run(self,rid)
        self.assertEqual(progress["state"],"REVIEWED")
        self.assertFalse(progress["retry_authorized"])
        self.assertFalse(progress["live_execution_verified"])
        self.assertIsNone(progress["learn"])
        r.update(state="SUBMITTING",plan_sha256="f"*64)
        with self.connect() as db:self.d._save(db,r)
        progress=progress_for_run(self,rid)
        self.assertTrue(progress["reconciliation_required"])
        self.assertFalse(progress["retry_authorized"])
        action,resource,measurement=CAPACITY_HISTORY_SCOPES[r["incident_type"]]
        content={"classification":"SYNTHETIC_MEASURED_RESOLUTION_REFERENCE","source_run_id":rid,
            "comparison_run_id":"RUN-"+"A"*16,"refresh_run_id":"RUN-"+"B"*16,
            "incident_type":r["incident_type"],"action":action,"scope":resource,"measurement_classification":measurement,
            "root_cause":"UNKNOWN","outcome":"RECOVERED","production_authorized":False,"action_authorized":False,
            "observed_evidence":False,"causality_established":False,"operational_decision":"DENY",
            "review_id":r["review_id"],"plan_sha256":r["plan_sha256"],"review_receipt_sha256":r["review_sha256"],
            "decision_sha256":r["decision_sha256"],"action_receipt_sha256":"1"*64,"verification_sha256":"2"*64,
            "temporal_history_sha256":"3"*64,"policy_readback_sha256":"4"*64}
        case=_remember_reference(self,content)
        self.assertIsNone(progress_for_run(self,rid)["learn"])
        self.assertTrue(progress_for_run(self,rid)["reconciliation_required"])
        r.update(state="RECOVERED",receipt_sha256=content["action_receipt_sha256"],
                 history_sha256=content["temporal_history_sha256"],verification_sha256=content["verification_sha256"],
                 learn_sha256=digest(case))
        with self.connect() as db:self.d._save(db,r)
        progress=progress_for_run(self,rid)
        self.assertEqual(progress["state"],"RECOVERED")
        self.assertEqual(progress["learn"]["case"],case)
        self.assertFalse(progress["reconciliation_required"])
        self.assertEqual(progress_for_run(self,content["comparison_run_id"])["state"],"HISTORICAL_RECOVERY")
        r["history_sha256"]="0"*64
        with self.connect() as db:self.d._save(db,r)
        with self.assertRaises(ValueError):progress_for_run(self,rid)

    def test_corruption_blocks_entire_batch(self):
        with self.connect() as db:db.execute("UPDATE capacity_dispatch SET payload_hash=? WHERE run_id=?",("0"*64,self.rows[-1]["run_id"]))
        with self.assertRaises(ValueError):self.d.submitting(self.proposals)
        self.assertEqual(self.d.read(self.rows[0]["run_id"]),self.rows[0])

if __name__=="__main__":unittest.main()
