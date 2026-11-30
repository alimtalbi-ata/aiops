import sqlite3,tempfile,unittest
from copy import deepcopy
from datetime import datetime,timezone,timedelta
from pathlib import Path
from policy.lab_autonomy import evaluate_capacity_admission,digest,CAPACITY_SCOPES,CAPACITY_PROFILE
from policy.lab_admission_journal import CapacityAdmissionJournal,AdmissionJournal
from worker.v3_autonomous_contract import validate_capacity_result,CAPACITY_SCOPES as WORKER_SCOPES

REVIEW="AI-"+"a"*32
RUN="RUN-"+"A"*16
OTHER="RUN-"+"B"*16
INC="INC-CI-INGEST-"+"a"*32
PROBES={"CPU_SATURATION":{"load_process_active":True},
        "DISK_CAPACITY":{"used_bytes":61440,"free_bytes":4096,"quota_bytes":65536},
        "DB_CONNECTION_SATURATION":{"active_connections":3,"query_ok":False}}

def input_for(kind):
    action,resource,measurement=CAPACITY_SCOPES[kind]
    o={"classification":"SYNTHETIC_LAB_CAPACITY_LIVE_OBSERVATION","incident_type":kind,
       "measurement_classification":measurement,"target_id":"d"*32,"resource":resource,
       "run_id":RUN,"incident_id":INC,"phase":"FAULT","measured_at":datetime.now(timezone.utc).isoformat(),
       "probe":deepcopy(PROBES[kind]),"production_authorized":False,"operational_decision":"DENY"}
    refs=[{"evidence_id":"EVD-"+"A"*16,"payload_hash":"e"*64}]
    p={"classification":"SYNTHETIC_LAB_CAPACITY_RESOLUTION_PROPOSAL","profile":CAPACITY_PROFILE,
       "incident_type":kind,"review_id":REVIEW,"run_id":RUN,"incident_id":INC,
       "state":"PROPOSED","root_cause":"UNKNOWN","causality_established":False,"approval_required":True,
       "action_authorized":False,"production_authorized":False,"operational_decision":"DENY",
       "max_attempts":1,"decision_sha256":"a"*64,"review_receipt_sha256":"b"*64,
       "target_context_sha256":digest([INC,RUN,refs]),"observation_sha256":digest(o),
       "lab_action":{"action":action,"resource":resource,"target_id":o["target_id"]},
       "observed_evidence":[{**refs[0],"run_id":RUN,"incident_id":INC},
           {"evidence_id":"EVD-"+"B"*16,"payload_hash":"f"*64,"run_id":OTHER,"incident_id":"INC-CI-INGEST-"+"b"*32}]}
    return {"classification":"SYNTHETIC_LAB_CAPACITY_POLICY_INPUT","review_id":REVIEW,"plan":p,
            "plan_sha256":digest(p),"observation":o,"decision":"POLICY_REVIEW_REQUIRED",
            "action_authorized":False,"production_authorized":False,"operational_decision":"DENY"}

def rehash(a):
    a["plan"]["observation_sha256"]=digest(a["observation"])
    a["plan_sha256"]=digest(a["plan"])

class CapacityPolicyTest(unittest.TestCase):
    def test_scopes_and_default_disabled(self):
        for kind in PROBES:
            self.assertEqual(CAPACITY_SCOPES[kind][:2],WORKER_SCOPES[kind])
            a=input_for(kind)
            self.assertEqual(evaluate_capacity_admission(REVIEW,lambda _:a)["decision"],"HITL_REQUIRED")
            self.assertEqual(evaluate_capacity_admission(REVIEW,lambda _:a,enabled=True)["decision"],"LAB_ELIGIBLE")

    def test_stale_archive_wrong_target_and_false_fault(self):
        for kind in PROBES:
            for updates in ({"classification":"SYNTHETIC_COMPONENT_ARCHIVE_VERIFY"},{"phase":"after"},
                            {"target_id":"f"*32},{"measured_at":(datetime.now(timezone.utc)-timedelta(seconds=61)).isoformat()},
                            {"probe":{}},{"production_authorized":True}):
                a=input_for(kind);a["observation"].update(updates);rehash(a)
                self.assertEqual(evaluate_capacity_admission(REVIEW,lambda _:a,enabled=True)["decision"],"ESCALATE")
            for changes in ({"state":"ESCALATE"},{"max_attempts":True},{"target_context_sha256":"0"*64}):
                a=input_for(kind);a["plan"].update(changes);rehash(a)
                self.assertEqual(evaluate_capacity_admission(REVIEW,lambda _:a,enabled=True)["decision"],"ESCALATE")

    def test_real_journal_and_worker_contract(self):
        for kind in PROBES:
            with tempfile.TemporaryDirectory() as root:
                a=input_for(kind)
                connect=lambda:sqlite3.connect(Path(root)/"policy.sqlite3")
                reopen=lambda:CapacityAdmissionJournal(connect,lambda _:deepcopy(a),lambda:True)
                grant=reopen().issue(REVIEW)
                used=reopen().consume(**grant,workflow_id=RUN)
                args={**grant,"review_id":REVIEW,"plan_sha256":a["plan_sha256"]}
                result={**args,"classification":"SYNTHETIC_LAB_CAPACITY_ACTION_RECEIPT",
                        "status":"FIXTURE_ACTION_COMPLETED","receipt_id":"ACT-"+"b"*32,
                        "binding":used["binding"],"consumed_at":used["consumed_at"],"completed_at":used["consumed_at"],
                        "policy_readback_sha256":digest(used),"production_authorized":False,
                        "operational_decision":"DENY","executed_on_host":False}
                run={"mode":"DEMO","scenario_id":"CI-INGEST","status":"CREATED","run_id":RUN,"incident_id":INC}
                # Contract fixture only, NOT a real action completion.
                validate_capacity_result(result,run,args,used)
                self.assertEqual(reopen().read(grant["admission_id"])["consumed_at"],used["consumed_at"])
                with self.assertRaises(ValueError):reopen().consume(**grant,workflow_id=RUN)
                with self.assertRaises(ValueError):reopen().issue(REVIEW)
                with self.assertRaises(ValueError):AdmissionJournal(connect,lambda _:a,lambda:True).issue(REVIEW)

    def test_changed_observation_blocks_consume(self):
        with tempfile.TemporaryDirectory() as root:
            a=input_for("DISK_CAPACITY")
            journal=CapacityAdmissionJournal(lambda:sqlite3.connect(Path(root)/"policy.sqlite3"),lambda _:a,lambda:True)
            grant=journal.issue(REVIEW)
            a["observation"]["target_id"]="e"*32;rehash(a)
            with self.assertRaises(ValueError):journal.consume(**grant,workflow_id=RUN)
            self.assertIsNone(journal.read(grant["admission_id"])["consumed_at"])

    def test_real_fixture_action_after_policy_consumption(self):
        from lab_capacity_fixtures import CapacityFixture
        for kind in PROBES:
            with self.subTest(kind=kind),tempfile.TemporaryDirectory() as root,CapacityFixture(kind) as target:
                baseline=target.probe()
                target.inject()
                a=input_for(kind)
                a["observation"].update(target_id=target.target_id,probe=target.probe())
                a["plan"]["lab_action"]["target_id"]=target.target_id
                rehash(a)
                journal=CapacityAdmissionJournal(lambda:sqlite3.connect(Path(root)/"policy.sqlite3"),lambda _:a,lambda:True)
                grant=journal.issue(REVIEW)
                args={**grant,"review_id":REVIEW,"plan_sha256":a["plan_sha256"]}
                run={"mode":"DEMO","scenario_id":"CI-INGEST","status":"CREATED","run_id":RUN,"incident_id":INC}
                used=[]
                def consume(i,sha,rid):
                    used.append(journal.consume(i,sha,rid))
                    return used[-1]
                result=target.apply_consumed_admission(args=args,read_run=lambda:run,consume_verified=consume,
                    context_sha256=a["plan"]["target_context_sha256"])
                validate_capacity_result(result,run,args,used[0])
                self.assertEqual(target.probe(),baseline)
                self.assertEqual(target.attempts,1)
                with self.assertRaises(ValueError):target.apply_consumed_admission(args=args,read_run=lambda:run,consume_verified=consume,
                    context_sha256=a["plan"]["target_context_sha256"])
                self.assertEqual(len(used),1)

    def test_ambiguous_admission_burns_incarnation(self):
        from lab_capacity_fixtures import CapacityFixture
        with CapacityFixture("DISK_CAPACITY") as target:
            target.inject()
            fault=target.probe()
            args={"admission_id":"LAB-"+"a"*32,"admission_sha256":"b"*64,
                  "review_id":REVIEW,"plan_sha256":"d"*64}
            run={"run_id":RUN}
            calls=[]
            def consume(*args):
                calls.append(args)
                raise TimeoutError("ambiguous response")
            kwargs=dict(args=args,read_run=lambda:run,consume_verified=consume,context_sha256="e"*64)
            with self.assertRaises(TimeoutError):target.apply_consumed_admission(**kwargs)
            with self.assertRaises(ValueError):target.apply_consumed_admission(**kwargs)
            with self.assertRaises(ValueError):target.restore(target_id=target.target_id,action=target.action)
            self.assertEqual(target.probe(),fault)
            self.assertEqual(target.attempts,0)
            self.assertEqual(len(calls),1)

if __name__=="__main__":unittest.main()
