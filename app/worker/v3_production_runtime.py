"""Separate production Worker runtime bootstrap contract.

No LAB workflow is registered or submitted by this module. The production
executor must be wired to approved, tenant-scoped activities before enabling
mutating operations. This is intentionally a read-only readiness surface.
"""
import os
from fastapi import FastAPI, HTTPException
from temporalio.client import Client

app=FastAPI(title="AIOps V3 production Worker readiness")
_REQUIRED=("AIOPS_V3_ENVIRONMENT","AIOPS_V3_DEPLOYMENT_ID","CORE_URL",
           "TEMPORAL_ADDRESS","AIOPS_INTERNAL_TOKEN")

def settings(environ=None):
    env=os.environ if environ is None else environ
    if any(not env.get(k) for k in _REQUIRED):
        raise ValueError("missing production runtime configuration")
    if env["AIOPS_V3_ENVIRONMENT"]!="PRODUCTION":
        raise ValueError("explicit production environment required")
    if not env["CORE_URL"].startswith("https://"):
        raise ValueError("production Core must use HTTPS")
    if len(env["AIOPS_INTERNAL_TOKEN"])<32:
        raise ValueError("production service credential required")
    if env["TEMPORAL_ADDRESS"]=="temporal:7233":
        raise ValueError("LAB Temporal address forbidden")
    return {"environment":"PRODUCTION","deployment_id":env["AIOPS_V3_DEPLOYMENT_ID"],
            "core_url":env["CORE_URL"],"temporal_address":env["TEMPORAL_ADDRESS"]}

@app.get("/health")
async def health():
    try:
        config=settings()
    except ValueError:
        raise HTTPException(503,"Production runtime configuration unavailable")
    try:
        client=await Client.connect(config["temporal_address"])
        healthy=await client.service_client.check_health()
    except Exception:
        raise HTTPException(503,"Production Temporal unavailable")
    if not healthy:
        raise HTTPException(503,"Production Temporal unhealthy")
    return {"status":"ok","environment":"PRODUCTION",
            "deployment_id":config["deployment_id"],"temporal_connected":True,
            "execution_enabled":False,"workflows_registered":False,
            "classification":"PRODUCTION_READ_ONLY_BOOTSTRAP"}
