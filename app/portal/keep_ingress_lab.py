"""Opt-in synthetic ingress for a single server-bound connector; no LIVE route."""
import hmac
import json
import re
from fastapi import APIRouter, Request, HTTPException
from starlette.concurrency import run_in_threadpool
from keep_replay import normalize_native_delivery, native_fingerprint
from keep_atomic_queue import enqueue, admit_resolution

def build_router(*, tenant, instance, domain, ci, token, store, clock, formatter, provider=None):
    if provider not in (None,"prometheus","grafana","zabbix"):
        raise ValueError("unsupported bound provider")
    if not isinstance(token,str) or not re.fullmatch(r"[A-Za-z0-9]{32,256}",token):
        raise ValueError("invalid dedicated ingress token")
    router=APIRouter(prefix="/api/v1/lab/keep-ingress")
    @router.post("",status_code=202)
    async def receive(request: Request):
        auth=request.headers.getlist("authorization")
        if len(auth)!=1 or not hmac.compare_digest(auth[0].encode(),("Bearer "+token).encode()):
            raise HTTPException(401,"authentication required")
        raw=bytearray()
        async for chunk in request.stream():
            if len(raw)+len(chunk)>65536:
                raise HTTPException(413,"payload too large")
            raw.extend(chunk)
        try:
            body=json.loads(raw)
            if type(body) is not dict or set(body)!={"delivery_id","at","native"} or type(body["native"]) is not dict:
                raise ValueError("invalid delivery")
            def admit():
                import copy
                fingerprint=native_fingerprint(provider,body["native"]) if provider is not None else None
                dto=formatter(copy.deepcopy(body["native"]))
                envelope,evidence=normalize_native_delivery(body["native"],dto,tenant=tenant,instance=instance,domain=domain,ci=ci,delivery_id=body["delivery_id"],at=body["at"],provider_fingerprint=fingerprint)
                if dto["status"] == "resolved":
                    observation=admit_resolution(store,envelope,evidence,tenant=tenant,instance=instance,now=clock())
                    return {"observation":observation,"mode":"SYNTHETIC","production_authorized":False}
                batch=enqueue(store,[(envelope,evidence,instance)],tenant=tenant,now=clock())
                return {"batch":batch,"mode":"SYNTHETIC","production_authorized":False}
            result=await run_in_threadpool(admit)
        except (ValueError,TypeError,KeyError,RecursionError):
            raise HTTPException(400,"delivery rejected") from None
        except Exception:
            raise HTTPException(503,"admission unavailable") from None
        return result
    return router
