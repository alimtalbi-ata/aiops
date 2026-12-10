"""Private E33 named approval adapter. No public endpoint or Worker capability.

Deployment owns the live plan loader and authenticated permission reader.
A referral or model verdict is never an approval. Original monotonic
deadline is not renewed; a restart requires a new qualified episode.
"""
from contextlib import closing
from copy import deepcopy
import json
import time
from policy.lab_autonomy import digest,matches
from hitl_demo import DurableApprovalGate

PERMISSION="e33:decide"
CLASSIFICATION="N8N_E33_NAMED_LAB_DECISION_ONLY"

class N8nNamedApproval:
    def __init__(self,gate,load_plan,read_actor):
        if type(gate) is not DurableApprovalGate or gate.require_named is not True:
            raise ValueError("named durable gate required")
        if not callable(load_plan) or not callable(read_actor):
            raise ValueError("deployment readers required")
        self.gate=gate
        self._load=load_plan
        self._actor=read_actor

    def _plan(self,review_id):
        p=deepcopy(self._load(review_id))
        if (not matches(review_id,r"N8N-[a-f0-9]{32}")
            or p["classification"]!="N8N_ENTERPRISE_PROXY_PRIVATE_PREFLIGHT_ONLY"
            or p["profile"]!="ENTERPRISE_DISPOSABLE_PROXY_LAB_V1"
            or review_id!="N8N-"+digest([p["run_id"],p["review_record_sha256"]])[:32]
            or p["action_authorized"] is not False or p["production_authorized"] is not False
            or p["operational_decision"]!="DENY"
            or type(p["deadline_monotonic_ns"]) is not int
            or not 0<p["deadline_monotonic_ns"]-time.monotonic_ns()<=60*10**9):
            raise ValueError("unverified live E33 plan")
        return p

    def _current_actor(self):
        # The reader must authenticate and authorize the named session for
        # this permission, not merely decode caller-provided identity.
        return self.gate._named_actor(self._actor(PERMISSION))

    def decide(self,review_id,expected_plan_sha256,approved):
        """Private authenticated decision, bound to the exact displayed plan."""
        if type(approved) is not bool:raise ValueError("explicit decision required")
        actor=self._current_actor()
        plan=self._plan(review_id)
        if digest(plan)!=expected_plan_sha256:raise ValueError("displayed plan changed")
        record={"classification":CLASSIFICATION,"review_id":review_id,
                "run_id":plan["run_id"],"plan_sha256":expected_plan_sha256,
                "named_actor":actor,"permission":PERMISSION,
                "decision":"APPROVED_LAB_ONLY" if approved else "DENY",
                "deadline_monotonic_ns":plan["deadline_monotonic_ns"],
                "production_authorized":False,"operational_decision":"DENY"}
        sha=digest(record)
        with closing(self.gate.clock.connect()) as db,db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("""CREATE TABLE IF NOT EXISTS hitl_n8n_named_decisions(
                review_id TEXT PRIMARY KEY,run_id TEXT NOT NULL UNIQUE,
                payload TEXT NOT NULL,payload_hash TEXT NOT NULL)""")
            if self._current_actor()!=actor or time.monotonic_ns()>=record["deadline_monotonic_ns"]:
                raise ValueError("actor changed or deadline expired")
            db.execute("INSERT INTO hitl_n8n_named_decisions VALUES(?,?,?,?)",
                       (review_id,plan["run_id"],json.dumps(record,sort_keys=True),sha))
        return {"record":record,"receipt_sha256":sha}

    def read_authorization(self,review_id):
        """Reader for N8nEnterpriseAdmissionJournal; reread live plan and actor."""
        plan=self._plan(review_id)
        with closing(self.gate.clock.connect()) as db:
            db.execute("PRAGMA query_only=ON")
            row=db.execute("SELECT run_id,payload,payload_hash FROM hitl_n8n_named_decisions WHERE review_id=?",
                           (review_id,)).fetchone()
        if row is None:raise ValueError("no named E33 decision")
        record=json.loads(row[1])
        if (digest(record)!=row[2] or record["classification"]!=CLASSIFICATION
            or record["review_id"]!=review_id or row[0]!=record["run_id"] or row[0]!=plan["run_id"]
            or record["plan_sha256"]!=digest(plan) or record["permission"]!=PERMISSION
            or record["decision"]!="APPROVED_LAB_ONLY"
            or record["deadline_monotonic_ns"]!=plan["deadline_monotonic_ns"]
            or record["production_authorized"] is not False or record["operational_decision"]!="DENY"
            or record["named_actor"]!=self._current_actor()
            or time.monotonic_ns()>=plan["deadline_monotonic_ns"]):
            raise ValueError("invalid or revoked E33 decision")
        result={"classification":"VERIFIED_N8N_LAB_AUTHORIZATION_ONLY",
                "review_id":review_id,"run_id":plan["run_id"],"plan_sha256":digest(plan),
                "decision":"APPROVED_LAB_ONLY","production_authorized":False}
        return dict(result,authorization_sha256=digest(result))
