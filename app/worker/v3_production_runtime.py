"""Separate production Worker runtime bootstrap contract.

No LAB workflow is registered or submitted by this module. The production
executor must be wired to approved, tenant-scoped activities before enabling
mutating operations. This is intentionally a read-only readiness surface.
"""
import asyncio
import os
import uuid
from dataclasses import dataclass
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

@activity.defn(name="v3_production_readiness_probe")
async def production_readiness_probe(deployment_id: str) -> dict:
    if deployment_id != settings()["deployment_id"]:
        raise ValueError("foreign deployment")
    return {"deployment_id": deployment_id, "classification": "READ_ONLY",
            "remediation_attempts": 0}


QUEUE = "aiops-v3-production-readiness"


@dataclass(frozen=True)
class ReadinessSession:
    client: Client
    worker: Worker
    config: dict


_session: ReadinessSession | None = None


async def run_readiness_worker() -> None:
    global _session
    config = settings()
    identity = "readiness-" + uuid.uuid4().hex
    client = await Client.connect(config["temporal_address"], tls=TLSConfig(), identity=identity)
    worker = Worker(
        client, task_queue=QUEUE, identity=identity,
        workflows=[ProductionReadinessWorkflow],
        activities=[production_readiness_probe],
    )
    session = ReadinessSession(client, worker, config)
    _session = session
    try:
        await worker.run()
    finally:
        if _session is session:
            _session = None


async def _own_pollers(client, kind):
    result = await client.workflow_service.describe_task_queue(
        DescribeTaskQueueRequest(
            namespace=client.namespace, task_queue=TaskQueue(name=QUEUE), task_queue_type=kind,
        )
    )
    return sum(p.identity == client.identity for p in result.pollers)


@app.get("/health")
async def health():
    session = _session
    if session is None or not session.worker.is_running:
        raise HTTPException(503, "Local readiness worker unavailable")
    try:
        config = settings()
        if session.config != config:
            raise ValueError("configuration changed")
        client = session.client
        # The Compose healthcheck has a five-second HTTP deadline.
        healthy, workflows, activities = await asyncio.wait_for(asyncio.gather(
            client.service_client.check_health(),
            _own_pollers(client, TaskQueueType.TASK_QUEUE_TYPE_WORKFLOW),
            _own_pollers(client, TaskQueueType.TASK_QUEUE_TYPE_ACTIVITY),
        ), timeout=4)
    except Exception:
        raise HTTPException(503, "Temporal readiness unavailable") from None
    if (not healthy or not workflows or not activities or session is not _session
            or not session.worker.is_running):
        raise HTTPException(503, "Local readiness pollers unavailable")
    return {"status": "ok", "environment": "PRODUCTION",
            "deployment_id": config["deployment_id"], "temporal_connected": True,
            "execution_enabled": False, "workflows_registered": True,
            "workflow_pollers": workflows, "activity_pollers": activities,
            "classification": "PRODUCTION_READ_ONLY_BOOTSTRAP"}
