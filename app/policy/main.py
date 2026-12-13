from typing import Literal

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, PlainTextResponse
from starlette.concurrency import run_in_threadpool
from .lab_authority import dispatch, ISSUE, CONSUME, capacity_dispatch, CAPACITY_ISSUE, CAPACITY_CONSUME, CAPACITY_READ
from pydantic import BaseModel, Field
from .e32_cache_transport import router as e32_cache_router

app = FastAPI(title="ACME Policy Engine", version="2.1.0")
app.include_router(e32_cache_router)

# Mutating LIVE commands require an independently verified, bound HITL receipt.
# The current boolean human_approved is not such a receipt.
LIVE_EFFECT_COMMANDS = frozenset({"EXECUTE", "RESOLVE", "REMEDIATE", "CANCEL"})


class Decision(BaseModel):
    mode: Literal["LIVE", "DEMO", "REPLAY", "STORY"]
    command: Literal["OBSERVE", "ENRICH", "EXECUTE", "RESOLVE", "REMEDIATE", "CANCEL"]
    severity: Literal["P1", "P2", "P3", "P4", "UNKNOWN"]
    confidence: float = Field(ge=0, le=1)
    evidence_count: int = Field(ge=0)
    # Deliberately required: callers must not inherit a trusted default.
    critic_validated: bool
    redundancy_ok: bool
    evidence_fresh: bool = False
    preconditions_verified: bool = False
    fencing_verified: bool = False
    human_approved: bool = False


def evaluate(x: Decision) -> dict:
    # Severity is an independent safety signal: never downgrade P1 to UNKNOWN
    # or ALLOW merely because evidence is missing or confidence is high.
    if x.mode == "LIVE" and x.severity == "P1":
        return {
            "state": "BLOCKED",
            "decision": "ESCALATE",
            "reason": "P1 incidents require escalation; autonomous execution is prohibited",
        }

    if x.evidence_count == 0:
        return {
            "state": "UNKNOWN",
            "decision": "HUMAN_APPROVAL",
            "reason": "no evidence available",
        }

    if x.mode in ("DEMO", "REPLAY", "STORY"):
        return {
            "state": "PASS",
            "decision": "SIMULATE",
            "reason": "synthetic mode: no production mutation permitted",
        }

    if not x.critic_validated:
        reason = "critic validation is missing or failed"
    elif not x.evidence_fresh:
        reason = "evidence freshness has not been verified"
    elif not x.preconditions_verified:
        reason = "action preconditions have not been verified"
    elif not x.fencing_verified:
        reason = "ownership/fencing has not been verified"
    elif x.command in LIVE_EFFECT_COMMANDS and not x.human_approved:
        reason = "explicit human approval is required for a live effect"
    elif x.command in LIVE_EFFECT_COMMANDS:
        # Fail closed: no authenticated, expiring, one-use approval binding is
        # validated here. A caller-controlled boolean must never permit effects.
        reason = "LIVE effect requires authenticated one-use HITL binding to incident/run/recipe/target/params"
    elif not x.redundancy_ok:
        reason = "redundancy/safety checks failed"
    elif x.confidence < 0.90:
        reason = "confidence threshold not met"
    else:
        return {
            "state": "PASS",
            "decision": "ALLOW",
            "reason": "required evidence, approval and safety checks are satisfied",
        }

    return {"state": "BLOCKED", "decision": "HUMAN_APPROVAL", "reason": reason}


@app.get("/health")
def health():
    return {"status": "ok", "component": "policy", "fail_closed": True}


@app.post("/api/policy/check")
def check(x: Decision):
    return evaluate(x)


@app.get("/metrics")
def metrics():
    return PlainTextResponse("aiops_policy_up 1\n", media_type="text/plain; version=0.0.4")


@app.post(ISSUE,include_in_schema=False)
@app.post(CONSUME,include_in_schema=False)
async def lab_admission(request: Request):
    chunks=bytearray()
    async for chunk in request.stream():
        if len(chunks)+len(chunk)>4096:
            return JSONResponse({"operational_decision":"DENY","production_authorized":False},status_code=413)
        chunks.extend(chunk)
    status,result=await run_in_threadpool(dispatch,request.url.path,request.headers.get("authorization"),bytes(chunks))
    return JSONResponse(result,status_code=status)


@app.post(CAPACITY_ISSUE,include_in_schema=False)
@app.post(CAPACITY_CONSUME,include_in_schema=False)
async def capacity_admission(request: Request):
    chunks=bytearray()
    async for chunk in request.stream():
        if len(chunks)+len(chunk)>4096:
            return JSONResponse({"operational_decision":"DENY","production_authorized":False},status_code=413)
        chunks.extend(chunk)
    status,result=await run_in_threadpool(capacity_dispatch,request.url.path,request.headers.get("authorization"),bytes(chunks))
    return JSONResponse(result,status_code=status)

@app.get(CAPACITY_READ+"{admission_id}",include_in_schema=False)
async def capacity_readback(admission_id:str,request:Request):
    status,result=await run_in_threadpool(capacity_dispatch,CAPACITY_READ+admission_id,request.headers.get("authorization"),b"")
    return JSONResponse(result,status_code=status)


# Dedicated private NovaShop LAB authority. It is unavailable by default.
from .novashop_authority import dispatch as novashop_dispatch, ISSUE as NOVASHOP_ISSUE, CONSUME as NOVASHOP_CONSUME, READ as NOVASHOP_READ

@app.post(NOVASHOP_ISSUE,include_in_schema=False)
@app.post(NOVASHOP_CONSUME,include_in_schema=False)
async def novashop_admission(request: Request):
    chunks=bytearray()
    async for chunk in request.stream():
        if len(chunks)+len(chunk)>4096:
            return JSONResponse({"operational_decision":"DENY","production_authorized":False},status_code=413)
        chunks.extend(chunk)
    status,result=await run_in_threadpool(novashop_dispatch,request.url.path,request.headers.get("authorization"),bytes(chunks))
    return JSONResponse(result,status_code=status)

@app.get(NOVASHOP_READ+"{admission_id}",include_in_schema=False)
async def novashop_read(admission_id:str,request:Request):
    status,result=await run_in_threadpool(novashop_dispatch,NOVASHOP_READ+admission_id,request.headers.get("authorization"),b"")
    return JSONResponse(result,status_code=status)
