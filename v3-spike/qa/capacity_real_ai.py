"""Real pinned-model review of live owned capacity evidence.

Synthetic dependent application probe is a separately measured local HTTP
response, not an assertion of an observed production outage or causal proof.
"""
import json,time,threading,uuid
from contextlib import closing
from datetime import datetime,timezone
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from urllib.request import build_opener,ProxyHandler
from statistics import median
from ai_invocation_ledger import InvocationLedger
from ai_runtime import AdvisoryRuntime
from model_attestation import SPECS,attest
from enterprise_context import Graph,digest
from enterprise_historical_correlation import historical_preview
from lab_context import get
from core_ingest import create_and_persist
from incident_resolution_plan import propose_capacity
from policy.lab_autonomy import CAPACITY_SCOPES

def ledger_snapshot(ledger):
    """Preserve pre-existing canonical review identities and verified hashes."""
    with closing(ledger.clock.connect()) as db:
        ids=[r[0] for r in db.execute("SELECT review_id FROM ai_invocation_reviews ORDER BY review_id")]
    return {ident:{"receipt_sha256":ledger.read(ident)["receipt_sha256"],
        "decision_sha256":ledger.read_decision(ident)["decision_sha256"]} for ident in ids}

def prepare_runtime(root):
    ledger=InvocationLedger(str(root))
    prior=ledger_snapshot(ledger)
    attestations=[attest(port,*spec) for port,spec in zip((18114,18115),SPECS)]
    providers={role:{"endpoint":f"http://127.0.0.1:{port}/v1/chat/completions","model":spec[0]}
        for role,port,spec in zip(("analyst","critic"),(18114,18115),SPECS)}
    runtime=AdvisoryRuntime(ledger.clock,providers)
    return {"runtime":runtime,"attestations":attestations,"clock_root":str(root),"prior_reviews":prior}

def observation_record(kind,target,rid,iid,fault):
    _,resource,classification=CAPACITY_SCOPES[kind]
    return {"classification":"SYNTHETIC_LAB_CAPACITY_LIVE_OBSERVATION","incident_type":kind,
            "measurement_classification":classification,"target_id":target.target_id,"resource":resource,
            "run_id":rid,"incident_id":iid,"phase":"FAULT","measured_at":fault["at"],"probe":fault["m"],
            "production_authorized":False,"operational_decision":"DENY"}

def measured_support(kind,target,fault,cp,token,ep):
    class Probe(BaseHTTPRequestHandler):
        def log_message(self,*args):pass
        def do_GET(self):
            if self.path!="/probe":self.send_error(404);return
            # Deliberate fixed synthetic dependent workload, independent of fault.
            time.sleep(.025)
            self.send_response(200);self.send_header("Content-Length","2");self.end_headers();self.wfile.write(b"ok")
    # Strictly later timestamp than original fault at second precision.
    time.sleep(1.05)
    with ThreadingHTTPServer(("127.0.0.1",0),Probe) as server:
        thread=threading.Thread(target=server.serve_forever);thread.start()
        try:
            samples=[]
            for _ in range(5):
                start=time.monotonic_ns()
                with build_opener(ProxyHandler({})).open("http://127.0.0.1:"+str(server.server_port)+"/probe",timeout=3) as response:
                    assert response.status==200 and response.read()==b"ok"
                samples.append(round((time.monotonic_ns()-start)/1e6,3))
        finally:server.shutdown();thread.join(5)
    stamp=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    resource="NODE-CI-ENT-APP-PAY"
    record={"id":"cap-support-"+uuid.uuid4().hex,"kind":"metric","source":"lab-capacity-dependent-http",
        "resource":resource,"severity":"warning","tenant":"synthetic-demo","synthetic":True,
        "enterprise":{"asset_id":"NODE-CI-ENT-ASSET-PAR","application_id":resource,"occurred_at":stamp,
            "measurement":{"classification":"MEASURED_SYNTHETIC_LAB","method":"HTTP_MONOTONIC_MEDIAN_5","samples_ms":samples}},
        "observation":{"metric":"latency_ms","phase":"incident","value":round(median(samples),3)}}
    return create_and_persist([record],cp,token,ep)["core"]["run"]["run_id"]

def review_live(ai,kind,target,rid,fault,cp,token,ep,tp,load,*,prior_support=None):
    support=prior_support if prior_support is not None else measured_support(kind,target,fault,cp,token,ep)
    def history_loader():return historical_preview([rid,support],120,Graph(get(tp,"/api/twin/graph")),load)
    history=history_loader()
    assert history["candidate_count"]==1 and history["verified_evidence_count"]==3
    from historical_analyst_critic import assess
    expected="DEPENDENT_OBSERVED_FIRST" if prior_support is not None else "DEPENDENCY_OBSERVED_FIRST"
    assert [x["temporal_order"] for x in assess(history)["analyst"]["hypotheses"]]==[expected]
    from rag_model_advisory import prepare
    context=prepare(history,ai["runtime"].ledger.clock)
    learned=[ref for candidate in context["candidates"] for ref in candidate["reference_context"] if ref["reference_id"].startswith("LEARN-")]
    response=ai["runtime"].execute(history_loader)
    ledger=ai["runtime"].ledger
    saved=ledger.read(response["review_id"]);handoff=ledger.read_decision(response["review_id"])
    assert saved["receipt_sha256"]==response["receipt_sha256"] and saved["record"]["correlation_sha256"]==digest(history)
    assert saved["record"]["context_sha256"]==digest(context)
    learned_reviews={role:{k:v for k,v in decisions.items() if k in {ref["citation_id"] for ref in learned}} for role,decisions in response["assessment"]["reference_reviews"].items()}
    assert handoff["decision"]["production_authorized"] is False
    assert handoff["decision"]["action_authorized"] is False
    assert saved["record"]["invocations"] and saved["record"]["invocations"][0]["role"]=="ANALYST"
    from learned_decision_projection import verify_capacity_handoff
    learned_context = {"references":learned,"context_sha256":digest(context),"model_reviews":learned_reviews}
    verify_capacity_handoff(saved, handoff, learned_context)
    from autonomous_resolution_memory import load as load_memory
    from learned_decision_projection import verify_capacity_memory
    for ref in learned:
        durable = load_memory(ledger.clock, ref["reference_id"])
        verify_capacity_memory(durable, ref, kind, saved["record"])
    return history,{"review_id":response["review_id"],"receipt":saved,"handoff":handoff,
        "run_ids":response["run_ids"],"invocations":len(saved["record"]["invocations"]),
        "state":response["assessment"]["state"],"support_run_id":support,
        "learned_context":learned_context}

def make_proposal(ai,review,history,load,original,refresh):
    # Re-open persisted review on each Policy request; no model replay.
    return propose_capacity(ai["runtime"].ledger,review,history,load,original,fresh_observation=refresh)


def recovery_readers(ledger,root,load_context,policy_readback):
    """Read-only adapters for completed receipts and histories."""
    import asyncio
    from capacity_product_transport import collect
    def receipt(ident):
        import re
        if not re.fullmatch(r"ACT-[a-f0-9]{32}",ident):raise ValueError("bad receipt")
        return json.loads((root/(ident+".json")).read_text())
    return {"read_receipt":receipt,"read_policy":policy_readback,"read_context":load_context,
        "read_review":ledger.read,"read_decision":ledger.read_decision,
        "read_workflow":lambda rid,args:asyncio.run(collect(rid,args))}


def remember_recovery(ai,case,root,load_context,policy_readback):
    """Independent post-completion readback and replay of the same durable case."""
    from autonomous_resolution_memory import remember_capacity,load,catalog_for_run
    ledger=ai["runtime"].ledger
    kwargs=recovery_readers(ledger,root,load_context,policy_readback)
    learned=remember_capacity(ledger.clock,case,**kwargs)
    reopened=InvocationLedger(ai["clock_root"])
    assert load(reopened.clock,learned["case_id"])==learned
    assert remember_capacity(reopened.clock,case,**kwargs)==learned
    for rid in (case["original_run_id"],case["comparison_run_id"]):
        assert catalog_for_run(reopened.clock,rid)["cases"]==[{"case":learned,"case_sha256":digest(learned)}]
    assert catalog_for_run(reopened.clock,case["fresh_observation"]["run_id"])["cases"]==[]
    return {"case_id":learned["case_id"],"case_sha256":digest(learned),"record":learned,
            "reopen":"PASS","idempotent_replay":"PASS","observed_evidence":False,"production_authorized":False}


def assert_no_workflow(rid):
    """Distinguish a missing workflow from network errors or an unknown state."""
    import asyncio
    from temporalio.client import Client
    from temporalio.service import RPCError,RPCStatusCode
    async def check():
        client=await asyncio.wait_for(Client.connect("temporal:7233"),timeout=5)
        try:
            await asyncio.wait_for(client.get_workflow_handle(rid).describe(),timeout=5)
        except RPCError as exc:
            if exc.status!=RPCStatusCode.NOT_FOUND:raise
            return "NOT_FOUND"
        raise ValueError("unexpected workflow for escalated incident")
    return asyncio.run(check())
