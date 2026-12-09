"""Opt-in disposable, private named E17 owner process.

No grant issuance or IdP fixture. Requires a dedicated isolated container
network with no published ports, mounted TLS files and a configured real IdP.
The caller/operator must provision the explicit grant for the emitted episode.
A timeout or ambiguous send is never retried. No production authorization.
"""
import asyncio
from contextlib import ExitStack, closing
import json
import os
from pathlib import Path
import re
import runpy
import ssl
import sys
import threading
import time
import uvicorn
from temporalio.client import Client
from temporalio.api.enums.v1 import EventType
from enterprise_clock import EnterpriseClock
from portal.e17_measured_episode import prepare_measured_episode, finish_measured_episode
import portal.oidc_session as oidc_session
from portal.e17_live_reconcile import reconcile_live

PROFILE="E17_NAMED_DISPOSABLE_LAB_V1"
KIT=Path("/lab/kit")
CERT=Path("/run/e17-tls/tls.crt")
KEY=Path("/run/e17-tls/tls.key")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def preflight():
    require(os.environ.get("GITHUB_ACTIONS")=="true" and os.getuid()==1000
            and os.environ.get("AIOPS_V3_E17_NAMED_PROFILE")==PROFILE
            and os.environ.get("AIOPS_V3_E17_TARGET")=="http://e17-target:816"
            and not os.environ.get("AIOPS_LAB_AUTONOMY_PROFILE"),
            "explicit disposable named owner profile required")
    tenant=os.environ.get("AIOPS_E17_LAB_TENANT","")
    token=os.environ.get("AIOPS_INTERNAL_TOKEN","")
    activity=os.environ.get("V3_E17_ACTIVITY_TOKEN","")
    require(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}",tenant)
            and 32<=len(token)<=256 and all(33<=ord(c)<=126 for c in token)
            and re.fullmatch(r"[a-f0-9]{64}",activity) and activity!=token
            and bool(os.environ.get("DATABASE_URL")), "private owner configuration required")
    config=oidc_session._config()
    require(config.origin.startswith("https://") and ":" not in config.origin[8:],
            "dedicated HTTPS origin required")
    # Validate certificate/key before creating any Run.
    tls=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    tls.load_cert_chain(str(CERT),str(KEY))
    return tenant,token


def write_report(root,name,record):
    path=root/name
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,"w") as f:
        json.dump(record,f,sort_keys=True,allow_nan=False)
        f.write("\n")
        f.flush()
        os.fsync(f.fileno())


def wait_submission(clock,rid,server,thread,*,timeout=300):
    deadline=time.monotonic()+timeout
    while time.monotonic()<deadline:
        require(thread.is_alive() and not server.should_exit,"operator listener stopped")
        with closing(clock.connect()) as db:
            row=db.execute("SELECT receipt_id,receipt_sha256,state FROM e17_submission_attempts WHERE run_id=?",(rid,)).fetchone()
        if row is not None and row[2]=="SUBMITTED":
            return row[:2]
        # UNKNOWN may be in-flight or ambiguous. Never dispatch here.
        time.sleep(.25)
    raise TimeoutError("no confirmed submission; reconcile independently, no retry")


async def terminal_receipt(history_receipt,rid,approval):
    client=await asyncio.wait_for(Client.connect("temporal:7233"),timeout=10)
    receipt,events=await history_receipt(client,rid)
    history=await asyncio.wait_for(client.get_workflow_handle(rid).fetch_history(),timeout=10)
    starts=[e.workflow_execution_started_event_attributes for e in history.events
            if e.event_type==EventType.EVENT_TYPE_WORKFLOW_EXECUTION_STARTED]
    activities=[e.activity_task_started_event_attributes for e in history.events
                if e.event_type==EventType.EVENT_TYPE_ACTIVITY_TASK_STARTED]
    require(len(starts)==len(activities)==1 and starts[0].workflow_type.name=="E17ProductRecoveryWorkflow"
            and starts[0].task_queue.name=="aiops-v3-boundary" and activities[0].attempt==1
            and re.fullmatch(r"aiops-v3-[a-f0-9]{32}",activities[0].identity)
            and (receipt["binding"]["receipt_id"],receipt["binding"]["receipt_sha256"])==approval,
            "unverified product Worker receipt")
    return receipt,events


PHASE="PREFLIGHT"


def phase(value):
    global PHASE
    PHASE=value
    print(json.dumps({"classification":"E17_OWNER_PHASE","phase":value,"production_authorized":False}),flush=True)


def main():
    phase("PREFLIGHT")
    tenant,token=preflight()
    phase("KIT_IMPORTS")
    # runpy.run_path on a file does not add its directory to sys.path.
    sys.path.insert(0,str(KIT))
    helpers=runpy.run_path(str(KIT/"poc-e17-product-worker-smoke.py"))
    temporal=runpy.run_path(str(KIT/"poc-temporal-e17-smoke.py"))
    fixture=temporal["fixture"]
    phase("AUDIT_INIT")
    audit=helpers["audit_root"]()
    require(not any(audit.iterdir()),"fresh private audit volume required")
    clock=EnterpriseClock(audit)
    with ExitStack() as stack:
        phase("RELAYS")
        for port in helpers["PORTS"]:
            stack.enter_context(helpers["serve"](("127.0.0.1",port),helpers["Relay"]))
        phase("MEASURED_OWNED_INGESTION")
        live=stack.enter_context(prepare_measured_episode(fixture=fixture,clock=clock,
            tenant=tenant,token=token,core_port=18110,twin_port=18111,evidence_port=18112,
            policy_port=18113,post=helpers["post"]))
        phase("PRIVATE_TLS")
        rid=live.episode.run_id
        stack.enter_context(helpers["serve"](("0.0.0.0",816),helpers["Reset"],target=live.target,rid=rid))
        server=uvicorn.Server(uvicorn.Config(live.operator_app,host="0.0.0.0",port=443,
            ssl_certfile=str(CERT),ssl_keyfile=str(KEY),proxy_headers=False,
            access_log=False,workers=1,timeout_graceful_shutdown=10))
        thread=threading.Thread(target=server.run,daemon=True)
        thread.start()
        def stop():
            server.should_exit=True
            thread.join(15)
            require(not thread.is_alive(),"operator server leaked")
        stack.callback(stop)
        deadline=time.monotonic()+10
        while not server.started and thread.is_alive() and time.monotonic()<deadline:
            time.sleep(.1)
        require(server.started,"HTTPS listener unavailable")
        args,scope,digest=live.episode.decision.scoped._context(rid,check_policy=False)
        write_report(audit,"named-episode.json",{"classification":"V3_E17_NAMED_EPISODE_READY",
            "run_id":rid,"incident_id":args[0],"tenant_id":tenant,"lab_action":scope,
            "context_sha256":digest,"production_authorized":False})
        phase("WAIT_SUBMISSION")
        approval=wait_submission(clock,rid,server,thread)
        phase("TEMPORAL_READBACK")
        receipt,events=asyncio.run(terminal_receipt(temporal["history_receipt"],rid,approval))
        phase("VERIFY")
        report=finish_measured_episode(live,receipt,fixture=fixture,tenant=tenant,token=token,
                  core_port=18110,twin_port=18111,evidence_port=18112)
        write_report(audit,"named-verification.json",{"classification":"V3_E17_NAMED_RUNTIME_READBACK",
            "run_id":rid,"history_events":events,"verification":report,
            "production_authorized":False})
        # Freeze the operator boundary before terminal Core state changes.
        stop()
        phase("RECONCILE")
        native_reader=runpy.run_path(str(KIT/"release-lab/e17_native_temporal_probe.py"))["read_history"]
        native=asyncio.run(native_reader(rid,*approval,report["worker"]["action_receipt_sha256"],str(events)))
        reconciled=reconcile_live(live,report,native)
        write_report(audit,"named-core-reconciliation.json",reconciled)


if __name__=="__main__":
    try:
        main()
    except Exception as exc:
        # Never publish exception messages, environment, request bodies or tokens.
        import traceback
        frames=[{"file":Path(f.filename).name,"line":f.lineno} for f in traceback.extract_tb(exc.__traceback__)
                if f.filename.startswith(("/lab/","/app/"))][-8:]
        print(json.dumps({"classification":"E17_OWNER_FAILURE","phase":PHASE,
                          "error_type":type(exc).__name__,"frames":frames,
                          "production_authorized":False}),flush=True)
        raise SystemExit(1) from None
