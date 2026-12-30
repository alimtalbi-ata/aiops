"""Disposable LAB TCP proxy: fixed latency on the first S3 response bytes.
No public/admin port, no arbitrary destination and no traffic modification.
"""
import asyncio

DELAY_SECONDS=0.8
MAX_CONNECTIONS=32
slots=None

async def pump(reader,writer,delay_first=False):
    first=True
    while True:
        chunk=await asyncio.wait_for(reader.read(65536),timeout=10)
        if not chunk: return
        if first and delay_first:
            await asyncio.sleep(DELAY_SECONDS)
        first=False
        writer.write(chunk)
        await asyncio.wait_for(writer.drain(),timeout=5)

async def handle(reader,writer):
    upstream=None
    tasks=[]
    try:
        # Refuse excess concurrent connections instead of building an unbounded queue.
        if slots.locked(): return
        async with slots:
            upstream_reader,upstream=await asyncio.wait_for(asyncio.open_connection("s3",8333),timeout=3)
            tasks=[asyncio.create_task(pump(reader,upstream)),
                   asyncio.create_task(pump(upstream_reader,writer,True))]
            await asyncio.wait(tasks,return_when=asyncio.FIRST_COMPLETED)
    except (OSError,asyncio.TimeoutError):
        pass
    finally:
        for task in tasks: task.cancel()
        if tasks: await asyncio.gather(*tasks,return_exceptions=True)
        for connection in (upstream,writer):
            if connection is not None: connection.close()

async def main():
    global slots
    slots=asyncio.Semaphore(MAX_CONNECTIONS)
    server=await asyncio.start_server(handle,"0.0.0.0",8333,backlog=32)
    async with server: await server.serve_forever()

if __name__=="__main__": asyncio.run(main())
