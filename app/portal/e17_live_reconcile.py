"""Join only live private E17 owner and native history; never load archives.

The named operator has no reconciliation route. The owner calls this after
confirmed submission, real independent Verify and closure of the TLS listener.
Raw named decision data stays within the owner process.
"""
from contextlib import closing
import json
from core.v3_e17_reconcile import persist, digest, require
from portal.e17_measured_episode import MeasuredEpisode
from hitl_demo import DurableApprovalGate
from e17_submission_journal import SubmissionJournal


def owner_readback(live, receipt, native):
    require(type(live) is MeasuredEpisode,"live measured owner required")
    ep=live.episode
    scoped=ep.decision.scoped
    gate,journal=scoped.gate,scoped.journal
    b=receipt["binding"]
    require(type(gate) is DurableApprovalGate and gate.require_named is True
            and type(journal) is SubmissionJournal and journal.clock is gate.clock
            and b["run_id"]==b["workflow_id"]==ep.run_id
            and b["incident_id"]==ep.incident_id and b["lab_action"]["target_id"]==ep.target_id
            and native["workflow_id"]==ep.run_id and native["action_receipt_sha256"]==digest(receipt)
            and live.target.read_action_result(receipt["receipt_id"])==receipt,
            "foreign live owner")
    # Read the durable decision, reservation and submission in one SQLite
    # read-only snapshot. This is not a new authorization or reservation.
    with closing(gate.clock.connect()) as c:
        c.execute("PRAGMA query_only=ON")
        c.execute("BEGIN")
        stored=gate._read_receipt(c,b["receipt_id"])
        row=c.execute("SELECT payload,payload_hash,target_id,receipt_id FROM hitl_lab_reservations WHERE run_id=?",
                      (ep.run_id,)).fetchone()
        sent=c.execute("SELECT run_id,receipt_id,receipt_sha256,state FROM e17_submission_attempts WHERE run_id=?",
                       (ep.run_id,)).fetchone()
        require(stored["receipt_sha256"]==b["receipt_sha256"] and row is not None
                and row[2:]==(ep.target_id,b["receipt_id"])
                and sent==(ep.run_id,b["receipt_id"],b["receipt_sha256"],"SUBMITTED"),
                "unconfirmed owner journal or reservation")
        reservation=json.loads(row[0])
        require(digest(reservation)==row[1] and reservation["binding"]==b,
                "changed durable reservation")
        c.rollback()
    require(live.target.read_action_result(receipt["receipt_id"])==receipt,"changed target result")
    return {"classification":"V3_E17_LIVE_OWNER_TERMINAL_READBACK","run_id":ep.run_id,
            "incident_id":ep.incident_id,"temporal_run_id":native["temporal_run_id"],
            "action_receipt":receipt,"hitl":stored["record"],"reservation":reservation,
            "reservation_sha256":row[1],"journal":dict(zip(("run_id","receipt_id","receipt_sha256","state"),sent)),
            "operational_decision":"DENY","production_authorized":False}


def reconcile_live(live,report,native):
    receipt=report["worker"]["action_receipt"]
    owner=owner_readback(live,receipt,native)
    # A fresh owned ingestion starts at version 1. Never select a newer
    # version to force a conflicting transaction to succeed.
    return persist(report,native,owner,expected_version=1)
