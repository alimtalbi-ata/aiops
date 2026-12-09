"""Isolated native PostgreSQL transaction tests; all receipts are synthetic fixtures."""
import copy
import json
import os
import unittest
from unittest.mock import patch
from core.v3_e17_lab_ownership import provision
from core.v3_e17_reconcile import persist, plan, digest
from shared.db import db


def fixture(recovered=True):
    rid=provision(tenant="ACME",batch_sha256="a"*64,severity="P1")
    other=provision(tenant="ACME",batch_sha256="b"*64,severity="P1")
    iid="INC-CI-INGEST-"+"a"*32
    refs={}
    with db() as c:
        for run,incident,prefix in ((rid,iid,"A"),(other,"INC-CI-INGEST-"+"b"*32,"B")):
            refs[run]=[]
            for n in range(2):
                eid="EVD-"+prefix*15+str(n)
                payload={"run_id":run,"incident_id":incident,"resource":"NODE-CI-ROOT","signal":{"fixture":n}}
                ph=digest(payload)
                c.execute("INSERT INTO aiops.evidence(evidence_id,source,claim,confidence,provenance,payload_hash,payload) VALUES(%s,'v3-synthetic-ingestion','CI',1,%s,%s,%s)",
                          (eid,json.dumps({"synthetic":True,"run_id":run}),ph,json.dumps(payload)))
                refs[run].append({"evidence_id":eid,"payload_hash":ph})
            c.execute("INSERT INTO aiops.gates(gate_id,run_id,stage,state,decision) VALUES(%s,%s,'POLICY','PASS','SIMULATE')",("GATE-"+prefix,run))
    deny={"operational_decision":"DENY","production_authorized":False}
    scope={"action":"RESET_LAB_HTTP_DELAY","resource":"NODE-CI-ROOT","target_id":"c"*32}
    ctx=digest([iid,rid,refs[rid]])
    h={"classification":"SYNTHETIC_HITL_DECISION_RECEIPT","receipt_id":"HITL-"+"d"*32,"decision":"SIMULATE_ONLY",
       "decision_permission":"e17:decide","named_actor":{"issuer":"issuer","audience":"client","subject":"fixture","tenant":"ACME"},
       "run_id":rid,"incident_id":iid,"lab_action":scope,"context_sha256":ctx,"evaluated_context_sha256":ctx,
       "recorded_at":"2026-01-01T10:00:00+00:00","executed_on_host":False,**deny}
    b={"run_id":rid,"workflow_id":rid,"incident_id":iid,"context_sha256":ctx,"receipt_id":h["receipt_id"],
       "receipt_sha256":digest(h),"lab_action":scope}
    a={"classification":"SYNTHETIC_LAB_ACTION_RECEIPT","status":"SIMULATED","receipt_id":"ACT-"+"e"*32,
       "binding":b,"completed_at":"2026-01-01T10:00:01Z","executed_on_host":False,**deny}
    w={"classification":"V3_E17_WORKER_RECEIPT_READBACK","run_id":rid,"action_receipt":a,
       "action_receipt_sha256":digest(a),"history_events":5,"activities_completed":1,
       "core_business_stages_qualified":False,**deny}
    v={"classification":"SYNTHETIC_LAB_VERIFY","status":"RECOVERED" if recovered else "NOT_RECOVERED",
       "original_run_id":rid,"comparison_run_id":other,"action_receipt_id":a["receipt_id"],
       "action_receipt_sha256":digest(a),"original_evidence":refs[rid],"comparison_evidence":refs[other],
       "measurements":{"baseline_ms":10,"incident_ms":120,"recovery_ms":11 if recovered else 120,
                       "within_baseline_tolerance":recovered},"causality_established":False,**deny}
    report={"classification":"SYNTHETIC_GAMMA_E17_VERIFIED_READBACK","worker":w,"verification":v,
            "core_business_stages_qualified":False,**deny}
    kinds=["WORKFLOW_EXECUTION_STARTED","ACTIVITY_TASK_SCHEDULED","ACTIVITY_TASK_STARTED","ACTIVITY_TASK_COMPLETED","WORKFLOW_EXECUTION_COMPLETED"]
    events=[{"event_id":n,"event_type":"EVENT_TYPE_"+kind,"event_time_utc":"2026-01-01T10:00:01Z"} for n,kind in enumerate(kinds,1)]
    native={"classification":"V3_E17_TEMPORAL_NATIVE_READBACK","workflow_id":rid,
            "temporal_run_id":"11111111-2222-4444-8888-111111111111","workflow_type":"E17ProductRecoveryWorkflow",
            "activity_type":"v3_e17_reset_lab_http_delay","activity_attempt":1,"history_events":5,"events":events,
            "event_projection_sha256":digest(events),"action_receipt_sha256":digest(a),"raw_payload_exported":False,
            "production_authorized":False}
    reservation={"classification":"SYNTHETIC_LAB_RESERVATION","binding":b,"executed_on_host":False,
                 "action_authorized":False,**deny}
    owner={"classification":"V3_E17_LIVE_OWNER_TERMINAL_READBACK","run_id":rid,"incident_id":iid,
           "temporal_run_id":native["temporal_run_id"],"action_receipt":a,"hitl":h,"reservation":reservation,
           "reservation_sha256":digest(reservation),"journal":{"run_id":rid,"receipt_id":b["receipt_id"],
               "receipt_sha256":b["receipt_sha256"],"state":"SUBMITTED"},**deny}
    return report,native,owner


class ReconcileTests(unittest.TestCase):
    def setUp(self):
        self.assertEqual(os.getenv("DATABASE_URL"),"postgresql:///aiops_e17_reconcile")
        self.assertEqual(os.getenv("GITHUB_ACTIONS"),"true")
        with db() as c:
            self.assertEqual(c.execute("SELECT current_database()").fetchone(),("aiops_e17_reconcile",))
            c.execute("TRUNCATE aiops.runs,aiops.incidents,aiops.evidence CASCADE")

    def snapshot(self):
        with db() as c:
            return (c.execute("SELECT run_id,status,version FROM aiops.runs ORDER BY run_id").fetchall(),
                    c.execute("SELECT count(*) FROM aiops.run_events").fetchone(),
                    c.execute("SELECT count(*) FROM aiops.command_receipts").fetchone(),
                    c.execute("SELECT run_id,stage,state FROM aiops.run_stage_state ORDER BY run_id,stage").fetchall())

    def test_exact_commit_and_idempotency(self):
        args=fixture()
        p=persist(*args,expected_version=1)
        self.assertEqual((p["status"],p["final_version"],p["idempotent"]),("RESOLVED",4,False))
        snap=self.snapshot()
        self.assertTrue(persist(*args,expected_version=1)["idempotent"])
        self.assertEqual(self.snapshot(),snap)
        with db() as c:
            self.assertEqual(c.execute("SELECT status,version FROM aiops.runs WHERE run_id=%s",(p["comparison_run_id"],)).fetchone(),("CREATED",1))
            self.assertEqual(c.execute("SELECT state FROM aiops.run_stage_state WHERE run_id=%s AND stage='LEARN'",(p["run_id"],)).fetchone(),("PENDING",))
        self.assertFalse(p["learn_eligible"])

    def test_not_recovered_blocks(self):
        p=persist(*fixture(False),expected_version=1)
        self.assertEqual((p["status"],p["final_version"]),("BLOCKED",4))

    def test_foreign_proofs_and_stale_version_no_write(self):
        args=fixture()
        before=self.snapshot()
        for index,field,value in ((1,"temporal_run_id","99999999-2222-4444-8888-111111111111"),
                                  (2,"reservation_sha256","0"*64),(2,"production_authorized",True)):
            bad=copy.deepcopy(args)
            bad[index][field]=value
            with self.assertRaises(ValueError):
                persist(*bad,expected_version=1)
            self.assertEqual(self.snapshot(),before)
        with self.assertRaises(ValueError):
            persist(*args,expected_version=2)
        self.assertEqual(self.snapshot(),before)

    def test_evidence_mutation_no_write(self):
        args=fixture()
        rid=args[0]["verification"]["original_run_id"]
        with db() as c:
            c.execute("UPDATE aiops.evidence SET payload_hash=%s WHERE provenance->>'run_id'=%s",("0"*64,rid))
        before=self.snapshot()
        with self.assertRaises(ValueError):
            persist(*args,expected_version=1)
        self.assertEqual(self.snapshot(),before)

    def test_terminal_failure_rolls_back(self):
        from core import main
        original=main.apply_run_command
        args=fixture()
        before=self.snapshot()
        def fail(c,rid,command):
            if command.command=="RESOLVE":
                raise RuntimeError("test rollback")
            return original(c,rid,command)
        with patch.object(main,"apply_run_command",side_effect=fail),self.assertRaises(RuntimeError):
            persist(*args,expected_version=1)
        self.assertEqual(self.snapshot(),before)
