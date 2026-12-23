"""Opt-in browser router; disabled connector catalogue only."""
import hmac
import json
from fastapi import APIRouter, Request, HTTPException
from fastapi.responses import JSONResponse
from portal.oidc_session import _config, _session_from_cookie
from portal.keep_connector_permission import check_permission
from portal.keep_connector_grant_source import read_grant
from portal.keep_lab_gateway import request_catalog

def build_router(*, tenant, token, bindings=None):
    router=APIRouter(prefix="/api/portal/lab/keep")
    def authorize(request,operation):
        scope=check_permission(request,operation=operation,read_grant=read_grant)
        if scope is None or scope.tenant!=tenant:
            raise HTTPException(403,"permission denied",headers={"Cache-Control":"no-store"})
    def origin(request):
        try:
            if len(request.headers.getlist("origin")) != 1:
                raise ValueError("ambiguous origin")
            expected=_config().origin
            valid=hmac.compare_digest(request.headers.get("origin","").encode(),expected.encode())
        except Exception:
            valid=False
        if not valid:
            raise HTTPException(403,"origin denied")
    def call(operation,configs=None):
        try:
            return JSONResponse(request_catalog(tenant=tenant,token=token,operation=operation,configs=configs),
                                headers={"Cache-Control":"no-store"})
        except Exception:
            raise HTTPException(503,"catalogue unavailable") from None
    @router.get("")
    def read(request: Request):
        authorize(request,"read")
        return call("read")
    @router.post("/validate")
    async def validate(request: Request):
        origin(request)
        authorize(request,"validate")
        raw=bytearray()
        async for chunk in request.stream():
            if len(raw)+len(chunk)>65536:
                raise HTTPException(413,"catalogue too large")
            raw.extend(chunk)
        try:
            configs=json.loads(raw)
            from keep_connector_config import validate_catalog
            configs=validate_catalog(configs,tenant=tenant)
        except (ValueError,TypeError,PermissionError,RecursionError):
            raise HTTPException(400,"invalid catalogue") from None
        from starlette.concurrency import run_in_threadpool
        def authorized_call():
            authorize(request,"validate")
            return call("validate",configs)
        return await run_in_threadpool(authorized_call)
    @router.put("")
    async def replace(request: Request):
        origin(request)
        authorize(request,"replace")
        raw=bytearray()
        async for chunk in request.stream():
            if len(raw)+len(chunk)>65536:
                raise HTTPException(413,"catalogue too large")
            raw.extend(chunk)
        try:
            from keep_connector_config import validate_catalog
            if bindings is None:
                raise HTTPException(403,"server reference inventory unavailable")
            from portal.keep_secret_bindings import resolve_drafts
            configs=resolve_drafts(json.loads(raw),tenant=tenant,bindings=bindings)
        except (ValueError,TypeError,PermissionError,RecursionError):
            raise HTTPException(400,"invalid catalogue") from None
        def write():
            from portal.keep_authorized_write import replace_authorized
            session=_session_from_cookie(request)
            scope=check_permission(request,operation="replace",read_grant=read_grant)
            if session is None or scope is None or scope.tenant!=tenant:
                raise HTTPException(403,"permission denied")
            try:
                result=replace_authorized(configs,scope=scope,
                    session_is_current=lambda:_session_from_cookie(request) is session)
            except PermissionError:
                raise HTTPException(403,"permission denied") from None
            except Exception:
                raise HTTPException(503,"catalogue unavailable") from None
            return JSONResponse(result,headers={"Cache-Control":"no-store"})
        from starlette.concurrency import run_in_threadpool
        return await run_in_threadpool(write)
    return router
