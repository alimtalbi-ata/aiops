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


class N8nEnterpriseAdmissionJournal(AdmissionJournal):
    """Private E33 journal using the existing unique Run/target constraints.

    The deployment must supply an independent live preflight loader AND a
    verified authorization reader. No HTTP route or action execution here.
    The authorization reader is not a request-owned boolean or model verdict.
    """
    PROFILE="ENTERPRISE_DISPOSABLE_PROXY_LAB_V1"
    SCOPES={
        "NETWORK_PACKET_LOSS":("RESTORE_LAB_UDP_ECHO_PROXY","NODE-CI-ENT-NET-PAR"),
        "VCENTER_API_DOWN":("RESTORE_LAB_HTTP_MANAGEMENT_PROXY","NODE-CI-ENT-ESXI-PAR"),
        "NAS_PROTOCOL_UNAVAILABLE":("RESTORE_LAB_FILE_READ_PROXY","NODE-CI-ENT-NAS-LYO"),
    }

    def __init__(self,connect,load_verified,enabled,read_authorization):
        if not all(callable(f) for f in (connect,load_verified,enabled,read_authorization)):
            raise ValueError("private deployment readers required")
        self._read_authorization=read_authorization
        super().__init__(connect,load_verified,enabled)

    def _eligible(self,review_id):
        from copy import deepcopy
        import time
        if self._enabled() is not True or not matches(review_id,r"N8N-[a-f0-9]{32}"):
            raise ValueError("disabled or invalid E33 review")
        p=deepcopy(self._load(review_id))
        fields={"classification","profile","run_id","incident_id","target_id","owner_id",
                "incident_type","lab_action","review_record_sha256","evidence_record_sha256",
                "binding_sha256","observation_sha256","deadline_monotonic_ns","max_attempts",
                "action_authorized","production_authorized","operational_decision"}
        if (type(p) is not dict or set(p)!=fields
                or p["classification"]!="N8N_ENTERPRISE_PROXY_PRIVATE_PREFLIGHT_ONLY"
                or p["profile"]!=self.PROFILE
                or not matches(p["run_id"],r"RUN-[A-F0-9]{16}")
                or p["incident_type"] not in self.SCOPES
                or not matches(p["incident_id"],r"INC-N8N-LAB-"+p["incident_type"]+r"-[A-Z0-9]{1,32}")
                or not all(matches(p[k],r"[a-f0-9]{32}") for k in ("target_id","owner_id"))
                or not all(matches(p[k],r"[a-f0-9]{64}") for k in
                           ("review_record_sha256","evidence_record_sha256","binding_sha256","observation_sha256"))
                or review_id!="N8N-"+digest([p["run_id"],p["review_record_sha256"]])[:32]
                or type(p["deadline_monotonic_ns"]) is not int
                or not 0<p["deadline_monotonic_ns"]-time.monotonic_ns()<=60*10**9
                or type(p["max_attempts"]) is not int or p["max_attempts"]!=0
                or p["action_authorized"] is not False or p["production_authorized"] is not False
                or p["operational_decision"]!="DENY"):
            raise ValueError("unverified E33 preflight")
        action,resource=self.SCOPES[p["incident_type"]]
        scope={"action":action,"resource":resource,"target_id":p["target_id"]}
        if p["lab_action"]!=scope:
            raise ValueError("foreign E33 action")
        plan_sha=digest(p)
        # A distinct trusted reader must independently establish authorization
        # and its binding to this exact plan. There is deliberately no default
        # reader, no synthesized approval and no service wiring in this class.
        auth=deepcopy(self._read_authorization(review_id))
        expected={"classification":"VERIFIED_N8N_LAB_AUTHORIZATION_ONLY",
                  "review_id":review_id,"run_id":p["run_id"],"plan_sha256":plan_sha,
                  "decision":"APPROVED_LAB_ONLY","production_authorized":False}
        if (type(auth) is not dict or set(auth)!=set(expected)|{"authorization_sha256"}
                or any(auth[k]!=v for k,v in expected.items())
                or auth["production_authorized"] is not False
                or auth["authorization_sha256"]!=digest(expected)):
            raise ValueError("independent E33 authorization missing")
        return {"review_id":review_id,"run_id":p["run_id"],"incident_id":p["incident_id"],
                "workflow_id":p["run_id"],"plan_sha256":plan_sha,
                "context_sha256":p["binding_sha256"],"review_receipt_sha256":p["review_record_sha256"],
                "evidence_record_sha256":p["evidence_record_sha256"],
                "observation_sha256":p["observation_sha256"],"owner_id":p["owner_id"],
                "authorization_sha256":auth["authorization_sha256"],
                "deadline_monotonic_ns":p["deadline_monotonic_ns"],"lab_action":scope,
                "rule":self.PROFILE,"profile":self.PROFILE,"incident_type":p["incident_type"],
                "max_attempts":1}

    def _check_commit_boundary(self,binding):
        import time
        if self._enabled() is not True or time.monotonic_ns()>=binding["deadline_monotonic_ns"]:
            raise ValueError("E33 admission expired or disabled")
