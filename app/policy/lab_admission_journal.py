"""Policy-owned single-use LAB admission journal.

Only trusted service code supplies the database, verified loader and deployment
opt-in. No endpoint, executable command or HITL receipt is created here.
A consumed admission is a record of admission, NOT evidence of execution.
The target owner must independently enforce current scope and incarnation.
"""
from contextlib import closing
from datetime import datetime, timezone
import hmac
import json
import sqlite3
import uuid
from .lab_autonomy import evaluate_lab_admission, digest, matches, RULE

TTL_SECONDS=60

class AdmissionJournal:
    def __init__(self, connect, load_verified, enabled):
        self._connect=connect
        self._load=load_verified
        self._enabled=enabled
        with closing(connect()) as db,db:
            db.execute("""CREATE TABLE IF NOT EXISTS lab_admissions (
                admission_id TEXT PRIMARY KEY, review_id TEXT NOT NULL UNIQUE,
                run_id TEXT NOT NULL UNIQUE, target_id TEXT NOT NULL UNIQUE,
                payload TEXT NOT NULL, payload_hash TEXT NOT NULL,
                consumed_at TEXT)""")

    def _eligible(self,review_id):
        # Freeze the single trusted loader result for this evaluation, avoiding
        # two different reads of the plan inside the same decision.
        admission=self._load(review_id)
        decision=evaluate_lab_admission(review_id,lambda _:admission,enabled=self._enabled())
        if decision["decision"]!="LAB_ELIGIBLE":
            raise ValueError("LAB admission not eligible")
        p=admission["plan"]
        return {"review_id":review_id,"run_id":p["run_id"],"incident_id":p["incident_id"],
                "workflow_id":p["run_id"],"plan_sha256":admission["plan_sha256"],
                "context_sha256":p["target_context_sha256"],"lab_action":p["lab_action"],
                "rule":RULE,"max_attempts":1}

    def _check_commit_boundary(self,binding):
        """Optional profile-specific check within the write transaction."""

    def issue(self,review_id):
        binding=self._eligible(review_id)
        record={"classification":"LAB_POLICY_ADMISSION","admission_id":"LAB-"+uuid.uuid4().hex,
                "binding":binding,"issued_at":datetime.now(timezone.utc).isoformat(),
                "ttl_seconds":TTL_SECONDS,"production_authorized":False,
                "operational_decision":"DENY","executed_on_host":False}
        sha=digest(record)
        try:
            with closing(self._connect()) as db,db:
                db.execute("BEGIN IMMEDIATE")
                self._check_commit_boundary(binding)
                db.execute("INSERT INTO lab_admissions VALUES(?,?,?,?,?,?,NULL)",
                    (record["admission_id"],review_id,binding["run_id"],binding["lab_action"]["target_id"],
                     json.dumps(record,sort_keys=True,separators=(",",":")),sha))
        except sqlite3.IntegrityError as exc:
            raise ValueError("LAB admission already issued") from exc
        return {"admission_id":record["admission_id"],"admission_sha256":sha}

    @staticmethod
    def _read(db,admission_id):
        if not matches(admission_id,r"LAB-[a-f0-9]{32}"):
            raise ValueError("invalid admission identifier")
        row=db.execute("SELECT review_id,run_id,target_id,payload,payload_hash,consumed_at FROM lab_admissions WHERE admission_id=?",
                       (admission_id,)).fetchone()
        if row is None:raise ValueError("unknown admission")
        p=json.loads(row[3])
        b=p["binding"]
        if (p["classification"]!="LAB_POLICY_ADMISSION" or p["admission_id"]!=admission_id
                or digest(p)!=row[4] or (b["review_id"],b["run_id"],b["lab_action"]["target_id"])!=row[:3]
                or p["production_authorized"] is not False or p["operational_decision"]!="DENY"
                or p["executed_on_host"] is not False or p["ttl_seconds"]!=TTL_SECONDS):
            raise ValueError("corrupt admission")
        return {"record":p,"admission_sha256":row[4],"consumed_at":row[5]}

    def read(self,admission_id):
        with closing(self._connect()) as db:
            return self._read(db,admission_id)

    def consume(self,admission_id,admission_sha256,workflow_id):
        previous=self.read(admission_id)
        record=previous["record"]
        if (not matches(admission_sha256,r"[a-f0-9]{64}")
                or not hmac.compare_digest(previous["admission_sha256"],admission_sha256)
                or previous["consumed_at"] is not None
                or workflow_id!=record["binding"]["workflow_id"]):
            raise ValueError("admission unavailable for workflow")
        fresh=self._eligible(record["binding"]["review_id"])
        if fresh!=record["binding"]:raise ValueError("admission context changed")
        with closing(self._connect()) as db,db:
            db.execute("BEGIN IMMEDIATE")
            current=self._read(db,admission_id)
            stamp=datetime.now(timezone.utc)
            age=(stamp-datetime.fromisoformat(record["issued_at"])).total_seconds()
            if current!=previous or not 0<=age<=TTL_SECONDS or self._enabled() is not True:
                raise ValueError("admission expired, disabled or consumed")
            self._check_commit_boundary(fresh)
            used_at=stamp.isoformat()
            if db.execute("UPDATE lab_admissions SET consumed_at=? WHERE admission_id=? AND consumed_at IS NULL",
                          (used_at,admission_id)).rowcount!=1:
                raise ValueError("admission consumption conflict")
        return {"classification":"LAB_POLICY_ADMISSION_CONSUMED","admission_id":admission_id,
                "admission_sha256":admission_sha256,"binding":fresh,"consumed_at":used_at,
                "execution_status":"NOT_EXECUTED","production_authorized":False,
                "operational_decision":"DENY","executed_on_host":False}


class CapacityAdmissionJournal(AdmissionJournal):
    """Reuse the durable admission journal, with a separate fixed profile.

    Not mounted by the existing E17 HTTP authority. The deployment owner
    must provide an independently verified live loader before activation.
    The inherited unique indexes also prevent competing E17 admissions.
    """
    def _eligible(self,review_id):
        from copy import deepcopy
        from .lab_autonomy import evaluate_capacity_admission,CAPACITY_RULE,CAPACITY_PROFILE
        a=deepcopy(self._load(review_id))
        decision=evaluate_capacity_admission(review_id,lambda _:a,enabled=self._enabled())
        if decision["decision"]!="LAB_ELIGIBLE":raise ValueError("capacity admission not eligible")
        p=a["plan"]
        return {"review_id":review_id,"run_id":p["run_id"],"incident_id":p["incident_id"],
                "workflow_id":p["run_id"],"plan_sha256":a["plan_sha256"],
                "context_sha256":p["target_context_sha256"],"lab_action":p["lab_action"],
                "rule":CAPACITY_RULE,"profile":CAPACITY_PROFILE,"incident_type":p["incident_type"],
                "max_attempts":1}
