"""Separate production Worker runtime bootstrap contract.

No LAB workflow is registered or submitted by this module. The production
executor must be wired to approved, tenant-scoped activities before enabling
mutating operations. This is intentionally a read-only readiness surface.
"""
import os
from urllib.parse import urlsplit
from fastapi import FastAPI, HTTPException
from temporalio.client import Client
from temporalio.service import TLSConfig

app=FastAPI(title="AIOps V3 production Worker readiness")
_REQUIRED=("AIOPS_V3_ENVIRONMENT","AIOPS_V3_DEPLOYMENT_ID","CORE_URL",
           "TEMPORAL_ADDRESS","AIOPS_INTERNAL_TOKEN")

def settings(environ=None):
    env=os.environ if environ is None else environ
    if any(not env.get(k) for k in _REQUIRED):
        raise ValueError("missing production runtime configuration")
    if env["AIOPS_V3_ENVIRONMENT"]!="PRODUCTION":
        raise ValueError("explicit production environment required")
    try:
        core = urlsplit(env["CORE_URL"])
        core_port = core.port
    except ValueError as exc:
        raise ValueError("invalid production Core URL") from exc
    if (core.scheme != "https" or not core.hostname or core.username or
            core.password or core.query or core.fragment or core.path not in ("", "/")):
        raise ValueError("production Core must be an HTTPS origin")
    if core_port is not None and not 1 <= core_port <= 65535:
        raise ValueError("invalid production Core port")
    if len(env["AIOPS_INTERNAL_TOKEN"])<32:
        raise ValueError("production service credential required")
    temporal = env["TEMPORAL_ADDRESS"]
    if temporal == "temporal:7233":
        raise ValueError("LAB Temporal address forbidden")
    host, sep, port = temporal.rpartition(":")
    if not sep or not host or not port.isascii() or not port.isdecimal() or not 1 <= int(port) <= 65535:
        raise ValueError("invalid production Temporal endpoint")
    if env.get("AIOPS_V3_TEMPORAL_TLS") != "1":
        raise ValueError("production Temporal TLS must be explicitly enabled")
    return {"environment":"PRODUCTION","deployment_id":env["AIOPS_V3_DEPLOYMENT_ID"],
            "core_url":env["CORE_URL"],"temporal_address":env["TEMPORAL_ADDRESS"]}

@app.get("/health")
async def health():
    try:
        config=settings()
    except ValueError:
        raise HTTPException(503,"Production runtime configuration unavailable")
    try:
        client=await Client.connect(config["temporal_address"], tls=TLSConfig())
        healthy=await client.service_client.check_health()
    except Exception:
        raise HTTPException(503,"Production Temporal unavailable")
    if not healthy:
        raise HTTPException(503,"Production Temporal unhealthy")
    return {"status":"ok","environment":"PRODUCTION",
            "deployment_id":config["deployment_id"],"temporal_connected":True,
            "execution_enabled":False,"workflows_registered":False,
            "classification":"PRODUCTION_READ_ONLY_BOOTSTRAP"}
