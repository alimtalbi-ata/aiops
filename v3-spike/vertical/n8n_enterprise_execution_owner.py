"""Private E33 LAB execution boundary. No HTTP or Temporal registration.

Use the actual Policy journal, the named authorization reader and the
original in-process measured proxy. Only fixed disposable proxy effects.
A durable reservation precedes mutation; ambiguous attempts never retry.
"""
from contextlib import closing
from copy import deepcopy
from datetime import datetime,timezone
import json
import time
from policy.lab_admission_journal import N8nEnterpriseAdmissionJournal
from n8n_hitl_authorization import N8nNamedApproval
from enterprise_proxy_preaction import EnterprisePreactionOwner
from n8n_measured_handoff import read_admission
from enterprise_proxy_policy_preflight import prepare_n8n
from worker.v3_autonomous_contract import validate_n8n_enterprise_consumption
from lab_enterprise_component_proxies import digest,require,count,N

class N8nExecutionOwner:
    def __init__(self,*,owner,receipt,ledger,guard,run_id,core_port,token,
                 evidence_port,policy,approval,connect_attempts,enabled):
        require(type(owner) is EnterprisePreactionOwner
                and type(policy) is N8nEnterpriseAdmissionJournal
                and type(approval) is N8nNamedApproval
                and callable(connect_attempts) and callable(enabled),
                "private deployment-owned E33 dependencies required")
        self.owner=owner
        self.receipt=deepcopy(receipt)
        self.ledger,self.guard=ledger,guard
        self.run_id,self.core_port,self.token,self.evidence_port=run_id,core_port,token,evidence_port
        self.policy,self.approval=policy,approval
        self.connect,self.enabled=connect_attempts,enabled
        self._completion=None
        with closing(self.connect()) as db,db:
            db.execute("""CREATE TABLE IF NOT EXISTS n8n_e33_action_attempts(
                admission_id TEXT PRIMARY KEY, run_id TEXT NOT NULL UNIQUE,
                target_id TEXT NOT NULL UNIQUE, state TEXT NOT NULL,
                payload TEXT NOT NULL, payload_hash TEXT NOT NULL)""")

    def _run(self):
        run=read_admission(self.core_port,self.token,self.run_id)
        require(getattr(self.owner,"_n8n_admission_sha256",None)==digest(run),"foreign owner Run")
        return run

    def preflight(self,review_id):
        require(self.enabled() is True,"E33 owner disabled")
        self._run()
        p=prepare_n8n(self.ledger,self.owner,self.receipt,self.run_id,self.core_port,
                      self.token,self.evidence_port,publication_guard=self.guard,enabled=True)
        require(review_id=="N8N-"+digest([self.run_id,p["review_record_sha256"]])[:32],
                "foreign review")
        return p

    def execute(self,args,*,workflow_id):
        """One local fixture effect after actual journal consumption, not a Worker verdict."""
        require(self.enabled() is True and workflow_id==self.run_id
                and type(args) is dict and set(args)=={
                    "admission_id","admission_sha256","review_id","plan_sha256"},
                "disabled owner or foreign workflow")
        args=deepcopy(args)
        with self.owner._lock:
            run=self._run()
            p=self.preflight(args["review_id"])
            auth=self.approval.read_authorization(args["review_id"])
            require(digest(p)==args["plan_sha256"],"foreign plan")
            state=self.policy.read(args["admission_id"])
            require(state["consumed_at"] is None
                    and state["admission_sha256"]==args["admission_sha256"]
                    and state["record"]["binding"]["plan_sha256"]==args["plan_sha256"]
                    and state["record"]["binding"]["run_id"]==self.run_id,
                    "foreign or unavailable Policy admission")
            reservation={"args":args,"run_id":self.run_id,"target_id":p["target_id"],
                         "plan_sha256":digest(p),"state":"RESERVED_NO_EXECUTION"}
            with closing(self.connect()) as db,db:
                db.execute("BEGIN IMMEDIATE")
                db.execute("INSERT INTO n8n_e33_action_attempts VALUES(?,?,?,?,?,?)",
                    (args["admission_id"],self.run_id,p["target_id"],"RESERVED",
                     json.dumps(reservation,sort_keys=True),digest(reservation)))
            used=self.policy.consume(args["admission_id"],args["admission_sha256"],workflow_id)
            validate_n8n_enterprise_consumption(run,args,used,p,auth)
            readback=self.policy.read(args["admission_id"])
            require(readback["admission_sha256"]==args["admission_sha256"]
                    and readback["consumed_at"]==used["consumed_at"]
                    and readback["record"]["binding"]==used["binding"],"Policy consumption not persisted")
            require(self._run()==run and self.preflight(args["review_id"])==p
                    and self.approval.read_authorization(args["review_id"])==auth,
                    "live plan or approval changed")
            live=self.owner.read_for_review(self.receipt)
            deadline=self.owner.admission_deadline(self.receipt)
            require(live["target_id"]==p["target_id"] and live["owner_id"]==p["owner_id"]
                    and live["observation_sha256"]==p["observation_sha256"]
                    and deadline==p["deadline_monotonic_ns"]
                    and self.enabled() is True and time.monotonic_ns()<deadline,
                    "target changed or deadline expired")
            count(live["fresh_probe"],"UNAVAILABLE")
            require(self.approval.read_authorization(args["review_id"]) == auth,
                    "named LAB approval changed before physical effect")
            require(self.enabled() is True and time.monotonic_ns() < deadline,
                    "owner disabled or deadline expired before physical effect")
            consumed_at = datetime.fromisoformat(used["consumed_at"])
            effect_invoked_at = datetime.now(timezone.utc)
            require(consumed_at.utcoffset() is not None and consumed_at < effect_invoked_at,
                    "Policy consumption must precede physical effect")
            require(time.monotonic_ns() < deadline, "deadline expired at physical effect boundary")
            self.owner._target.restore(target_id=p["target_id"])
            require(self.owner._target.state=="RESTORED","incomplete local effect")
            result={"classification":"N8N_E33_LOCAL_FIXTURE_ACTION_ONLY",
                    "status":"FIXTURE_ACTION_COMPLETED","args":args,
                    "binding":used["binding"],"policy_readback_sha256":digest(used),
                    "effect_invoked_at":effect_invoked_at.isoformat(),
                    "completed_at":datetime.now(timezone.utc).isoformat(),
                    "worker_action_verified":False,"learn_eligible":False,
                    "production_authorized":False,"executed_on_host":False,
                    "operational_decision":"DENY"}
            with closing(self.connect()) as db,db:
                db.execute("BEGIN IMMEDIATE")
                require(db.execute("""UPDATE n8n_e33_action_attempts
                    SET state='COMPLETED',payload=?,payload_hash=?
                    WHERE admission_id=? AND state='RESERVED' AND payload_hash=?""",
                    (json.dumps(result,sort_keys=True),digest(result),
                     args["admission_id"],digest(reservation))).rowcount==1,
                     "action completion conflict")
            self._completion=(args["admission_id"],digest(result),time.monotonic_ns())
            return deepcopy(result)

    def verify_local(self,admission_id):
        """New physical readback, not a canonical Worker/Verify or Learn receipt."""
        with self.owner._lock:
            require(self.enabled() is True and self._completion is not None
                    and self._completion[0]==admission_id,"live completion witness required")
            _,sha,completed_ns=self._completion
            require(0<=time.monotonic_ns()-completed_ns<60*10**9,"verification expired")
            with closing(self.connect()) as db:
                db.execute("PRAGMA query_only=ON")
                row=db.execute("SELECT run_id,target_id,state,payload,payload_hash FROM n8n_e33_action_attempts WHERE admission_id=?",
                               (admission_id,)).fetchone()
            require(row is not None and row[2]=="COMPLETED" and row[4]==sha,"completion not persisted")
            result=json.loads(row[3])
            require(digest(result)==sha and row[0]==self.run_id
                    and row[1]==self.owner._target_id and self.owner._target.state=="RESTORED",
                    "foreign completion")
            self._run()
            probe=self.owner._target.probe()
            successes=count(probe)
            require(time.monotonic_ns()-completed_ns<60*10**9,"verification expired")
            return {"classification":"N8N_E33_LOCAL_PHYSICAL_READBACK_ONLY",
                    "run_id":self.run_id,"target_id":row[1],"admission_id":admission_id,
                    "action_sha256":sha,"probe":probe,"successes":successes,
                    "state":"RECOVERED" if successes==N else "NOT_RECOVERED",
                    "canonical_verify":False,"worker_action_verified":False,
                    "learn_eligible":False,"production_authorized":False,
                    "operational_decision":"DENY"}
