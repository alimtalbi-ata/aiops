"""Crash-process contract for the product capacity journal and checkpoint.

Actual SIGKILL and SQLite commits; trusted remote readback is a controlled
fixture, not a Core/Policy/Temporal integration qualification. No actions.
"""
import json
import os
from pathlib import Path
import signal
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from contextlib import closing
from unittest.mock import patch

from autonomous_dispatch import CapacityDispatch, CAPACITY_HISTORY_SCOPES, progress_for_run
from autonomous_resolution_memory import catalog_for_run
from enterprise_context import digest


class Clock:
    def __init__(self,path):
        self.path=Path(path)
    def connect(self):
        return sqlite3.connect(self.path)


def fixture(kind):
    i=list(CAPACITY_HISTORY_SCOPES).index(kind)+1
    rid="RUN-"+str(i)*16
    cid="RUN-"+str(i+3)*16
    witness="RUN-"+str(i+6)*16
    action,resource,measurement=CAPACITY_HISTORY_SCOPES[kind]
    review="AI-"+str(i)*32
    incident="INC-CI-CRASH-"+str(i)
    receipt="a"*64
    plan={"state":"PROPOSED","run_id":rid,"incident_id":incident,"review_id":review,
          "incident_type":kind,"lab_action":{"action":action,"resource":resource,"target_id":str(i)*32}}
    ph=digest(plan)
    history={"workflow_id":rid,"receipt_sha256":receipt,"attempt":1}
    verdict={"status":"RECOVERED","original_run_id":rid,"comparison_run_id":cid,
             "receipt_sha256":receipt,"worker_action_verified":True,"learn_eligible":True,
             "worker_history_sha256":digest(history),"production_authorized":False,"causality_established":False}
    case={"incident_type":kind,"original_run_id":rid,"comparison_run_id":cid,
          "receipt_id":"ACT-"+str(i)*32,"receipt_sha256":receipt,"verification":verdict,
          "temporal":history,"fresh_observation":{"run_id":"RUN-"+chr(65+i)*16},
          "plan_sha256":ph,"status":"RECOVERED","plan":{"plan":plan,"plan_sha256":ph},
          "worker_submissions":1,"action_attempts":1,"review":{"review_id":review}}
    record={"classification":"SYNTHETIC_LAB_CAPACITY_DISPATCH","run_id":rid,"incident_id":incident,
            "incident_type":kind,"target_id":str(i)*32,"resource":resource,"witness_run_id":witness,
            "detection_sha256":"b"*64,"witness_sha256":"c"*64,"context_sha256":"d"*64,
            "state":"SUBMITTING","review_id":review,"review_sha256":"e"*64,"decision_sha256":"f"*64,
            "plan_sha256":ph,"receipt_sha256":None,"history_sha256":None,"verification_sha256":None,
            "learn_sha256":None,"production_authorized":False,"action_authorized":False,"operational_decision":"DENY"}
    content={"classification":"SYNTHETIC_MEASURED_RESOLUTION_REFERENCE","source_run_id":rid,
             "comparison_run_id":cid,"refresh_run_id":case["fresh_observation"]["run_id"],
             "incident_id":incident,"incident_type":kind,"review_id":review,"scope":resource,
             "action":action,"measurement_classification":measurement,"root_cause":"UNKNOWN",
             "plan_sha256":ph,"review_receipt_sha256":record["review_sha256"],
             "decision_sha256":record["decision_sha256"],"action_receipt_sha256":receipt,
             "verification_sha256":digest(verdict),"temporal_history_sha256":digest(history),
             "policy_readback_sha256":"0"*64,"outcome":"RECOVERED","observed_evidence":False,
             "action_authorized":False,"production_authorized":False,"causality_established":False,
             "operational_decision":"DENY"}
    return record,case,content


def validator(case,content):
    def validate(candidate,**_):
        if CapacityDispatch.recovery_case(candidate)!=case:
            raise ValueError("fixture readback mismatch")
        return content
    return validate


def seed(clock,record):
    # Start at the already-admitted SUBMITTING boundary; no real admission.
    with closing(clock.connect()) as db,db:
        db.execute("CREATE TABLE capacity_dispatch (run_id TEXT PRIMARY KEY, target_id TEXT UNIQUE NOT NULL, witness_run_id TEXT UNIQUE NOT NULL, payload TEXT NOT NULL, payload_hash TEXT NOT NULL)")
        db.execute("INSERT INTO capacity_dispatch VALUES(?,?,?,?,?)",
                   (record["run_id"],record["target_id"],record["witness_run_id"],json.dumps(record),digest(record)))


def kill_now(*args,**kwargs):
    os.kill(os.getpid(),signal.SIGKILL)


def child(db_path,kind,boundary):
    _,case,content=fixture(kind)
    dispatch=CapacityDispatch(Clock(db_path))
    with patch("autonomous_resolution_memory.validate_capacity_reference",side_effect=validator(case,content)):
        dispatch.checkpoint_recovery(case)
        if boundary=="AFTER_CHECKPOINT":
            kill_now()
        elif boundary=="AFTER_LEARN":
            # Kill precisely after the real _remember_reference commit,
            # immediately before the final journal reconciliation.
            with patch.object(CapacityDispatch,"reconcile_recovered",side_effect=kill_now):
                dispatch.reconcile_checkpoint(case["original_run_id"])
    raise RuntimeError("child did not reach crash boundary")


@unittest.skipUnless(sys.platform=="linux","Linux SIGKILL contract")
class CrashContract(unittest.TestCase):
    def test_all_families_both_crash_boundaries(self):
        for kind in CAPACITY_HISTORY_SCOPES:
            for boundary in ("AFTER_CHECKPOINT","AFTER_LEARN"):
                with self.subTest(kind=kind,boundary=boundary),tempfile.TemporaryDirectory() as tmp:
                    clock=Clock(Path(tmp)/"world.sqlite3")
                    record,case,content=fixture(kind)
                    rid=record["run_id"]
                    seed(clock,record)
                    proc=subprocess.run([sys.executable,str(Path(__file__).resolve()),"--child",
                        str(clock.path),kind,boundary],capture_output=True,timeout=20)
                    self.assertEqual(proc.returncode,-signal.SIGKILL,proc.stderr.decode(errors="replace"))
                    dispatch=CapacityDispatch(clock)
                    checkpoint=dispatch.read_checkpoint(rid)
                    self.assertEqual(checkpoint["prior_journal_sha256"],digest(record))
                    self.assertEqual(dispatch.read(rid),record)
                    progress=progress_for_run(clock,rid)
                    self.assertEqual(progress["state"],"SUBMITTING")
                    self.assertTrue(progress["reconciliation_required"])
                    self.assertFalse(progress["retry_authorized"])
                    self.assertIsNone(progress["learn"])
                    before=catalog_for_run(clock,rid)["cases"]
                    self.assertEqual(len(before),int(boundary=="AFTER_LEARN"))
                    with patch("autonomous_resolution_memory.validate_capacity_reference",side_effect=ValueError("remote readback missing")):
                        with self.assertRaises(ValueError):
                            dispatch.reconcile_checkpoint(rid)
                    self.assertEqual(dispatch.read(rid),record)
                    self.assertEqual(catalog_for_run(clock,rid)["cases"],before)
                    with patch("autonomous_resolution_memory.validate_capacity_reference",side_effect=validator(case,content)):
                        result=dispatch.reconcile_checkpoint(rid)
                        replay=CapacityDispatch(clock).reconcile_checkpoint(rid)
                    self.assertEqual(result,replay)
                    self.assertEqual(result["checkpoint_sha256"],digest(checkpoint))
                    self.assertEqual(result["journal"]["state"],"RECOVERED")
                    after=catalog_for_run(clock,rid)["cases"]
                    self.assertEqual(len(after),1)
                    if before:self.assertEqual(before,after)
                    self.assertEqual(after[0]["case_sha256"],result["journal"]["learn_sha256"])
                    self.assertEqual(progress_for_run(clock,rid)["state"],"RECOVERED")
                    with closing(clock.connect()) as db:
                        self.assertEqual(db.execute("PRAGMA integrity_check").fetchone()[0],"ok")
                        self.assertEqual(db.execute("SELECT COUNT(*) FROM capacity_dispatch").fetchone()[0],1)
                        self.assertEqual(db.execute("SELECT COUNT(*) FROM capacity_recovery_checkpoint").fetchone()[0],1)
                        self.assertEqual(db.execute("SELECT COUNT(*) FROM measured_resolution_memory").fetchone()[0],1)
                    print(kind,boundary,"SIGKILL_REOPEN_PASS",flush=True)


if __name__=="__main__":
    if len(sys.argv)==5 and sys.argv[1]=="--child":
        child(*sys.argv[2:])
    else:
        unittest.main()
