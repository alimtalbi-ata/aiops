"""Native Temporal + actual local HTTP proxy, Policy and HITL SQLite.
Core admission and diagnostic preflight are explicit controlled fixtures.
No real model inference, operator identity, production or canonical Verify.
"""
import asyncio
from contextlib import closing
from copy import deepcopy
from datetime import timedelta
from pathlib import Path
import json
import sqlite3
import tempfile
from unittest.mock import patch

from temporalio.testing import WorkflowEnvironment
from temporalio.worker import Worker
from temporalio.common import WorkflowIDReusePolicy, WorkflowIDConflictPolicy, RetryPolicy
from core.v3_n8n_admission import project_admission
from enterprise_clock import EnterpriseClock
from hitl_demo import DurableApprovalGate
from n8n_hitl_authorization import N8nNamedApproval
from n8n_measured_handoff import open_owned_proxy
from n8n_enterprise_execution_owner import N8nExecutionOwner
from n8n_e33_temporal import E33PrivateFixtureWorkflow, bound_activities, task_queue
from policy.lab_admission_journal import N8nEnterpriseAdmissionJournal
from lab_enterprise_component_proxies import count, digest, require

async def main():
    rid="RUN-"+"A"*16
    family="VCENTER_API_DOWN"
    ext="N8N-LAB-"+family+"-PHYSICAL1"
    admission=project_admission(rid,(rid,"INC-"+ext,"DEMO","N8N-SYNTHETIC-INTAKE",
        "CREATED",1,True,"n8n-lab","P3",ext,
        {"tenant":"synthetic-demo","family":family,"event_id":"PHYSICAL1"},0,0,0))
    def read(port,token,run):
        require(run==rid,"foreign fixture run")
        return deepcopy(admission)
    async with await asyncio.wait_for(WorkflowEnvironment.start_time_skipping(),timeout=45) as env:
        with tempfile.TemporaryDirectory() as tmp, patch("n8n_measured_handoff.read_admission",side_effect=read), patch("n8n_enterprise_execution_owner.read_admission",side_effect=read):
            clock=EnterpriseClock(Path(tmp))
            gate=DurableApprovalGate(clock,require_named=True)
            with open_owned_proxy(18110,"fixture",rid) as (owner,receipt,_):
                o=receipt["observation"]
                plan={"classification":"N8N_ENTERPRISE_PROXY_PRIVATE_PREFLIGHT_ONLY",
                    "profile":"ENTERPRISE_DISPOSABLE_PROXY_LAB_V1","run_id":rid,
                    "incident_id":admission["incident_id"],"target_id":o["target_id"],
                    "owner_id":o["owner_id"],"incident_type":family,
                    "lab_action":{"action":"RESTORE_LAB_HTTP_MANAGEMENT_PROXY",
                                  "resource":o["resource"],"target_id":o["target_id"]},
                    "review_record_sha256":"1"*64,"evidence_record_sha256":"2"*64,
                    "binding_sha256":"3"*64,"observation_sha256":receipt["observation_sha256"],
                    "deadline_monotonic_ns":owner.admission_deadline(receipt),
                    "max_attempts":0,"action_authorized":False,"production_authorized":False,
                    "operational_decision":"DENY"}
                review="N8N-"+digest([rid,plan["review_record_sha256"]])[:32]
                def load(candidate):
                    require(candidate==review,"foreign fixture review")
                    owner.read_for_review(receipt)
                    return deepcopy(plan)
                def actor(permission):
                    require(permission=="e33:decide","foreign fixture permission")
                    return {"issuer":"test-only","audience":"test-only","subject":"fixture-operator","tenant":"synthetic-demo"}
                approval=N8nNamedApproval(gate,load,actor)
                approval.decide(review,digest(plan),True)
                policy=N8nEnterpriseAdmissionJournal(lambda:sqlite3.connect(Path(tmp)/"policy.db"),load,lambda:True,approval.read_authorization)
                issued=policy.issue(review)
                args={**issued,"review_id":review,"plan_sha256":digest(plan)}
                def preflight(*a,**kw):
                    return load(review)
                with patch("n8n_enterprise_execution_owner.prepare_n8n",side_effect=preflight):
                    execution=N8nExecutionOwner(owner=owner,receipt=receipt,ledger=None,guard=None,
                        run_id=rid,core_port=18110,token="fixture",evidence_port=18112,
                        policy=policy,approval=approval,connect_attempts=lambda:sqlite3.connect(Path(tmp)/"attempts.db"),enabled=lambda:True)
                    async with Worker(env.client,task_queue=task_queue(rid),
                        workflows=[E33PrivateFixtureWorkflow],activities=bound_activities(execution,enabled=True)):
                        handle=await env.client.start_workflow(E33PrivateFixtureWorkflow.run,args,id=rid,
                            task_queue=task_queue(rid),execution_timeout=timedelta(seconds=30),
                            retry_policy=RetryPolicy(maximum_attempts=1),
                            id_reuse_policy=WorkflowIDReusePolicy.REJECT_DUPLICATE,
                            id_conflict_policy=WorkflowIDConflictPolicy.FAIL)
                        result=await asyncio.wait_for(handle.result(),timeout=35)
                        history=await handle.fetch_history()
                    require(result["readback"]["state"]=="RECOVERED" and result["readback"]["successes"]==5,
                            "physical recovery missing")
                    require(owner._target.state=="RESTORED" and count(owner._target.probe(),"SUCCESS")==5,
                            "independent recovery missing")
                    require(policy.read(args["admission_id"])["consumed_at"] is not None,"admission not consumed")
                    with closing(execution.connect()) as db:
                        require(db.execute("SELECT state FROM n8n_e33_action_attempts").fetchall()==[("COMPLETED",)],"unexpected attempt journal")
                        persisted=db.execute("SELECT payload_hash FROM n8n_e33_action_attempts WHERE admission_id=? AND run_id=? AND target_id=?",(args["admission_id"],rid,o["target_id"])).fetchone()
                    require(persisted is not None,"missing independent action hash")
                    from e33_verify_measurement import bind
                    proof=bind(result,run_id=rid,target_id=o["target_id"],temporal_run_id=history.run_id,persisted_action_sha256=persisted[0])
                    require(proof["measured_verdict"]=="RECOVERED" and proof["measured_successes"]==5,"Verify input mismatch")
                    scheduled=[e.activity_task_scheduled_event_attributes.activity_type.name for e in history.events
                               if e.HasField("activity_task_scheduled_event_attributes")]
                    from n8n_e33_temporal import ACTION,VERIFY
                    require(scheduled==[ACTION,VERIFY],"unexpected activity history")
                    print(json.dumps({"scope":"REAL_TEMPORAL_REAL_LOCAL_PROXY_CONTROLLED_PREFLIGHT_AND_ACTOR",
                        "baseline_successes":count(o["baseline"]),"fault_successes":count(o["incident"]),
                        "after_successes":result["readback"]["successes"],"run_id":rid,
                        "temporal_run_id":handle.first_execution_run_id,
                        "activities":scheduled,"verify_input":proof,"policy_consumed":True,"attempts":1,
                        "canonical_verify":False,"production_authorized":False,"result":"PASS"},sort_keys=True))

if __name__=="__main__":
    asyncio.run(main())
