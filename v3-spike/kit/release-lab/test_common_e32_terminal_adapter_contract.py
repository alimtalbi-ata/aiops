"""Disposable Core/PostgreSQL contract for the exact E32 terminal readback adapter.

A fixture exercises the closure/readback boundary only. It never uses an
archive as live input, calls the Worker, or runs a Temporal workflow.
"""
import json
import os
import subprocess
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from core import main
from core import test_v3_e32_reconcile_transaction as existing
import e32_native_receiver_reconcile as receiver

TEMPORAL_FIXTURE="11111111-2222-4444-8888-111111111111"
DATABASE="postgresql:///aiops_e32_reconcile"

class TerminalContract(unittest.TestCase):
    def fixtures(self,verdict):
        bound=existing.Transaction()
        bound.setUp()
        if verdict=="NOT_RECOVERED":
            with existing.db() as c:
                c.execute("truncate aiops.run_stage_state,aiops.command_receipts,aiops.run_events,aiops.runs,aiops.evidence,aiops.incidents cascade")
            bound.prepare(verdict)
        bound.bind_native(TEMPORAL_FIXTURE)
        return bound

    def sql_adapter(self,checks):
        actual=subprocess.run
        def local(cmd,*,input,stdout,stderr,timeout,check):
            # A local PostgreSQL adapter for the test only, never on a deployed service.
            if (os.environ.get("DATABASE_URL")!=DATABASE or os.environ.get("GITHUB_ACTIONS")!="true"
                    or cmd[:4]!=["docker","exec","-i","test-postgres"]
                    or cmd[4:10]!=["psql","-X","-qAt","-v","ON_ERROR_STOP=1","-v"]
                    or cmd[-4:]!=["-U","aiops","-d","aiops"]
                    or not cmd[10].startswith("rid=RUN-")
                    or b"BEGIN TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY" not in input):
                raise ValueError("foreign readback context")
            checks.append(True)
            return actual(["psql",DATABASE,*cmd[5:11]],input=input,stdout=stdout,stderr=stderr,
                          timeout=timeout,check=check)
        return local

    def test_terminal_success_and_refusal_native_schema(self):
        for verdict,state,stage in (("RECOVERED","RESOLVED","PASS"),("NOT_RECOVERED","BLOCKED","BLOCKED")):
            with self.subTest(verdict=verdict):
                f=self.fixtures(verdict)
                result=f.persist(temporal=TEMPORAL_FIXTURE)
                before=f.state()
                projection=main.get_run(f.r["run_id"])
                api=receiver.terminal_readback(result,projection)
                identity=SimpleNamespace(containers=(("postgres","test-postgres"),),
                               producer_run=48851448499,daemon_id="fixture",bom_sha256="fixture")
                reads=[]
                with patch.object(receiver.subprocess,"run",self.sql_adapter(reads)):
                    pg=receiver.terminal_sql_readback(identity,result,api)
                self.assertEqual(len(reads),1)
                self.assertEqual((api["status"],api["reconcile_stage"]),(state,stage))
                self.assertEqual((pg["run"]["status"],pg["stage"]["state"]),(state,stage))
                self.assertTrue(pg["transaction_read_only"])
                self.assertEqual(pg["event"]["joined_receipt_sha256"],api["joined_receipt_sha256"])
                self.assertEqual(f.state(),before)

    def test_unrelated_or_completed_workflow_without_closure_is_not_success(self):
        f=self.fixtures("RECOVERED")
        before=f.state()
        report=receiver.bounded_failure_readback(main.get_run(f.r["run_id"]),f.r["run_id"],f.r["incident_id"])
        self.assertEqual((report["core_status"],report["reconciled_events"]),("CREATED",0))
        with self.assertRaises(ValueError):
            receiver.bounded_failure_readback(main.get_run(f.r["run_id"]),"RUN-FFFF0000FFFF0000",f.r["incident_id"])
        self.assertEqual(f.state(),before)

    def test_terminal_projection_rejects_changed_run_and_event(self):
        f=self.fixtures("RECOVERED")
        result=f.persist(temporal=TEMPORAL_FIXTURE)
        projection=main.get_run(f.r["run_id"])
        event,=[e for e in projection["events"] if e["event_type"]=="E32_OUTCOME_RECONCILED"]
        event["payload"]["joined_receipt_sha256"]="0"*64
        with self.assertRaises(ValueError): receiver.terminal_readback(result,projection)
