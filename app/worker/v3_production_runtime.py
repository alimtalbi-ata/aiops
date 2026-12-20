"""Separate production Worker runtime bootstrap contract.

No LAB workflow is registered or submitted by this module. The production
executor must be wired to approved, tenant-scoped activities before enabling
mutating operations. This is intentionally a read-only readiness surface.
"""
import asyncio
import ipaddress
import os
import re
from urllib.parse import urlsplit
from fastapi import FastAPI, HTTPException
from temporalio.client import Client
from temporalio.service import TLSConfig
from temporalio import activity
from temporalio.worker import Worker
from temporalio.api.workflowservice.v1 import DescribeTaskQueueRequest
from temporalio.api.taskqueue.v1 import TaskQueue
from temporalio.api.enums.v1 import TaskQueueType
from worker.v3_production_workflow import ProductionReadinessWorkflow

app=FastAPI(title="AIOps V3 production Worker readiness")
_REQUIRED=("AIOPS_V3_ENVIRONMENT","AIOPS_V3_DEPLOYMENT_ID","CORE_URL",
           "TEMPORAL_ADDRESS","AIOPS_INTERNAL_TOKEN")

def settings(environ=None):
    env=os.environ if environ is None else environ
    if any(not env.get(k) for k in _REQUIRED):
        raise ValueError("missing production runtime configuration")
    if not 1 <= len(env["AIOPS_V3_DEPLOYMENT_ID"]) <= 128 or env["AIOPS_V3_DEPLOYMENT_ID"].strip() != env["AIOPS_V3_DEPLOYMENT_ID"]:\n        raise ValueError("invalid production deployment identifier")\n    if env["AIOPS_V3_ENVIRONMENT"]!="PRODUCTION":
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
    if (not sep or not host or not port.isascii() or not port.isdecimal() or
            not 1 <= int(port) <= 65535 or
            any(char.isspace() for char in temporal) or
            any(char in temporal for char in ("/", "@", "?", "#", "\\")) or
            (host.startswith("[") != host.endswith("]")) or
            (":" in host and not (host.startswith("[") and host.endswith("]")))):
        raise ValueError("invalid production Temporal endpoint")
    if host.startswith("[") and host.endswith("]"):
        try:
            ipaddress.IPv6Address(host[1:-1])
        except ValueError as exc:
            raise ValueError("invalid production Temporal IPv6 endpoint") from exc
    elif (any(char in host for char in "[]") or len(host) > 253 or
          any(len(label) > 63 or not re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?", label)
              for label in host.split("."))):
        raise ValueError("invalid production Temporal host")
    if env.get("AIOPS_V3_TEMPORAL_TLS") != "1":
        raise ValueError("production Temporal TLS must be explicitly enabled")
    return {"environment":"PRODUCTION","deployment_id":env["AIOPS_V3_DEPLOYMENT_ID"],
            "core_url":env["CORE_URL"],"temporal_address":env["TEMPORAL_ADDRESS"]}

@activity.defn(name="v3_production_readiness_probe")
async def production_readiness_probe(deployment_id: str) -> dict:
    if deployment_id != settings()["deployment_id"]:
        raise ValueError("foreign deployment")
    return {"deployment_id": deployment_id, "classification": "READ_ONLY",
            "remediation_attempts": 0}


async def run_readiness_worker() -> None:
    config = settings()
    client = await asyncio.wait_for(Client.connect(config["temporal_address"], tls=TLSConfig()), timeout=10)
    worker = Worker(
        client, task_queue="aiops-v3-production-readiness",
        workflows=[ProductionReadinessWorkflow],
        activities=[production_readiness_probe],
    )
    await worker.run()


@app.get("/health")
async def health():
    try:
        config=settings()
    except ValueError:
        raise HTTPException(503,"Production runtime configuration unavailable")
    try:
        client=await asyncio.wait_for(Client.connect(config["temporal_address"], tls=TLSConfig()), timeout=5)
        healthy=await asyncio.wait_for(client.service_client.check_health(), timeout=3)
    except Exception:
        raise HTTPException(503,"Production Temporal unavailable")
    if not healthy:
        raise HTTPException(503,"Production Temporal unhealthy")

    async def count_pollers(queue_type):
        try:
            queue = await asyncio.wait_for(client.workflow_service.describe_task_queue(
                DescribeTaskQueueRequest(
                    namespace=client.namespace,
                    task_queue=TaskQueue(name="aiops-v3-production-readiness"),
                    task_queue_type=queue_type,
                )
            ), timeout=3)
            return len(queue.pollers)
        except Exception:
            raise HTTPException(503, "Production readiness task queue unavailable")

    pollers = await count_pollers(TaskQueueType.TASK_QUEUE_TYPE_WORKFLOW)
    if pollers < 1:
        raise HTTPException(503, "Production readiness worker not polling")
    activity_pollers = await count_pollers(TaskQueueType.TASK_QUEUE_TYPE_ACTIVITY)
    if activity_pollers < 1:
        raise HTTPException(503, "Production readiness activity not polling")
    return {"status":"ok","environment":"PRODUCTION",
            "deployment_id":config["deployment_id"],"temporal_connected":True,
            "execution_enabled":False,"workflows_registered":True,
            "workflow_pollers":pollers, "activity_pollers":activity_pollers,
            "classification":"PRODUCTION_READ_ONLY_BOOTSTRAP"}
