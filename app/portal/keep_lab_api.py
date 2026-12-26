"""Opt-in LAB router factory; never mounted by default or shared with Core tokens."""
import hmac
from fastapi import APIRouter, Header, HTTPException, Request
from fastapi.responses import JSONResponse
from keep_connector_config import validate_catalog, public_catalog
from keep_connector_repository import read_catalog, replace_catalog

def build_router(*, tenant, token):
    validate_catalog([],tenant=tenant)
    if type(token) is not str or not 32<=len(token)<=256 or not token.isascii() or not token.isalnum():
        raise ValueError("invalid dedicated LAB credential")
    router=APIRouter(prefix="/api/v1/lab/connectors/keep")
    def authorize(header):
        if not header or not hmac.compare_digest(header.encode(),("Bearer "+token).encode()):
            raise HTTPException(401,"unauthorized",headers={"Cache-Control":"no-store"})
    def response(data):
        return JSONResponse(data,headers={"Cache-Control":"no-store"})
    async def parse(request):
        body=bytearray()
        async for chunk in request.stream():
            if len(body)+len(chunk)>65536:
                raise HTTPException(413,"catalog too large")
            body.extend(chunk)
        import json
        try:
            return validate_catalog(json.loads(body),tenant=tenant)
        except (ValueError,TypeError,PermissionError,RecursionError):
            raise HTTPException(400,"invalid catalog") from None
    @router.get("")
    def read(authorization: str | None=Header(default=None)):
        authorize(authorization)
        return response(read_catalog(tenant=tenant))
    @router.put("")
    async def replace(request: Request,authorization: str | None=Header(default=None)):
        authorize(authorization)
        configs=await parse(request)
        from starlette.concurrency import run_in_threadpool
        return response(await run_in_threadpool(replace_catalog,configs,tenant=tenant))
    @router.post("/validate")
    async def check(request: Request,authorization: str | None=Header(default=None)):
        authorize(authorization)
        return response(public_catalog(await parse(request),tenant=tenant))
    return router
