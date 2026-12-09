"""Minimal isolated SQLite contract test, no Docker, grant or dispatch."""
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from e17_hitl_boundary_snapshot import snapshot,compare,digest
class Tests(unittest.TestCase):
    def test_native_before_after_and_reject_duplicate(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"world.sqlite3"
            episode={"classification":"V3_E17_NAMED_EPISODE_READY","run_id":"RUN-"+"A"*16,
                     "incident_id":"INC-CI-INGEST-"+"a"*32,"context_sha256":"b"*64,
                     "lab_action":{"action":"RESET_LAB_HTTP_DELAY"},"production_authorized":False}
            db=sqlite3.connect(path)
            db.execute("CREATE TABLE hitl_decision_receipts(receipt_id,payload,payload_hash)")
            db.execute("CREATE TABLE e17_submission_attempts(run_id,receipt_id,receipt_sha256,state)")
            db.commit()
            before=snapshot(path,episode)
            record={k:episode[k] for k in ("run_id","incident_id","context_sha256","lab_action","production_authorized")}
            record.update(receipt_id="HITL-"+"c"*32,evaluated_context_sha256=episode["context_sha256"],
                          decision_permission="e17:decide",decision="SIMULATE_ONLY",operational_decision="DENY",
                          named_actor={"subject":"fixture"},recorded_at="fixture")
            h=digest(record)
            binding={k:record[k] for k in ("run_id","incident_id","context_sha256","lab_action","receipt_id")}
            binding.update(receipt_sha256=h,workflow_id=episode["run_id"])
            reservation={"binding":binding,"production_authorized":False}
            db.execute("INSERT INTO hitl_decision_receipts VALUES(?,?,?)",(record["receipt_id"],json.dumps(record),h))
            db.execute("CREATE TABLE hitl_lab_reservations(run_id,receipt_id,payload,payload_hash)")
            db.execute("INSERT INTO hitl_lab_reservations VALUES(?,?,?,?)",(episode["run_id"],record["receipt_id"],json.dumps(reservation),digest(reservation)))
            row=(episode["run_id"],record["receipt_id"],h,"SUBMITTED")
            db.execute("INSERT INTO e17_submission_attempts VALUES(?,?,?,?)",row)
            db.commit()
            after=snapshot(path,episode)
            self.assertFalse(compare(before,after,reservation)["human_presence_attested"])
            db.execute("INSERT INTO e17_submission_attempts VALUES(?,?,?,?)",row);db.commit()
            with self.assertRaises(ValueError):compare(before,snapshot(path,episode),reservation)
            db.close()
