"""Loopback-only smoke with an ephemeral Temporal server and a test TLS frontend."""
import asyncio
from contextlib import asynccontextmanager
from datetime import timedelta
import json
import os
from pathlib import Path
import secrets
import ssl
import sys
import tempfile
import uuid

from fastapi import HTTPException
from temporalio.api.enums.v1 import EventType
from temporalio.client import Client
from temporalio.common import RetryPolicy, WorkflowIDReusePolicy
from temporalio.service import TLSConfig
from temporalio.testing import WorkflowEnvironment

from worker import v3_production_runtime as runtime
from worker.v3_production_workflow import ProductionReadinessWorkflow


async def pipe(reader, writer):
    try:
        while data := await reader.read(65536):
            writer.write(data)
            await writer.drain()
    except (ConnectionError, ssl.SSLError):
        pass
    finally:
        writer.close()


@asynccontextmanager
async def tls_frontend(port, directory):
    clients = set()

    async def proxy(reader, writer):
        clients.add(writer)
        source, target = await asyncio.open_connection("127.0.0.1", port)
        await asyncio.gather(pipe(reader, target), pipe(source, writer))

    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.set_alpn_protocols(["h2"])
    with tempfile.NamedTemporaryFile() as key:
        key.write(sys.stdin.buffer.read(8192))
        key.flush()
        context.load_cert_chain(directory / "server.crt", key.name)
    async with await asyncio.start_server(proxy, "127.0.0.1", 0, ssl=context) as server:
        try:
            yield "127.0.0.1:" + str(server.sockets[0].getsockname()[1])
        finally:
            server.close()
            for writer in clients:
                writer.transport.abort()


async def probe(address, directory):
    deployment = "isolated-" + uuid.uuid4().hex
    os.environ.update(AIOPS_V3_ENVIRONMENT="PRODUCTION", AIOPS_V3_DEPLOYMENT_ID=deployment,
                      CORE_URL="https://core.example.invalid", TEMPORAL_ADDRESS=address,
                      AIOPS_V3_TEMPORAL_TLS="1", AIOPS_INTERNAL_TOKEN=secrets.token_hex(32),
                      SSL_CERT_FILE=str(directory / "ca.crt"))
    client = await Client.connect(address, tls=TLSConfig())
    task = asyncio.create_task(runtime.run_readiness_worker())
    try:
        async with asyncio.timeout(15):
            while True:
                if task.done():
                    await task
                    raise RuntimeError("readiness Worker exited")
                try:
                    health = await runtime.health()
                    break
                except HTTPException:
                    await asyncio.sleep(.2)
        assert health["execution_enabled"] is False
        assert health["workflow_pollers"] > 0 and health["activity_pollers"] > 0
        handle = await client.start_workflow(
            ProductionReadinessWorkflow.run, deployment, id="probe-" + uuid.uuid4().hex,
            task_queue=runtime.QUEUE, execution_timeout=timedelta(seconds=30),
            retry_policy=RetryPolicy(maximum_attempts=1),
            id_reuse_policy=WorkflowIDReusePolicy.REJECT_DUPLICATE,
        )
        result = await asyncio.wait_for(handle.result(), timeout=33)
        assert result == dict(deployment_id=deployment, execution_enabled=False, remediation_attempts=0,
                              probe=dict(deployment_id=deployment, classification="READ_ONLY",
                                         remediation_attempts=0))
        history = await handle.fetch_history()
        scheduled, = [e.activity_task_scheduled_event_attributes for e in history.events
                      if e.event_type == EventType.EVENT_TYPE_ACTIVITY_TASK_SCHEDULED]
        active, = [e.activity_task_started_event_attributes for e in history.events
                   if e.event_type == EventType.EVENT_TYPE_ACTIVITY_TASK_STARTED]
        assert scheduled.activity_type.name == "v3_production_readiness_probe"
        assert scheduled.retry_policy.maximum_attempts == active.attempt == 1
        assert history.events[-1].event_type == EventType.EVENT_TYPE_WORKFLOW_EXECUTION_COMPLETED
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
    try:
        await runtime.health()
    except HTTPException as error:
        assert error.status_code == 503
    else:
        raise AssertionError("stale pollers reported healthy after shutdown")
    print("READINESS_RECEIPT " + json.dumps(dict(
        scope="ISOLATED_READ_ONLY_TLS", temporal_run_id=handle.first_execution_run_id,
        history_events=len(history.events), activity_attempt=active.attempt,
        workflow_pollers=health["workflow_pollers"], activity_pollers=health["activity_pollers"],
        stopped_http_status=503, production_authorized=False, remediation_attempts=0,
    ), sort_keys=True), flush=True)


async def main(directory):
    async with await WorkflowEnvironment.start_local(dev_server_existing_path=str(directory / "temporal")) as env:
        port = int(env.client.service_client.config.target_host.rsplit(":", 1)[1])
        async with tls_frontend(port, directory) as address:
            await probe(address, directory)


if __name__ == "__main__":
    asyncio.run(asyncio.wait_for(main(Path(sys.argv[1]).resolve()), timeout=65))
