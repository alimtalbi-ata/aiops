"""Loopback aliases and expiring GAMMA status for the upgraded Enterprise LAB."""
import argparse
import asyncio
from datetime import datetime, timezone
from functools import partial
import http.client
import os
from pathlib import Path
import re
import sys
from time import monotonic

from gamma_v2_upgrade_inventory import enterprise
from gamma_v2_upgrade_live import PROJECT
from gamma_v2_upgrade_plan import admitted, PINS, CHANGED_ACTIVE
from gamma_v2_upgrade_preflight import reconcile
from gamma_v2_upgrade_continuity import mount_identity
from gamma_v2_upgrade_restore import docker

HOST = "127.0.0.1"
PORTS = {"gamma": 18080, "glpi": 18081, "grafana": 18083, "prometheus": 18084,
         "alertmanager": 18085, "temporal-ui": 18086, "n8n": 18087}
INNER = {"grafana": 3000, "prometheus": 9090, "alertmanager": 9093, "temporal-ui": 8080}
NODE = """const s=require('net').connect(5678,'127.0.0.1');
s.on('error',()=>process.exit(1));s.on('close',()=>process.exit());
process.stdin.pipe(s);s.pipe(process.stdout);"""

def endpoint(binding):
    match = re.fullmatch(r"127[.]0[.]0[.]1:([1-9][0-9]{0,4})", binding)
    if not match or int(match[1]) > 65535 or int(match[1]) in PORTS.values():
        raise ValueError("invalid or recursive console mapping")
    return int(match[1])

def snapshot(source):
    states = {"core":"HEALTHY", "glpi":"RUNNING_UNVERIFIED_HTTP",
              "observability":"RUNNING_UNVERIFIED_HTTP", "n8n":"RUNNING_UNVERIFIED_WORKFLOW",
              "mattermost":"NOT_ENABLED"}
    return dict(classification="V3_ENTERPRISE_LAB_STATUS_ONLY", project=PROJECT,
                source_sha=source, base_ready=True, production_authorized=False,
                functional_qualification=False, modules={k:dict(state=v) for k,v in states.items()},
                consoles={k:dict(url=f"http://{HOST}:{v}", http_verified=False)
                          for k,v in PORTS.items() if k != "n8n"})

def refresh(target):
    from enterprise_status_publish import publish
    started, stamp = monotonic(), datetime.now(timezone.utc)
    source, images = admitted(target, PINS / "gamma-status-v2-8fd050c6.json")
    live = enterprise(PROJECT)
    mount_identity(live)
    reconcile(images, {"changed": sorted(CHANGED_ACTIVE)}, live)
    rows = live["services"]
    for role, port in (("gamma", 18080), ("glpi", 80)):
        if docker("port", rows[role]["id"], str(port)+"/tcp") != f"{HOST}:{PORTS[role]}":
            raise ValueError("unexpected fixed port")
    for role, port in INNER.items():
        endpoint(docker("port", rows[role]["id"], str(port)+"/tcp"))
    if docker("ps", "-aq", "--filter", "label=com.docker.compose.project="+PROJECT+"-mattermost"):
        raise ValueError("unexpected Mattermost project")
    data = snapshot(source)
    publish(target, PROJECT, collector=lambda *_: (data, rows["gamma"]["id"], live["daemon"], stamp, started))
    conn = http.client.HTTPConnection(HOST, 18080, timeout=8)
    try:
        conn.request("GET", "/enterprise/status", headers={"Accept":"text/html"})
        response = conn.getresponse()
        html = response.read(65536)
        if response.status != 200 or any(v["url"].encode() not in html for v in data["consoles"].values()):
            raise ValueError("GAMMA rejected console links")
    finally:
        conn.close()
    return {k: rows[k]["id"] for k in (*INNER, "n8n")}

async def pipe(reader, writer):
    while chunk := await reader.read(65536):
        writer.write(chunk)
        await writer.drain()

async def relay(role, ids, slots, client, output):
    backend = process = None
    tasks = []
    try:
        if role not in ids or slots.locked():
            return
        async with slots:
            cid = ids[role]
            if role == "n8n":
                runtime = "/run/user/" + str(os.getuid())
                process = await asyncio.create_subprocess_exec(
                    "docker", "--host", "unix://"+runtime+"/docker.sock", "exec", "-i", cid,
                    "node", "-e", NODE, stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.DEVNULL,
                    env={"PATH":os.environ["PATH"], "HOME":os.environ["HOME"], "XDG_RUNTIME_DIR":runtime})
                upstream, backend = process.stdout, process.stdin
            else:
                port = endpoint(await asyncio.to_thread(docker, "port", cid, str(INNER[role])+"/tcp"))
                upstream, backend = await asyncio.open_connection(HOST, port)
            tasks = [asyncio.create_task(pipe(client, backend)), asyncio.create_task(pipe(upstream, output))]
            await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED, timeout=3600)
    except Exception as exc:
        print(role, type(exc).__name__, file=sys.stderr, flush=True)
    finally:
        for task in tasks:
            task.cancel()
        if backend:
            backend.close()
        output.close()
        await asyncio.gather(*tasks, return_exceptions=True)
        if process and process.returncode is None:
            try:
                await asyncio.wait_for(process.wait(), 3)
            except asyncio.TimeoutError:
                process.kill()
                await process.wait()

async def serve(target):
    ids, servers = {}, []
    try:
        for role in (*INNER, "n8n"):
            handler = partial(relay, role, ids, asyncio.Semaphore(8 if role == "n8n" else 32))
            servers.append(await asyncio.start_server(handler, HOST, PORTS[role]))
        while True:
            try:
                new = await asyncio.to_thread(refresh, target)
                ids.update(new)
                print("GAMMA links refreshed", flush=True)
            except Exception as exc:
                ids.clear()
                print("Refresh failed:", type(exc).__name__,
                      str(exc) if isinstance(exc, ValueError) else "", file=sys.stderr, flush=True)
                await asyncio.sleep(30)
                continue
            await asyncio.sleep(120)
    finally:
        for server in servers:
            server.close()

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", type=Path)
    parser.add_argument("--authorized-lab", action="store_true", required=True)
    asyncio.run(serve(parser.parse_args().target.absolute()))
