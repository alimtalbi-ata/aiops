"""Opt-in, role-separated transport for the isolated E32 cache journal."""
import hmac
import json
import os

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from .e32_cache_admission import E32CacheAdmissionJournal, PROFILE
from .lab_authority import e32_cache_readers, e32_owner_preflight_reader, private_connect
from .lab_autonomy import matches

ISSUE = "/internal/e32-cache/issue"
CONSUME = "/internal/e32-cache/consume"
ISSUER = "V3_E32_CACHE_ISSUER_TOKEN"
CONSUMER = "V3_E32_CACHE_CONSUMER_TOKEN"
OWNER_READ = "V3_DEPENDENCY_POLICY_READBACK_TOKEN"
DENIED = {"operational_decision": "DENY", "production_authorized": False}
router = APIRouter()


def enabled(env):
    return (env.get("AIOPS_LAB_AUTONOMY_PROFILE") == PROFILE
            and env.get("AIOPS_V3_E32_CACHE_ADMISSION") == "1"
            and env.get("AIOPS_V3_E32_POLICY_READBACK") == "1")


def role_tokens(env):
    values = tuple(env.get(k, "") for k in (ISSUER, CONSUMER, OWNER_READ))
    internal = env.get("AIOPS_INTERNAL_TOKEN", "")
    if (not all(matches(v, r"[a-f0-9]{64}") for v in values)
            or len(set(values)) != 3 or not 32 <= len(internal) <= 256
            or any(not 33 <= ord(c) <= 126 for c in internal)
            or internal in values
            or any(env.get(k) in values for k in (
                "V3_DEPENDENCY_ACTIVITY_TOKEN", "V3_DEPENDENCY_READBACK_TOKEN",
                "V3_LAB_POLICY_ISSUER_TOKEN", "V3_LAB_POLICY_CONSUMER_TOKEN",
                "V3_CAPACITY_ISSUER_TOKEN", "V3_CAPACITY_CONSUMER_TOKEN"))):
        raise ValueError("distinct disposable E32 role credentials required")
    return values[:2]


def build_journal(env):
    return E32CacheAdmissionJournal(private_connect, e32_owner_preflight_reader(env=env),
                                   enabled=lambda: enabled(env), readers=e32_cache_readers(env=env))


def _no_duplicates(items):
    result = {}
    for key, value in items:
        if key in result:
            raise ValueError("duplicate key")
        result[key] = value
    return result


def dispatch_e32(path, authorization, raw, *, env=None, factory=build_journal):
    env = os.environ if env is None else env
    if path not in (ISSUE, CONSUME) or not enabled(env):
        return 404, DENIED.copy()
    try:
        issuer, consumer = role_tokens(env)
    except (ValueError, TypeError):
        return 503, DENIED.copy()
    token = issuer if path == ISSUE else consumer
    if not (isinstance(authorization, str) and authorization.isascii()
            and hmac.compare_digest(authorization, "Bearer " + token)):
        return 401, DENIED.copy()
    if type(raw) is not bytes or not 0 < len(raw) <= 4096:
        return 422, DENIED.copy()
    try:
        body = json.loads(raw, object_pairs_hook=_no_duplicates)
    except (ValueError, RecursionError):
        return 422, DENIED.copy()
    if type(body) is not dict:
        return 422, DENIED.copy()
    if path == ISSUE:
        valid = set(body) == {"review_id"} and matches(body["review_id"], r"PAI-[a-f0-9]{32}")
    else:
        valid = (set(body) == {"admission_id", "admission_sha256", "workflow_id"}
                 and matches(body["admission_id"], r"LAB-[a-f0-9]{32}")
                 and matches(body["admission_sha256"], r"[a-f0-9]{64}")
                 and matches(body["workflow_id"], r"RUN-[A-F0-9]{16}"))
    if not valid:
        return 422, DENIED.copy()
    try:
        journal = factory(env)
        if path == ISSUE:
            return 200, journal.issue(**body)
        return 200, journal.consume(**body)
    except Exception:
        # Never pass a private exception or claim an action ran.
        return 409, DENIED.copy()


@router.post(ISSUE, include_in_schema=False)
@router.post(CONSUME, include_in_schema=False)
async def e32_cache_admission(request: Request):
    if not enabled(os.environ):
        return JSONResponse(DENIED, status_code=404)
    if request.headers.get("content-type") != "application/json":
        return JSONResponse(DENIED, status_code=415)
    headers = request.headers.getlist("authorization")
    authorization = headers[0] if len(headers) == 1 else None
    chunks = bytearray()
    async for chunk in request.stream():
        if len(chunks) + len(chunk) > 4096:
            return JSONResponse(DENIED, status_code=413)
        chunks.extend(chunk)
    status, result = await run_in_threadpool(dispatch_e32, request.url.path, authorization, bytes(chunks))
    return JSONResponse(result, status_code=status)
