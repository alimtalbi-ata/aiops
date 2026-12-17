"""Warm only the unchanged E34 instructions before the LAB fault. No incident input."""
import hashlib
import json
import os
import sys
import time
from urllib.request import build_opener, ProxyHandler, Request

from dual_model_advisory import config, e34_system, NoRedirect, strict_json

MODELS = {"ANALYST": "qwen2.5:0.5b-instruct", "CRITIC": "qwen2.5:7b-instruct"}


def request_for(role, port):
    model = MODELS[role]
    provider = config({"endpoint": f"http://127.0.0.1:{port}/v1/chat/completions", "model": model})
    body = {"model": model, "max_tokens": 1, "temperature": 0,
            "messages": [{"role": "system", "content": e34_system(role)},
                         {"role": "user", "content": "Warm-up only. No observation or candidate supplied."}]}
    return Request(provider["endpoint"], data=json.dumps(body).encode(),
                   headers={"Content-Type": "application/json"})


def warm(role, port, client):
    req = request_for(role, port)
    start = time.monotonic_ns()
    with client.open(req, timeout=100) as response:
        raw = response.read(65537)
    if len(raw) > 65536:
        raise ValueError("oversized warm-up response")
    data = strict_json(raw)
    if data.get("model") != MODELS[role] or len(data.get("choices", [])) != 1:
        raise ValueError("wrong warm-up response")
    return dict(model=MODELS[role], role=role, elapsed_ms=(time.monotonic_ns()-start)//1000000,
                system_sha256=hashlib.sha256(e34_system(role).encode()).hexdigest(),
                incident_data=False, used_for_review=False, request_count=1)


if __name__ == "__main__":
    if (os.getenv("RUNNER_ENVIRONMENT") != "github-hosted" or os.getenv("GITHUB_ACTIONS") != "true"
            or os.getenv("NOVASHOP_E34_COMPONENT_FIXTURE") != "0"):
        raise SystemExit("disposable real-model LAB only")
    a, c = sys.argv[1:]
    if int(a) == int(c):
        raise SystemExit("distinct providers required")
    client = build_opener(ProxyHandler({}), NoRedirect())
    print(json.dumps(dict(source_sha=os.environ["GITHUB_SHA"], production_authorized=False,
                          phase="PREFAULT_ONLY", calls=[warm("ANALYST",a,client), warm("CRITIC",c,client)])))
