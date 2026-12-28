"""Attach only isolated E36 GAMMA to the existing Enterprise LAB backend."""
import argparse
import inspect
import json
import subprocess
import time
from e36_catalog_path import inside
from dual_model_advisory import DGX_ENDPOINT, DGX_MODEL

TARGET = "aiops-e36-gamma-qualification"
REFERENCE = "v3-lab-enterprise-gamma-1"
BACKEND = "v3-lab-enterprise_backend"
BASE = {"aiops-e36-llm", "v3-lab-enterprise_edge"}
DIGEST = "56671c2ab9385f9cfcb404638e32cd62d88e3501d44822208363c010179a3c90"


def docker(*args, source=None):
    return subprocess.run(["docker", "--context", "rootless", *args], input=source,
                          text=True, check=True, stdout=subprocess.PIPE, timeout=55).stdout.strip()


def networks(cid):
    return json.loads(docker("inspect", "--format", "{{json .NetworkSettings.Networks}}", cid))


def models():
    from http.client import HTTPConnection
    from urllib.parse import urlsplit
    import os

    def get(url):
        u = urlsplit(url)
        conn = HTTPConnection(u.hostname, u.port, timeout=5)
        try:
            conn.request("GET", u.path)
            response = conn.getresponse()
            if response.status != 200:
                raise ValueError(response.status)
            return json.loads(response.read(1048577))
        finally:
            conn.close()

    result = {}
    for key, url in urls.items():
        try:
            data = get(url)
            if key == "dgx":
                result[key] = any(x["id"] == model for x in data["data"])
            elif key == "qwen":
                result[key] = [x["digest"].removeprefix("sha256:") for x in data["models"]
                               if x.get("name") == "qwen3.5:9b"] == [digest]
            else:
                result[key] = (data["enabled"] is True and data["dgx_routing"]["enabled"] is True
                               and data["production_authorized"] is False
                               and data["operational_decision"] == "DENY"
                               and os.getenv("AIOPS_V3_GAMMA_DGX_LOCAL_PROFILE") == "qwen35-9b-shared")
        except Exception as exc:
            result[key] = type(exc).__name__
    print(json.dumps(result))


def probe(cid, extra=False):
    code = "import json\n" + inspect.getsource(inside) + "\ninside()\n"
    if extra:
        urls = dict(dgx=DGX_ENDPOINT.removesuffix("/chat/completions") + "/models",
                    qwen="http://llm-critic:11434/api/tags",
                    runtime="http://127.0.0.1:18080/api/v1/ai-runtime/status")
        code += f"urls={urls!r}\nmodel={DGX_MODEL!r}\ndigest={DIGEST!r}\n"
        code += inspect.getsource(models) + "\nmodels()\n"
    lines = docker("exec", "-i", cid, "python", "-I", "-B", "-", source=code).splitlines()
    result = json.loads(lines[0])
    if extra:
        result.update(json.loads(lines[1]))
    print(cid[:12], result, flush=True)
    return result


def healthy(r):
    return (r.get("dns") == r.get("tcp") == "OK" and r.get("relay") == r.get("gamma") == 200
            and type(r.get("items")) is int and r["items"] == r.get("relay_items"))


def apply(cid, network, attached):
    if not healthy(probe(REFERENCE)):
        raise RuntimeError("Enterprise catalog unavailable")
    added = False
    passed = False
    try:
        if not attached:
            docker("network", "connect", network, cid)
            added = True
        for delay in (0, 2, 4):
            time.sleep(delay)
            r = probe(cid, True)
            if healthy(r) and all(r.get(k) is True for k in ("dgx", "qwen", "runtime")):
                if healthy(probe(REFERENCE)):
                    passed = True
                    print("E36_CATALOG_NETWORK_PASS", "added", added)
                    return
                break
        raise RuntimeError("E36 verification failed")
    finally:
        if added and not passed:
            docker("network", "disconnect", network, cid)
            print("E36_BACKEND_ROLLBACK")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    cid = docker("inspect", "--format", "{{.Id}}", TARGET)
    image = docker("inspect", "--format", "{{.Image}}", cid)
    current = networks(cid)
    backend = networks(REFERENCE)[BACKEND]["NetworkID"]
    if (not image.startswith("sha256:467ab2a2c1c6") or set(current) not in (BASE, BASE | {BACKEND})
            or not backend or (BACKEND in current and current[BACKEND]["NetworkID"] != backend)):
        raise RuntimeError("Unexpected LAB topology")
    if args.apply:
        apply(cid, backend, BACKEND in current)
    else:
        probe(cid, True)


if __name__ == "__main__":
    main()
