"""Private adapter of the existing single-use Policy journal.

No registered Worker activity is installed here. Consumption is
NOT_EXECUTED and is never a recovery receipt. The live owner is not serializable.
"""
from copy import deepcopy
import time
from policy.lab_admission_journal import AdmissionJournal
from policy.lab_autonomy import digest
from ai_invocation_ledger import InvocationLedger
from enterprise_proxy_preaction import EnterprisePreactionOwner
from enterprise_proxy_guarded_publication import GuardedEnterpriseProxyPublisher
from enterprise_proxy_policy_preflight import prepare,PROFILE
from lab_enterprise_component_proxies import require


class EnterpriseProxyAdmissionJournal(AdmissionJournal):
    def __init__(self,connect,*,ledger,owner,receipt,review_id,run_id,read_context,publication_guard,enabled):
        require(type(owner) is EnterprisePreactionOwner and type(ledger) is InvocationLedger
                and type(publication_guard) is GuardedEnterpriseProxyPublisher and callable(read_context)
                and callable(connect) and callable(enabled),"private deployment boundary")
        self._ledger=ledger
        self._owner=owner
        self._receipt=deepcopy(receipt)
        self._review_id=review_id
        self._run_id=run_id
        self._read_context=read_context
        self._guard=publication_guard
        self._live_completion=None
        super().__init__(connect,self._prepare,enabled)

    def _prepare(self,review_id):
        require(review_id==self._review_id,"foreign review")
        return prepare(self._ledger,self._owner,self._receipt,review_id,self._run_id,
                       self._read_context,publication_guard=self._guard,enabled=self._enabled())

    def _eligible(self,review_id):
        a=self._prepare(review_id)
        return {"review_id":review_id,"run_id":a["run_id"],"incident_id":a["incident_id"],
                "workflow_id":a["run_id"],"plan_sha256":digest(a),"context_sha256":a["binding_sha256"],
                "review_receipt_sha256":a["receipt_sha256"],"observation_sha256":a["observation_sha256"],
                "owner_id":a["owner_id"],"deadline_monotonic_ns":a["deadline_monotonic_ns"],
                "lab_action":a["lab_action"],"rule":PROFILE,"profile":PROFILE,
                "incident_type":a["incident_type"],"max_attempts":1}

    def _check_commit_boundary(self,binding):
        require(self._enabled() is True and binding["profile"]==PROFILE,"admission disabled")
        # A writer may have waited on the database lock. Recheck the
        # independent witness and exact original live deadline under that lock.
        fresh=self._eligible(binding["review_id"])
        require(fresh==binding and self._enabled() is True
                and time.monotonic_ns()<binding["deadline_monotonic_ns"],"expired or changed admission")


    def execute_fixture_once(self,args,*,execution_enabled):
        """Private local adapter. Consume before effect; never retry an uncertain effect."""
        from contextlib import closing
        from datetime import datetime,timezone
        import json
        from worker.v3_autonomous_contract import validate_enterprise_proxy_consumption,FIELDS
        from lab_enterprise_component_proxies import EnterpriseProxy
        args=deepcopy(args)
        require(callable(execution_enabled) and execution_enabled() is True and self._enabled() is True,
                "execution disabled")
        require(type(args) is dict and set(args)==FIELDS and args["review_id"]==self._review_id,
                "foreign execution arguments")
        previous=self.read(args["admission_id"])
        require(previous["consumed_at"] is None and previous["admission_sha256"]==args["admission_sha256"]
                and previous["record"]["binding"]["plan_sha256"]==args["plan_sha256"]
                and previous["record"]["binding"]["run_id"]==self._run_id,"foreign admission")
        prepared=self._prepare(self._review_id)
        core,_=self._read_context(self._run_id)
        run=deepcopy(core["run"])
        require(core["production_authorized"] is False and run["run_id"]==self._run_id
                and run["incident_id"]==prepared["incident_id"],"foreign Core run")
        require(execution_enabled() is True,"execution disabled")
        used=self.consume(args["admission_id"],args["admission_sha256"],self._run_id)
        owner=self._owner
        with owner._lock:
            validate_enterprise_proxy_consumption(run,args,used,prepared)
            current,_=self._read_context(self._run_id)
            require(current["production_authorized"] is False and current["run"]==run,"Core run changed")
            require(self._prepare(self._review_id)==prepared,"prepared scope changed")
            live=owner.read_for_review(self._receipt)
            deadline=owner.admission_deadline(self._receipt)
            require(type(owner._target) is EnterpriseProxy and live["target_id"]==prepared["target_id"]
                    and live["owner_id"]==prepared["owner_id"]
                    and live["observation_sha256"]==prepared["observation_sha256"]
                    and deadline==prepared["deadline_monotonic_ns"]
                    and execution_enabled() is True and self._enabled() is True
                    and time.monotonic_ns()<deadline,"expired or changed fixture")
            owner._target.restore(target_id=prepared["target_id"])
            completed_ns=time.monotonic_ns()
            require(owner._target.state=="RESTORED","fixture action incomplete")
            receipt={**args,"classification":"SYNTHETIC_ENTERPRISE_PROXY_LOCAL_ACTION",
                     "status":"FIXTURE_ACTION_COMPLETED","binding":used["binding"],
                     "policy_readback_sha256":digest(used),"consumed_at":used["consumed_at"],
                     "completed_at":datetime.now(timezone.utc).isoformat(),
                     "worker_action_verified":False,"learn_eligible":False,
                     "production_authorized":False,"executed_on_host":False,"operational_decision":"DENY"}
            with closing(self._connect()) as db,db:
                db.execute("BEGIN IMMEDIATE")
                state=self._read(db,args["admission_id"])
                require(state["consumed_at"]==used["consumed_at"]
                        and state["admission_sha256"]==args["admission_sha256"]
                        and state["record"]["binding"]==used["binding"],"consumption changed")
                db.execute("CREATE TABLE IF NOT EXISTS enterprise_proxy_actions (admission_id TEXT PRIMARY KEY,payload TEXT NOT NULL,payload_hash TEXT NOT NULL)")
                db.execute("INSERT INTO enterprise_proxy_actions VALUES(?,?,?)",
                    (args["admission_id"],json.dumps(receipt,sort_keys=True,separators=(",",":")),digest(receipt)))
            require(self.read_fixture_action(args["admission_id"])==receipt,"action persistence failed")
            self._live_completion=(args["admission_id"],digest(receipt),completed_ns)
            return receipt

    def read_fixture_action(self,admission_id):
        """Historical completion only; never consume, restore or infer."""
        from contextlib import closing
        from worker.v3_autonomous_contract import match
        import json
        require(match(admission_id,r"LAB-[a-f0-9]{32}"),"invalid admission")
        with closing(self._connect()) as db:
            db.execute("PRAGMA query_only=ON")
            require(db.execute("SELECT 1 FROM sqlite_master WHERE name='enterprise_proxy_actions' AND type='table'").fetchone() is not None,"no completed action")
            row=db.execute("SELECT payload,payload_hash FROM enterprise_proxy_actions WHERE admission_id=?",(admission_id,)).fetchone()
            require(row is not None,"no completed action")
            state=self._read(db,admission_id)
        receipt=json.loads(row[0]);binding=state["record"]["binding"]
        require(digest(receipt)==row[1] and receipt["admission_id"]==admission_id
                and receipt["review_id"]==self._review_id and receipt["binding"]==binding
                and binding["run_id"]==self._run_id and state["consumed_at"] is not None
                and receipt["consumed_at"]==state["consumed_at"]
                and receipt["admission_sha256"]==state["admission_sha256"]
                and receipt["plan_sha256"]==binding["plan_sha256"]
                and receipt["classification"]=="SYNTHETIC_ENTERPRISE_PROXY_LOCAL_ACTION"
                and receipt["status"]=="FIXTURE_ACTION_COMPLETED"
                and all(receipt[k] is False for k in ("worker_action_verified","learn_eligible","production_authorized","executed_on_host"))
                and receipt["operational_decision"]=="DENY","corrupt action receipt")
        consumed={"classification":"LAB_POLICY_ADMISSION_CONSUMED","admission_id":admission_id,
                  "admission_sha256":state["admission_sha256"],"binding":binding,"consumed_at":state["consumed_at"],
                  "execution_status":"NOT_EXECUTED","production_authorized":False,"operational_decision":"DENY","executed_on_host":False}
        require(receipt["policy_readback_sha256"]==digest(consumed),"consumption digest")
        return receipt
