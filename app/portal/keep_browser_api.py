"""Opt-in browser router; disabled connector catalogue only."""
import hmac
import json
import re
from portal.keep_authorized_write import catalogue_revision, CatalogueConflict
from fastapi import APIRouter, Request, HTTPException
from fastapi.responses import JSONResponse
from portal.oidc_session import _config, _session_from_cookie
from portal.keep_connector_permission import check_permission
from portal.keep_connector_grant_source import read_grant
from portal.keep_lab_gateway import request_catalog

def build_router(*, tenant, token, bindings=None, lifecycle_store=None):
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
            result=request_catalog(tenant=tenant,token=token,operation=operation,configs=configs)
            headers={"Cache-Control":"no-store"}
            if operation=="read": headers["ETag"]='"'+catalogue_revision(result)+'"'
            return JSONResponse(result,headers=headers)
        except Exception:
            raise HTTPException(503,"catalogue unavailable") from None
    @router.get("")
    def read(request: Request):
        authorize(request,"read")
        return call("read")
    @router.get("/lifecycle")
    def lifecycle_scopes(request: Request):
        authorize(request,"read")
        if lifecycle_store is None:
            raise HTTPException(404,"lifecycle unavailable")
        try:
            from keep_atomic_queue import list_lifecycle_scopes
            result=list_lifecycle_scopes(lifecycle_store,tenant=tenant)
        except ValueError:
            raise HTTPException(400,"invalid lifecycle evidence") from None
        except Exception:
            raise HTTPException(503,"lifecycle unavailable") from None
        authorize(request,"read")
        return JSONResponse(result,headers={"Cache-Control":"no-store"})
    @router.get("/lifecycle/{instance}/{ci}")
    def lifecycle_catalogue(request: Request, instance: str, ci: str):
        authorize(request,"read")
        if lifecycle_store is None:
            raise HTTPException(404,"lifecycle unavailable")
        try:
            from keep_atomic_queue import list_lifecycles
            result=list_lifecycles(lifecycle_store,tenant=tenant,instance=instance,ci=ci)
        except ValueError:
            raise HTTPException(400,"invalid lifecycle scope or evidence") from None
        except Exception:
            raise HTTPException(503,"lifecycle unavailable") from None
        authorize(request,"read")
        return JSONResponse(result,headers={"Cache-Control":"no-store"})
    @router.get("/lifecycle/{instance}/{ci}/{lifecycle_id}")
    def lifecycle(request: Request, instance: str, ci: str, lifecycle_id: str):
        authorize(request,"read")
        if lifecycle_store is None:
            raise HTTPException(404,"lifecycle unavailable")
        try:
            from keep_atomic_queue import reconstruct_lifecycle
            result=reconstruct_lifecycle(lifecycle_store,tenant=tenant,instance=instance,ci=ci,lifecycle_id=lifecycle_id)
        except ValueError:
            raise HTTPException(400,"invalid lifecycle or evidence") from None
        except Exception:
            raise HTTPException(503,"lifecycle unavailable") from None
        authorize(request,"read")
        return JSONResponse(result,headers={"Cache-Control":"no-store"})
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
    @router.post("/diagnose")
    async def diagnose(request: Request):
        """Configuration-only check: no secret resolution or outbound connection."""
        origin(request)
        authorize(request,"validate")
        raw=bytearray()
        async for chunk in request.stream():
            if len(raw)+len(chunk)>65536:
                raise HTTPException(413,"catalogue too large")
            raw.extend(chunk)
        if bindings is None:
            raise HTTPException(403,"server reference inventory unavailable")
        try:
            from portal.keep_secret_bindings import resolve_drafts
            configs=resolve_drafts(json.loads(raw),tenant=tenant,bindings=bindings)
        except (ValueError,TypeError,PermissionError,RecursionError):
            raise HTTPException(400,"invalid or unprovisioned catalogue") from None
        from starlette.concurrency import run_in_threadpool
        def checked():
            authorize(request,"validate")
            return JSONResponse({"items":[{"instance":c["instance"],"provider":c["provider"],
                "configuration":"VALID","reference_binding":"PRESENT","secret_resolution":"NOT_TESTED",
                "connectivity":"NOT_TESTED","enabled":False} for c in configs],
                "production_authorized":False},headers={"Cache-Control":"no-store"})
        return await run_in_threadpool(checked)
    @router.put("")
    async def replace(request: Request):
        origin(request)
        authorize(request,"replace")
        revisions=request.headers.getlist("if-match")
        if len(revisions)!=1 or re.fullmatch(r'"[0-9a-f]{64}"',revisions[0]) is None:
            raise HTTPException(428,"catalogue revision required")
        revision=revisions[0][1:-1]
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
                    session_is_current=lambda:_session_from_cookie(request) is session,expected_revision=revision)
            except CatalogueConflict:
                raise HTTPException(409,"catalogue changed; refresh required") from None
            except PermissionError:
                raise HTTPException(403,"permission denied") from None
            except Exception:
                raise HTTPException(503,"catalogue unavailable") from None
            return JSONResponse(result,headers={"Cache-Control":"no-store"})
        from starlette.concurrency import run_in_threadpool
        return await run_in_threadpool(write)
    return router
