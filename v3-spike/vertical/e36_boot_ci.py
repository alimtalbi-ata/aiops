"""Exercise the packaged launcher offline in a disposable CI container."""
from http.client import HTTPConnection
import json
import os
import secrets
import subprocess
import sys
import time


def get(path):
    client = HTTPConnection("127.0.0.1", 18080, timeout=4)
    try:
        client.request("GET", path)
        reply = client.getresponse()
        if reply.status != 200:
            raise RuntimeError(f"{path} HTTP {reply.status}")
        return reply.read(2_000_000)
    finally:
        client.close()


def main():
    env = dict(os.environ, AIOPS_INTERNAL_TOKEN=secrets.token_hex(32),
               AIOPS_V3_GAMMA_CONTAINER_LAB="1", AIOPS_V3_GAMMA_DGX_LAB="1",
               AIOPS_V3_GAMMA_DGX_FALLBACK_LAB="1",
               AIOPS_V3_GAMMA_DGX_LOCAL_PROFILE="qwen35-9b-shared")
    process = subprocess.Popen([sys.executable, "-B", "/lab/gamma-container.py"], env=env)
    try:
        deadline = time.monotonic() + 30
        while process.poll() is None and time.monotonic() < deadline:
            try:
                status = json.loads(get("/api/v1/ai-runtime/status"))
                break
            except ConnectionRefusedError:
                time.sleep(0.2)
        else:
            raise RuntimeError("GAMMA did not start")
        if not (status["enabled"] is True and status["dgx_routing"]["enabled"] is True
                and status["production_authorized"] is False
                and status["operational_decision"] == "DENY"):
            raise RuntimeError("unexpected runtime policy or routing")
        page = get("/")
        if b"<html" not in page.lower() or env["AIOPS_INTERNAL_TOKEN"].encode() in page:
            raise RuntimeError("invalid GAMMA page")
        print("E36_GAMMA_OFFLINE_BOOT_PASS")
    finally:
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


if __name__ == "__main__":
    main()
