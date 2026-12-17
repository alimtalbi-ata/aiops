"""Run the production read-only Temporal Worker alongside its health API."""
import asyncio
import uvicorn
from worker.v3_production_runtime import run_readiness_worker, settings


async def main():
    settings()  # fail before opening a listener on invalid configuration
    server = uvicorn.Server(uvicorn.Config(
        "worker.v3_production_runtime:app", host="0.0.0.0", port=815,
        log_level="info",
    ))
    worker = asyncio.create_task(run_readiness_worker())
    api = asyncio.create_task(server.serve())
    done, pending = await asyncio.wait(
        {worker, api}, return_when=asyncio.FIRST_COMPLETED
    )
    for task in pending:
        task.cancel()
    await asyncio.gather(*pending, return_exceptions=True)
    for task in done:
        task.result()


if __name__ == "__main__":
    asyncio.run(main())
