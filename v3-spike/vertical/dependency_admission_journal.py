"""Private E32 journal adapter: fixed LAB target only, no execution route."""
from copy import deepcopy
import time
from policy.lab_admission_journal import AdmissionJournal
from policy.lab_autonomy import matches, digest
from dependency_policy_preflight import prepare_admission_input
from dependency_component_archive import require

PROFILE="E32_DISPOSABLE_DEPENDENCY_LAB_V1"
SCOPES={
    "CACHE_CONNECTION_FAILURE":("RESTORE_LAB_CACHE_PROXY","NODE-CI-ENT-CACHE-PAY"),
    "BROKER_CONSUMER_FAILURE":("RESUME_LAB_BROKER_PROXY","NODE-CI-ENT-QUEUE-CRM"),
}


class DependencyAdmissionJournal(AdmissionJournal):
    """Reuse durable uniqueness and atomic consume; owner cannot be rebuilt from DB.

    No endpoint or Worker binding is installed. The owner and guarded publication
    are supplied by the deployment, not by an external request. The consumed
    record is NOT_EXECUTED and is not evidence of recovery.
    """
    def __init__(self,connect,*,ledger,owner,receipt,review_id,run_id,read_context,
                 publication_guard,enabled):
        from dependency_preaction import PreactionOwner
        from dependency_guarded_publication import GuardedReviewPublisher
        require(type(owner) is PreactionOwner and type(publication_guard) is GuardedReviewPublisher,
                "deployment owner and guard required")
        require(callable(enabled) and callable(read_context),"private deployment callbacks required")
        self._owner=owner
        self._receipt=deepcopy(receipt)
        self._review_id=review_id
        self._run_id=run_id
        self._read_context=read_context
        self._guard=publication_guard
        self._ledger=ledger
        super().__init__(connect,self._prepare,enabled)

    def _prepare(self,review_id):
        require(review_id==self._review_id,"foreign review")
        return prepare_admission_input(self._ledger,self._owner,self._receipt,review_id,
                                       self._run_id,self._read_context,
                                       publication_guard=self._guard,enabled=self._enabled())

    def _eligible(self,review_id):
        a=self._prepare(review_id)
        o=self._receipt["observation"]
        kind=o["incident_type"]
        action,resource=SCOPES[kind]
        require(o["resource"]==resource and a["target_id"]==o["target_id"],
                "foreign dependency scope")
        require(a["classification"]=="E32_PRIVATE_ADMISSION_INPUT_ONLY"
                and a["review_id"]==review_id and a["run_id"]==self._run_id
                and a["max_attempts"]==0 and a["action_authorized"] is False
                and a["production_authorized"] is False and a["operational_decision"]=="DENY",
                "invalid preparation")
        require(all(matches(a[k],r"[a-f0-9]{64}") for k in
                    ("binding_sha256","receipt_sha256","observation_sha256")),
                "invalid immutable hashes")
        binding={"review_id":review_id,"run_id":a["run_id"],"incident_id":a["incident_id"],
                 "workflow_id":a["run_id"],"plan_sha256":digest(a),
                 "context_sha256":a["binding_sha256"],"review_receipt_sha256":a["receipt_sha256"],
                 "observation_sha256":a["observation_sha256"],"deadline_monotonic_ns":a["deadline_monotonic_ns"],
                 "lab_action":{"action":action,"resource":resource,"target_id":a["target_id"]},
                 "rule":PROFILE,"profile":PROFILE,"incident_type":kind,"max_attempts":1}
        return binding

    def _check_commit_boundary(self,binding):
        deadline=self._owner.admission_deadline(self._receipt)
        require(self._enabled() is True and binding["profile"]==PROFILE
                and type(binding["deadline_monotonic_ns"]) is int
                and deadline==binding["deadline_monotonic_ns"]
                and time.monotonic_ns()<deadline,"expired or disabled dependency admission")
        # The database write lock may have waited since preflight. Observe the
        # physical fault again inside the transaction, not just its state flag.
        live=self._owner.read_for_review(self._receipt)
        require(live["target_id"]==binding["lab_action"]["target_id"]
                and live["observation_sha256"]==binding["observation_sha256"]
                and self._owner.admission_deadline(self._receipt)==deadline
                and self._enabled() is True
                and time.monotonic_ns()<deadline,"dependency changed at write boundary")


    def execute_fixture_once(self,args,*,execution_enabled):
        """Private LAB adapter candidate, not a registered Worker activity.

        Deployment code supplies a second opt-in. The journal consumes once
        before the effect; an interruption after consumption is terminal, even
        if no completion receipt exists. No recovery verdict or Learn here.
        """
        from contextlib import closing
        from datetime import datetime,timezone
        import json
        from worker.v3_autonomous_contract import validate_dependency_consumption
        require(callable(execution_enabled) and execution_enabled() is True
                and self._enabled() is True,"fixture execution disabled")
        require(type(args) is dict and set(args)=={
            "admission_id","admission_sha256","review_id","plan_sha256"}
            and args["review_id"]==self._review_id,"foreign action arguments")
        previous=self.read(args["admission_id"])
        require(previous["consumed_at"] is None
                and previous["admission_sha256"]==args["admission_sha256"]
                and previous["record"]["binding"]["plan_sha256"]==args["plan_sha256"]
                and previous["record"]["binding"]["run_id"]==self._run_id,"foreign admission")
        prepared=self._prepare(self._review_id)
        core,_=self._read_context(self._run_id)
        run=deepcopy(core["run"])
        require(core["production_authorized"] is False
                and run.get("mode")=="DEMO" and run.get("scenario_id")=="CI-INGEST"
                and run.get("status")=="CREATED" and run.get("run_id")==self._run_id
                and run.get("incident_id")==prepared["incident_id"],"foreign Core run")
        require(execution_enabled() is True and self._enabled() is True,"fixture execution disabled")
        # No owner lock across the journal write: the transaction's fresh probe
        # takes that lock itself. A duplicate consumer can never reach the effect.
        used=self.consume(args["admission_id"],args["admission_sha256"],self._run_id)
        owner=self._owner
        with owner._lock:
            kind=self._receipt["observation"]["incident_type"]
            validate_dependency_consumption(run,args,used,prepared,kind)
            require(self._prepare(self._review_id)==prepared,"prepared scope changed")
            current,_=self._read_context(self._run_id)
            require(current["production_authorized"] is False and current["run"]==run,"Core run changed")
            live=owner.read_for_review(self._receipt)
            deadline=owner.admission_deadline(self._receipt)
            require(live["target_id"]==prepared["target_id"]
                    and live["observation_sha256"]==prepared["observation_sha256"]
                    and deadline==prepared["deadline_monotonic_ns"]
                    and execution_enabled() is True and self._enabled() is True
                    and time.monotonic_ns()<deadline,"expired or changed fixture")
            owner._target.restore(target_id=prepared["target_id"])
            require(owner._target.attempts==1 and owner._target.state=="RESTORED","fixture action incomplete")
            receipt={**args,"classification":"SYNTHETIC_E32_LOCAL_FIXTURE_ACTION",
                     "status":"FIXTURE_ACTION_COMPLETED","binding":used["binding"],
                     "policy_readback_sha256":digest(used),"consumed_at":used["consumed_at"],
                     "completed_at":datetime.now(timezone.utc).isoformat(),
                     "worker_action_verified":False,"learn_eligible":False,
                     "production_authorized":False,"executed_on_host":False,"operational_decision":"DENY"}
            with closing(self._connect()) as db,db:
                db.execute("BEGIN IMMEDIATE")
                db.execute("CREATE TABLE IF NOT EXISTS dependency_fixture_actions (admission_id TEXT PRIMARY KEY, payload TEXT NOT NULL, payload_hash TEXT NOT NULL)")
                db.execute("INSERT INTO dependency_fixture_actions VALUES(?,?,?)",
                    (args["admission_id"],json.dumps(receipt,sort_keys=True,separators=(",",":")),digest(receipt)))
            with closing(self._connect()) as db:
                row=db.execute("SELECT payload,payload_hash FROM dependency_fixture_actions WHERE admission_id=?",
                    (args["admission_id"],)).fetchone()
                require(row is not None and json.loads(row[0])==receipt and row[1]==digest(receipt),
                        "fixture receipt persistence failed")
            return receipt


    def read_fixture_action(self,admission_id):
        """Read a persisted local completion only; never consume or restore."""
        from contextlib import closing
        import json
        require(matches(admission_id,r"LAB-[a-f0-9]{32}"),"invalid admission identifier")
        with closing(self._connect()) as db:
            exists=db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='dependency_fixture_actions'").fetchone()
            require(exists is not None,"no completed dependency action")
            row=db.execute("SELECT payload,payload_hash FROM dependency_fixture_actions WHERE admission_id=?",
                           (admission_id,)).fetchone()
        require(row is not None,"no completed dependency action")
        payload=json.loads(row[0])
        require(type(payload) is dict and payload.get("admission_id")==admission_id
                and payload.get("review_id")==self._review_id and digest(payload)==row[1],
                "corrupt or foreign fixture receipt")
        return payload
