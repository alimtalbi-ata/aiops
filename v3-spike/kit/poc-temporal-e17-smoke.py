"""Disposable rootless CI proof of a real Temporal E17 action and independent Verify.

No product endpoint. The dedicated SDK worker owns the loopback target and
HITL gate in the same process, on a random task queue. The only activity is
a fixed reset, not a generic command. Real Core/Twin/Evidence/Policy are
read through the existing lab adapters. CI supplies the synthetic approval.
A lost activity result is a failed/unknown run, never an automatic retry.
"""
import asyncio
import http.client
from datetime import timedelta
import json
import os
from pathlib import Path
import re
import runpy
import statistics
import sys
import threading
import time
import uuid

from temporalio import activity
from temporalio.api.enums.v1 import EventType
from temporalio.client import Client
from temporalio.common import WorkflowIDReusePolicy
from temporalio.exceptions import WorkflowAlreadyStartedError
from temporalio.worker import Worker
from poc_temporal_e17_workflow import E17LabRecoveryWorkflow

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"vertical"))
from core_ingest import create_and_persist
from enterprise_clock import EnterpriseClock
from hitl_demo import DurableApprovalGate
from lab_context import dynamic_context
from recovery_verify import digest,verify_recovery

fixture=runpy.run_path(str(Path(__file__).with_name("poc-multiasset-observed.py")))
measure,now=fixture["measure"],fixture["now"]
resource,asset,application,*_=fixture["CONFIGS"][0]


def endpoint(value):
    if not re.fullmatch(r"127\.0\.0\.1:[0-9]{4,5}",value):
        raise ValueError("CI loopback endpoint required")
    port=int(value.rsplit(":",1)[1])
    if not 1024<=port<=65535 or port in (7770,7777,7790):
        raise ValueError("protected or invalid port")
    return port


async def history_receipt(client,rid):
    handle=client.get_workflow_handle(rid)
    result=await asyncio.wait_for(handle.result(),timeout=60)
    history=await asyncio.wait_for(handle.fetch_history(),timeout=10)
    scheduled=[e for e in history.events if e.event_type==EventType.EVENT_TYPE_ACTIVITY_TASK_SCHEDULED]
    completed=[e for e in history.events if e.event_type==EventType.EVENT_TYPE_ACTIVITY_TASK_COMPLETED]
    assert len(scheduled)==len(completed)==1
    assert scheduled[0].activity_task_scheduled_event_attributes.activity_type.name=="v3_e17_reset_lab_http_delay"
    attrs=completed[0].activity_task_completed_event_attributes
    assert attrs.scheduled_event_id==scheduled[0].event_id
    activity_result=await client.data_converter.decode(attrs.result.payloads)
    assert activity_result==[result], "workflow result differs from recorded activity result"
    assert result["binding"]["workflow_id"]==rid
    assert result["status"]=="SIMULATED" and result["production_authorized"] is False
    return result,len(history.events)


async def observe_pending_hitl(client, scoped, target, request, rid, inc, faulty_delay):
    """Read-only witness before the approval handler may be called."""
    from temporalio.service import RPCError, RPCStatusCode

    if (request.get("decision") != "HUMAN_APPROVAL"
            or request.get("operational_decision") != "DENY"
            or request.get("run_id") != rid
            or request.get("production_authorized") is not False):
        raise ValueError("foreign or non-pending HITL request")
    view = scoped.availability(rid)
    if view != {"run_id": rid, "incident_id": inc, "state": "AVAILABLE",
                "operational_decision": "DENY", "production_authorized": False}:
        raise ValueError("HITL submission exists or journal identity changed")
    try:
        await asyncio.wait_for(client.get_workflow_handle(rid).describe(), timeout=5)
    except RPCError as exc:
        if exc.status != RPCStatusCode.NOT_FOUND:
            raise
    else:
        raise ValueError("HITL workflow exists before approval")
    with target._action_lock:
        if target._state != "DEGRADED" or target.delay != faulty_delay or target._result is not None:
            raise ValueError("pre-approval fixture no longer degraded or has an action result")
    return {"classification": "E17_PREAPPROVAL_LAB_WITNESS",
            "run_id": rid, "incident_id": inc, "decision": "HUMAN_APPROVAL",
            "operational_decision": "DENY", "submission_journal_state": "AVAILABLE",
            "temporal_describe_status": "NOT_FOUND", "fixture_state": "DEGRADED",
            "fixture_action_result_present": False, "production_authorized": False}


async def execute(root,temporal,core,twin,evidence,policy,*,product_submit=None,gate_root=None,guarded=None,post_action_disturbance=False,operator_post=None,operator_browser=False,application_probe=False,autonomous_submit=None,pending_hitl_only=False):
    if autonomous_submit is not None and (not callable(autonomous_submit) or not application_probe
            or operator_browser or operator_post is not None or product_submit is not None or guarded is not None
            or gate_root not in (Path('/audit/autonomous'),Path('/audit/autonomous-2')) or os.getuid()!=1000
            or os.environ.get('GITHUB_ACTIONS')!='true' or os.environ.get('AIOPS_LAB_AUTONOMY_PROFILE')!='E17_DISPOSABLE_LAB_V1'
            or root!=Path('/tmp/aiops-v3-e17-target-ci') or temporal!='temporal:7233'
            or (core,twin,evidence,policy)!=(18110,18111,18112,18113)):
        raise ValueError('dedicated autonomous campaign required')
    if type(application_probe) is not bool or (application_probe and not operator_browser and autonomous_submit is None):
        raise ValueError('application probe requires linked browser campaign')
    if type(operator_browser) is not bool or (operator_browser and operator_post is None):
        raise ValueError('explicit linked browser campaign required')
    if type(pending_hitl_only) is not bool or (pending_hitl_only and (operator_post is None
            or operator_browser or application_probe or post_action_disturbance or autonomous_submit is not None)):
        raise ValueError("pending-only requires the existing scoped HTTP operator")
    # Opt-in only for the existing disposable product campaign. No generic route.
    if operator_post is not None and (not callable(operator_post) or product_submit is None
            or guarded is not None or gate_root is None or os.getuid()!=1000
            or os.environ.get("GITHUB_ACTIONS")!="true"
            or root!=Path("/tmp/aiops-v3-e17-target-ci") or temporal!="temporal:7233"
            or (core,twin,evidence,policy)!=(18110,18111,18112,18113)
            or gate_root not in (Path("/audit/linked-campaign/episode-0"),Path("/audit/linked-campaign/episode-1"))):
        raise ValueError("disposable linked product campaign required")
    # Separate negative experiment only; never use it to qualify collector rearm.
    if type(post_action_disturbance) is not bool:
        raise ValueError("invalid test mode")
    if post_action_disturbance:
        sdk_profile=(product_submit is None and root==Path("/tmp/aiops-v3-rootless-ci")
                     and gate_root==root/"e17-not-recovered")
        product_profile=(product_submit is not None and os.getuid()==1000
                         and os.environ.get("AIOPS_V3_E17_TARGET")=="http://e17-target:816"
                         and root==Path("/tmp/aiops-v3-e17-target-ci")
                         and temporal=="temporal:7233" and (core,twin,evidence,policy)==(18110,18111,18112,18113)
                         and gate_root==Path("/audit/linked-campaign/episode-1"))
        if (guarded is not None or os.environ.get("GITHUB_ACTIONS")!="true" or os.getuid()==0
                or root.resolve()!=root or root.stat().st_uid!=os.getuid()
                or not (sdk_profile or product_profile)):
            raise ValueError("disposable negative experiment only")
    # Optional guarded mode is a server-owned disposable product Worker recipe.
    # The historic unguarded E17 proof retains its exact original behavior.
    if guarded is not None:
        from collector_lab_config import SCOPE as collector_scope
        guard, collector_token, generation = guarded
        assert product_submit is not None and guard['scope'] == collector_scope
        assert guard['restore_permitted']() is True and type(generation) is int and generation >= 0
    token=dict(line.split("=",1) for line in (root/"poc.env").read_text().splitlines())["V3_LAB_TOKEN"]
    isolated=(root if gate_root is None else gate_root)/"temporal-e17"
    isolated.mkdir(mode=0o700,exist_ok=False)
    gate=DurableApprovalGate(EnterpriseClock(isolated))
    def read_context(rid):
        return dynamic_context(core,token,rid,twin,evidence,resource,
                               include_signals=True,multiasset=True)
    identity=uuid.uuid4().hex
    base=dict(resource=resource,source="measured-recovery-ci",tenant="synthetic-demo",
              synthetic=True,severity="critical")
    scope=dict(asset_id=asset,application_id=application)
    def metric(phase,samples):
        return dict(base,id=identity+"-"+phase,kind="metric",
                    enterprise=dict(scope,occurred_at=now(),measurement={
                        "classification":"MEASURED_SYNTHETIC_LAB",
                        "method":"HTTP_MONOTONIC_MEDIAN_5","samples_ms":samples}),
                    observation=dict(metric="latency_ms",phase=phase,
                                     value=round(statistics.median(samples),3)))
    def event(name,message,kind="event"):
        return dict(base,id=identity+"-"+name,kind=kind,
                    enterprise=dict(scope,occurred_at=now(),message=message))
    def publish(rows):
        result=create_and_persist(rows,core,token,evidence)
        if guarded is None:
            assert result==create_and_persist(rows,core,token,evidence)
        return result["core"]["run"],result["stored_evidence"]
    client=await Client.connect(temporal)
    with fixture["LabRecoveryTarget"]() as target:
        thread=threading.Thread(target=target.serve_forever,daemon=True)
        thread.start()
        operator_http=None
        operator_thread=None
        live_browser=None
        try:
            detection=None
            if autonomous_submit is not None:
                from continuous_collector import sample,PERIOD
                from periodic_incident_detector import Detector
                detector=Detector()
                for _ in range(2):
                    assert detector.observe(await asyncio.to_thread(sample,target.server_port)) is None
                    await asyncio.sleep(PERIOD)
                assert detector.state=="ARMED"
                # Fault injection is a fixture operation, not a detector decision.
                target.inject_fault()
                fault=event("fault","Controlled lab response delay applied")
                for _ in range(8):
                    detection=detector.observe(await asyncio.to_thread(sample,target.server_port))
                    if detection is not None:break
                    await asyncio.sleep(PERIOD)
                assert detection is not None and detector.state=="DETECTED"
                baseline=metric("baseline",detection["baseline"]["samples"])
                baseline["enterprise"]["occurred_at"]=detection["baseline"]["at"]
                incident=metric("incident",detection["incident"]["samples"])
                incident["enterprise"]["occurred_at"]=detection["incident"]["at"]
                measured_requests=5*len(detection["windows"])
            else:
                baseline=metric("baseline",measure(target))
                await asyncio.sleep(1.1)
                target.inject_fault()
                fault=event("fault","Controlled lab response delay applied")
                incident=metric("incident",measure(target))
                measured_requests=10
            assert len(target.records)==measured_requests
            assert all(record["status"]==200 for record in target.records)
            observed_log=event("http-log","Lab HTTP log: "+str(measured_requests)+" requests completed with status 200",kind="log")
            rows=[baseline,fault,incident,observed_log]
            if guarded is None:
                run,refs=publish(rows)
                admission = binding = None
            else:
                from continuous_collector import batch, SCOPE as measurement_scope
                from collector_admission_service import publish_guarded
                from authority_guard_operations_candidate import AdmissionIdentity, lookup_receipt
                from enterprise_context import Graph
                from lab_context import get
                assert (resource, asset, application) == (
                    guard['scope'][1], measurement_scope['asset_id'], measurement_scope['application_id'])
                def window(row):
                    return {'at': row['enterprise']['occurred_at'],
                            'samples': row['enterprise']['measurement']['samples_ms'],
                            'median': row['observation']['value']}
                rows = batch(window(baseline), window(incident))
                with guard['authority']() as authority, guard['witness']() as witness:
                    admission_response = publish_guarded(
                        authority, witness, scope=guard['scope'], authorization='Bearer '+collector_token,
                        generation=generation, rows=rows, graph=Graph(get(twin, '/api/twin/graph')),
                        publish_records=lambda records: create_and_persist(records,core,token,evidence),
                        read_context=read_context, admission_archive=guard['admission_archive'])
                    publication = admission_response['publication']
                    run, refs = publication['core']['run'], publication['stored_evidence']
                    admission = AdmissionIdentity(guard['scope'], collector_token, generation,
                        rows[0]['id'][:32], admission_response['admission']['batch_sha256'])
                    reference = lookup_receipt(authority, witness, admission)
                    assert reference == {'state':'COMMITTED', 'run_id':run['run_id'],
                                         'receipt_sha256':digest(admission_response)}
                    binding = {'scope':list(admission.scope), 'generation':generation,
                               'episode':admission.episode, 'batch':admission.batch,
                               'run_id':run['run_id'], 'receipt_sha256':reference['receipt_sha256']}
                    assert guard['admission_archive'].load(binding) == admission_response
            rid,inc=run["run_id"],run["incident_id"]
            _,context=read_context(rid)
            assert context["diagnosis"]["hypothesis"]=="LATENCY_REGRESSION_OBSERVED"
            policy_record = {}
            if guarded is not None:
                from core_ingest import record_ingestion_policy
                policy_record = {"ingestion_policy_audit":
                    record_ingestion_policy(core,token,run,refs,context["evidence"])}
            probe_report={}
            if application_probe:
                from e17_application_probe import capture_payment, APPLICATION
                from enterprise_context import Graph
                from enterprise_historical_correlation import historical_preview
                from historical_analyst_critic import assess
                from lab_context import get
                probe=capture_payment(target,rows,measure,now)
                assert len(target.records)==measured_requests+5 and probe["observation"]["value"]>2*baseline["observation"]["value"]
                app_run,app_refs=publish([probe])
                app_id=app_run["run_id"]
                assert app_id!=rid and app_run["incident_id"]!=inc and len(app_refs)==1
                history=historical_preview([rid,app_id],240,Graph(get(twin,"/api/twin/graph")),read_context)
                hypotheses=assess(history)["analyst"]["hypotheses"]
                assert len(hypotheses)==1 and hypotheses[0]["temporal_order"]=="DEPENDENCY_OBSERVED_FIRST"
                assert hypotheses[0]["candidate"]["dependency_resource"]==resource
                assert hypotheses[0]["candidate"]["dependent_resource"]==APPLICATION
                assert history["verified_evidence_count"]==len(refs)+len(app_refs) and not history["undated"]
                probe_report={"application_probe":{"classification":"MEASURED_PAYMENT_FRONTEND_PRE_ACTION",
                    "service_run_id":rid,"run_id":app_id,"incident_id":app_run["incident_id"],
                    "evidence":app_refs,"measurement":probe["enterprise"]["measurement"],
                    "median_ms":probe["observation"]["value"],"correlation_sha256":digest(history),
                    "candidate_id":hypotheses[0]["hypothesis_id"],"causality_established":False,
                    "production_authorized":False,"ai_invoked":False}}
            action_scope=target.bind(gate,inc,rid,refs,read_context=read_context,policy_port=policy)
            if application_probe:
                from ai_invocation_ledger import InvocationLedger
                from incident_preaction_review import review_before_action
                from model_attestation import SPECS, attest
                from dual_model_advisory import config
                ports=(18114,18115)
                models=[attest(port,*spec) for port,spec in zip(ports,SPECS)]
                providers=[config({"endpoint":"http://127.0.0.1:%d/v1/chat/completions"%port,"model":spec[0]})
                           for port,spec in zip(ports,SPECS)]
                ledger=InvocationLedger(isolated)
                def fresh_history():
                    return historical_preview([rid,app_id],240,Graph(get(twin,"/api/twin/graph")),read_context)
                def fresh_target():
                    return {"run_id":rid,"incident_id":inc,"mode":"DEMO",
                            "evidence":target._check_context(read_context,gate,inc,rid,refs),
                            "lab_action":dict(action_scope)}
                if autonomous_submit is not None:
                    from autonomous_dispatch import Dispatch
                    dispatch=Dispatch(ledger.clock)
                    dispatch.claim(read_context,rid,app_id,fresh_target())
                proof=await asyncio.to_thread(review_before_action,ledger,fresh_history,fresh_target,*providers)
                if autonomous_submit is not None:
                    dispatch.reviewed(rid,proof)
                assert proof["correlation_sha256"]==probe_report["application_probe"]["correlation_sha256"]
                assert proof["invocations"] and proof["invocations"][0]["status"]=="VALIDATED"
                assert all(x["status"]=="VALIDATED" for x in proof["invocations"])
                assert proof["plan"]["state"] in ("PROPOSED","ESCALATE")
                assert proof["action_authorized"] is False
                probe_report["application_probe"].update(ai_invoked=True,model_metadata=models,pre_action_review=proof,
                    manual_hitl_test_independent_of_ai=True)
            if autonomous_submit is not None:
                from incident_preaction_review import revalidate_for_policy,readback
                from worker.v3_autonomous_contract import validate_result,FIELDS
                if proof["plan"]["state"]!="PROPOSED":
                    return {"classification":"V3_E17_AUTONOMOUS_CAMPAIGN","result":"ESCALATED",
                            "review":proof,"worker_submissions":0,"production_authorized":False}
                def load_verified(review_id):
                    if review_id!=proof["review_id"]:raise ValueError("foreign review")
                    return revalidate_for_policy(ledger,review_id,fresh_history,fresh_target)
                dispatch.submitting(rid)
                receipt,events=await autonomous_submit(client,target,rid,proof,load_verified)
                validate_result(receipt,{"run_id":rid,"incident_id":inc,"mode":"DEMO",
                    "scenario_id":"CI-INGEST","status":"CREATED"},{k:receipt[k] for k in FIELDS})
                assert receipt==target.read_action_result(receipt["receipt_id"])
                receipt_hash=digest(receipt)
                await asyncio.sleep(1.1)
                action=event("action","Temporal lab action receipt "+receipt_hash+"; original run "+rid)
                await asyncio.sleep(1.1)
                recovery=metric("recovery",measure(target))
                assert len(target.records)==measured_requests+10
                comparison,comparison_refs=publish(rows+[action,recovery])
                def receipt_reader(receipt_id):
                    if receipt_id!=receipt["receipt_id"]:raise ValueError("foreign receipt")
                    return receipt
                result=verify_recovery(read_context=read_context,read_action_receipt=receipt_reader,
                    original_run_id=rid,comparison_run_id=comparison["run_id"],
                    scope=[resource,asset,application],original_refs=refs,comparison_refs=comparison_refs,
                    action_receipt_id=receipt["receipt_id"],action_receipt_sha256=receipt_hash,autonomous=True)
                dispatch_record=dispatch.verified(rid,receipt,result)
                assert dispatch.read(rid)==dispatch_record
                assert result["status"]=="RECOVERED"
                from contextlib import closing
                with closing(gate.clock.connect()) as db:
                    assert db.execute("SELECT COUNT(*) FROM sqlite_master WHERE type='table' AND name='hitl_decision_receipts'").fetchone()[0]==0
                return {"classification":"V3_E17_AUTONOMOUS_CAMPAIGN","result":"PASS",
                    "activity_executor":"V3_PRODUCT_WORKER","worker_submissions":1,"hitl_receipts":0,
                    "workflow_id":rid,"history_events":events,"action_receipt":receipt,
                    "action_receipt_sha256":receipt_hash,"verification":result,
                    "review":proof,"review_readback":readback(InvocationLedger(isolated),proof),
                    "dispatch":dispatch_record,"detection":detection,"http_requests":len(target.records),
                    "application_probe":probe_report["application_probe"],"production_authorized":False,
                    "operational_decision":"DENY","core_business_stages_qualified":False}
            scoped=None
            if operator_post is not None:
                from e17_scoped_submission import ScopedSubmission
                from e17_submission_journal import SubmissionJournal
                from policy_demo import simulation_decision
                def lookup(selected):
                    if selected!=rid:
                        raise ValueError("foreign episode")
                    fresh=target._check_context(read_context,gate,inc,rid,refs)
                    return {"run_id":rid,"incident_id":inc,"mode":"DEMO",
                            "evidence":fresh,"lab_action":dict(action_scope)}
                scoped=ScopedSubmission(gate,SubmissionJournal(gate.clock),lookup,
                                        lambda count:simulation_decision(policy,count),operator_post)
                from http_demo import server as gamma_server
                operator_http=gamma_server(enterprise_clock=gate.clock,e17_operator=scoped,
                    core_config=(core,token,rid),context_config=(twin,evidence,resource,inc),policy_port=policy)
                    # No credentials are passed to Chromium; only the loopback GAMMA UI.
                operator_thread=threading.Thread(target=operator_http.serve_forever,daemon=True)
                operator_thread.start()
                class OperatorClient:
                    def command(self,action,data):
                        port=operator_http.server_port
                        if port in (7770,7777,7790):
                            raise ValueError('protected port')
                        conn=http.client.HTTPConnection('127.0.0.1',port,timeout=30)
                        try:
                            conn.request('POST','/api/v1/e17/operator/'+action,json.dumps(data),
                                         {'Origin':'http://127.0.0.1:%d'%port,'Content-Type':'application/json'})
                            response=conn.getresponse()
                            raw=response.read(65537)
                            if response.status!=200 or len(raw)>65536:
                                raise ValueError('operator command not confirmed')
                            result=json.loads(raw)
                            if (result.get('run_id')!=rid or result.get('production_authorized') is not False
                                    or result.get('operational_decision')!='DENY'):
                                raise ValueError('operator response mismatch')
                            return result
                        finally:
                            conn.close()
                    def request(self,run):
                        return self.command('request',{'run_id':run})
                    def decide(self,run,key,approved):
                        return self.command('decide',{'run_id':run,'request_id':key,'approved':approved})
                    def submit(self,run,approval):
                        return self.command('submit',{'run_id':run,**approval})
                operator=OperatorClient()
                if operator_browser:
                    from e17_live_operator_browser import LiveOperatorBrowser
                    live_browser=LiveOperatorBrowser('http://127.0.0.1:%d'%operator_http.server_port,
                        rid,inc,gate_root/'browser-evidence',os.environ['E28_SOURCE_SHA'],refs)
            if pending_hitl_only:
                request=operator.request(rid)
                proof=await observe_pending_hitl(
                    client,scoped,target,request,rid,inc,fixture["CONFIGS"][0][-1])
                from contextlib import closing
                with closing(gate.clock.connect()) as db:
                    has_receipts=db.execute("SELECT COUNT(*) FROM sqlite_master WHERE type='table' AND name='hitl_decision_receipts'").fetchone()[0]
                    if has_receipts and db.execute("SELECT COUNT(*) FROM hitl_decision_receipts").fetchone()[0]:
                        raise ValueError("unexpected approval receipt")
                return {**proof,"result":"PASS_PREAPPROVAL_ONLY","evidence":refs,
                        "approval_receipts":0,"worker_submissions":0,
                        "approval_exercised":False,"business_workflow_executed":False}
            for approved in (False,True):
                if scoped is None:
                    key=gate.request(inc,rid,refs,lab_action=action_scope)["request_id"]
                    decision=gate.decide(key,inc,rid,refs,approved,lab_action=action_scope)
                    replay=gate.decide(key,inc,rid,refs,True,lab_action=action_scope)
                elif approved:
                    positive=live_browser if live_browser is not None else operator
                    key=positive.request(rid)["request_id"]
                    decision=positive.decide(rid,key,True)
                    replay=operator.decide(rid,key,True)
                else:
                    # Retain the denied receipt for the existing negative target probe.
                    key=scoped.request(rid)["request_id"]
                    decision=scoped.decide(rid,key,False)
                    replay=scoped.decide(rid,key,True)
                assert decision["decision"]==("SIMULATE_ONLY" if approved else "DENY")
                assert replay["decision"]=="DENY"
                if not approved:
                    try:
                        target.simulate(decision["receipt_id"],decision["receipt_sha256"],workflow_id=rid)
                    except ValueError:
                        pass
                    else:
                        raise AssertionError("denied receipt accepted")
                    assert target.delay==fixture["CONFIGS"][0][-1]
            approval={k:decision[k] for k in ("receipt_id","receipt_sha256")}

            @activity.defn(name="v3_e17_reset_lab_http_delay")
            async def reset(args:dict)->dict:
                # The actual Temporal workflow identity, never an input field.
                info=activity.info()
                if info.workflow_id!=rid or info.attempt!=1 or args!=approval:
                    raise ValueError("foreign workflow, retry or approval")
                result=await asyncio.to_thread(target.simulate,args["receipt_id"],
                                              args["receipt_sha256"],workflow_id=info.workflow_id)
                if result["status"]!="SIMULATED":
                    raise RuntimeError("ambiguous lab action; manual review required")
                return result

            await asyncio.sleep(1.1)
            if product_submit is not None:
                if scoped is None:
                    receipt=await product_submit(client,target,rid,approval)
                else:
                    receipt=await product_submit(client,target,rid,approval,scoped=live_browser if live_browser is not None else operator)
            else:
                queue="aiops-v3-e17-lab-"+identity
                async with Worker(client,task_queue=queue,workflows=[E17LabRecoveryWorkflow],
                                  activities=[reset],max_cached_workflows=0):
                    handle=await client.start_workflow(E17LabRecoveryWorkflow.run,approval,
                        id=rid,task_queue=queue,execution_timeout=timedelta(seconds=75),
                        id_reuse_policy=WorkflowIDReusePolicy.REJECT_DUPLICATE)
                    receipt=await asyncio.wait_for(handle.result(),timeout=80)
                    try:
                        await client.start_workflow(E17LabRecoveryWorkflow.run,approval,
                            id=rid,task_queue=queue,execution_timeout=timedelta(seconds=75),
                            id_reuse_policy=WorkflowIDReusePolicy.REJECT_DUPLICATE)
                    except WorkflowAlreadyStartedError:
                        pass
                    else:
                        raise AssertionError("completed workflow ID replay accepted")
            # Re-read persisted history after this dedicated worker stopped.
            persisted,events=await history_receipt(client,rid)
            assert persisted==receipt==target.read_action_result(receipt["receipt_id"])
            assert target.simulate(approval["receipt_id"],approval["receipt_sha256"],
                                   workflow_id=rid)["status"]=="UNKNOWN_BLOCKED"
            receipt_hash=digest(persisted)
            action=event("action","Temporal lab action receipt "+receipt_hash+"; original run "+rid)
            await asyncio.sleep(1.1)
            if post_action_disturbance:
                # A separately imposed test delay AFTER a successful action;
                # no second Worker call, approval, or change to the receipt/fence.
                # This is not a claim that the original action caused the outcome.
                with target._action_lock:
                    assert target._state=="SIMULATED" and target.delay==.01
                    target.delay=fixture["CONFIGS"][0][-1]
                assert target.read_action_result(persisted["receipt_id"])==persisted
            recovery=metric("recovery",measure(target))
            assert len(target.records)==(20 if application_probe else 15)
            comparison,comparison_refs=publish(rows+[action,recovery])
            def read_receipt(receipt_id):
                if receipt_id!=persisted["receipt_id"]:
                    raise ValueError("unknown history receipt")
                return persisted
            result=verify_recovery(read_context=read_context,read_action_receipt=read_receipt,
                    original_run_id=rid,comparison_run_id=comparison["run_id"],
                    scope=[resource,asset,application],original_refs=refs,
                    comparison_refs=comparison_refs,action_receipt_id=persisted["receipt_id"],
                    action_receipt_sha256=receipt_hash)
            assert result["status"]==("NOT_RECOVERED" if post_action_disturbance else "RECOVERED")
            assert result["measurements"]["within_baseline_tolerance"] is (not post_action_disturbance)
            browser_result = live_browser.verify(result,persisted,receipt_hash) if live_browser is not None else {}
            collector_result = {}
            if guarded is not None:
                from collector_archived_rearm import worker_action, rearm_lab_measurement
                from e17_readback import read_worker_receipt
                envelope = worker_action(lambda run_id: read_worker_receipt(core,token,run_id), rid)
                assert envelope['action_receipt'] == persisted
                assert envelope['action_receipt_sha256'] == receipt_hash
                assert guard['restore_permitted']() is True
                guard['admission_archive'].save_comparison(binding, persisted, comparison['run_id'])
                rearmed = rearm_lab_measurement(admission, guard=guard, archive=guard['admission_archive'],
                    core_port=core,core_token=token,twin_port=twin,evidence_port=evidence)
                assert rearmed['generation'] == generation + 1
                with guard['authority']() as authority, guard['witness']() as witness:
                    history = lookup_receipt(authority, witness, admission)
                    assert history['comparison_run_id'] == comparison['run_id']
                    assert history['receipt_sha256'] == binding['receipt_sha256']
                    assert len(history['verify_sha256']) == 64
                collector_result = {'collector_binding':binding, 'collector_history':history,
                                    'collector_generation_after':rearmed['generation']}
            return {"classification":"V3_TEMPORAL_E17_LAB_RUNTIME","result":"PASS",
                    "workflow_id":rid,"history_events":events,"activities_completed":1,
                    "action_receipt":persisted,"action_receipt_sha256":receipt_hash,
                    "verification":result,"http_requests":len(target.records),
                    "core_business_stages_qualified":False,"production_authorized":False,
                    **collector_result, **policy_record, **browser_result, **probe_report,
                    **({"test_scenario":"POST_ACTION_INDEPENDENT_LAB_DELAY",
                        "post_action_disturbance":True,"activity_executor":("V3_PRODUCT_WORKER" if product_submit is not None else "DEDICATED_CI_SDK_WORKER")}
                       if post_action_disturbance else {}),
                    **({"activity_executor":"V3_PRODUCT_WORKER"} if product_submit is not None else {})}
        finally:
            try:
                if live_browser is not None:live_browser.close()
            finally:
                if operator_http is not None:
                    if operator_thread is not None and operator_thread.is_alive():
                        operator_http.shutdown()
                        operator_thread.join(5)
                    operator_http.server_close()
                target.shutdown()
                thread.join(5)


async def readback(temporal,report):
    client=await Client.connect(temporal)
    receipt,events=await history_receipt(client,report["workflow_id"])
    assert receipt==report["action_receipt"] and digest(receipt)==report["action_receipt_sha256"]
    assert events==report["history_events"]
    return {"classification":"V3_TEMPORAL_E17_HISTORY_READBACK","result":"PASS",
            "workflow_id":report["workflow_id"],"action_receipt_sha256":digest(receipt),
            "history_events":events,"production_authorized":False}


if __name__=="__main__":
    if os.environ.get("GITHUB_ACTIONS")!="true" or os.getuid()==0:
        raise SystemExit("disposable rootless CI only")
    root=Path(sys.argv[1])
    if root!=Path("/tmp/aiops-v3-rootless-ci") or root.resolve()!=root or root.stat().st_uid!=os.getuid():
        raise SystemExit("dedicated CI root required")
    temporal=sys.argv[2]
    endpoint(temporal)
    if sys.argv[3:] in (["readback"],["readback-not-recovered"]):
        negative=sys.argv[3:]==["readback-not-recovered"]
        report=json.loads((root/("temporal-e17-not-recovered.json" if negative else "temporal-e17.json")).read_text())
        if negative and (report.get("test_scenario")!="POST_ACTION_INDEPENDENT_LAB_DELAY"
                or report["verification"]["status"]!="NOT_RECOVERED"):
            raise ValueError("negative report mismatch")
        result=asyncio.run(readback(temporal,report))
    else:
        negative=sys.argv[3:4]==["not-recovered"]
        ports=[endpoint(v) for v in sys.argv[4 if negative else 3:]]
        if len(ports)!=4 or len(set(ports+[endpoint(temporal)]))!=5:
            raise SystemExit("distinct service ports required")
        if negative:
            gate_root=root/"e17-not-recovered"
            gate_root.mkdir(mode=0o700,exist_ok=False)
            result=asyncio.run(execute(root,temporal,*ports,gate_root=gate_root,post_action_disturbance=True))
        else:
            result=asyncio.run(execute(root,temporal,*ports))
    print(json.dumps(result,sort_keys=True))
