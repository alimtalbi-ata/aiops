"""Run a synthetic model check from the existing rootless GAMMA container."""
import hashlib
import inspect
import subprocess
from pathlib import Path

import dgx_deadline
import dual_model_advisory as dual
import rag_model_advisory as rag
from dgx_fallback_router import lab_pair

FILES = ("ai_runtime.py", "ai_invocation_ledger.py", "dual_model_advisory.py",
         "rag_model_advisory.py", "dgx_deadline.py", "dgx_circuit_breaker.py",
         "dgx_fallback_router.py", "../kit/gamma-container.py", "http_demo.py")


def probe():
    def get(path):
        url = "http://127.0.0.1:18080/api/v1/" + path
        with build_opener(ProxyHandler({}), NoRedirect()).open(url, timeout=5) as response:
            return strict_json(response.read(1048577))

    root = Path("/lab/vertical")
    ready = True
    for name, expected in hashes.items():
        try:
            actual = hashlib.sha256((root / name).read_bytes()).hexdigest()
            state = "MATCH" if actual == expected else "DIFFERENT"
        except OSError:
            state = "MISSING_OR_UNREADABLE"
        ready &= state == "MATCH"
        print(name, state, flush=True)
    for flag in ("CONTAINER_LAB", "DGX_LAB", "DGX_FALLBACK_LAB"):
        enabled = os.getenv("AIOPS_V3_GAMMA_" + flag) == "1"
        ready &= enabled
        print(flag, enabled, flush=True)
    for path in ("ai-runtime/status", "incident-catalog"):
        try:
            data = InferenceDeadline().run(lambda p=path: get(p), 8)
            if path.endswith("status"):
                ready &= data.get("enabled") is True
            print(path, data.get("enabled") is True if path.endswith("status")
                  else len(data["items"]), flush=True)
        except Exception as exc:
            ready = False
            print(path, type(exc).__name__, flush=True)

    candidate = {"candidate_id": "C001", "evidence_ids": ["E001", "E002"],
                 "reference_context": [], "temporal_order": "DEPENDENCY_OBSERVED_FIRST",
                 "dependency_resource": "lab-db", "dependent_resource": "lab-app"}
    wire = {"classification": "SYNTHETIC_RAG_WIRE_ALIASES_E25",
            "production_authorized": False, "candidates": [candidate]}
    critic = dict(wire, review_task=critic_task(), analyst_selection={
        "candidate_id": "C001", "evidence_ids": ["E001", "E002"], "reference_ids": []})
    ok = True
    for provider, role, seconds in checks:
        payload = critic if role == "CRITIC" else wire

        def call(p=provider, r=role, body=payload, limit=seconds):
            return invoke(p, r, body, [candidate], limit, strict_transport=True)

        try:
            InferenceDeadline().run(lambda p=provider: socket.getaddrinfo(
                urlsplit(p["endpoint"]).hostname, None), 5)
            output, receipt = InferenceDeadline().run(call, seconds)
            verdict = output[0]["verdict"] if output else None
            print(provider["model"], role, receipt["status"], verdict,
                  receipt["latency_ms"], "ms", flush=True)
            ok &= receipt["status"] == "VALIDATED"
        except (socket.gaierror, TimeoutError) as exc:
            print(provider["model"], role, type(exc).__name__, flush=True)
            ok = False
    print("model_checks", ok, "runtime_matches", ready, flush=True)
    return (0 if ready else 2) if ok else 1


def program():
    # Send the checkout's exact wire format and validators over stdin. No
    # installation, storage access to /audit, or dependency on deployed imports.
    root = Path(__file__).resolve().parent
    hashes = {("../gamma-container.py" if name.startswith("../") else name):
              hashlib.sha256((root / name).read_bytes()).hexdigest() for name in FILES}
    dgx = {"endpoint": dual.DGX_ENDPOINT, "model": dual.DGX_MODEL}
    analyst, critic = lab_pair()
    checks = [(dgx, "ANALYST", 60), (dgx, "CRITIC", 60),
              (analyst, "ANALYST", 120), (critic, "CRITIC", 120)]
    imports = """import hashlib,json,os,queue,socket,threading,time
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import Request,build_opener,ProxyHandler,HTTPRedirectHandler
from http.client import HTTPException
"""
    constants = dict(hashes=hashes, checks=checks, PROMPT_VERSION=rag.PROMPT_VERSION,
                     REFERENCE_VERDICTS=rag.REFERENCE_VERDICTS)
    definitions = (dgx_deadline.InferenceDeadline, dual.NoRedirect, dual.strict_json,
                   dual.usage, rag.critic_task, rag.schema, rag.validate, rag.validate_wire,
                   rag.invoke, probe)
    return (imports + "".join(f"{key}={value!r}\n" for key, value in constants.items())
            + "\n".join(map(inspect.getsource, definitions)) + "\nraise SystemExit(probe())\n")


if __name__ == "__main__":
    result = subprocess.run(["docker", "--context", "rootless", "exec", "-i",
                             "v3-lab-enterprise-gamma-1", "python", "-B", "-"],
                            input=program(), text=True, timeout=420)
    raise SystemExit(result.returncode)
