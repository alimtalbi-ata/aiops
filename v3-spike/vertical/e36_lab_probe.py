"""E36.1 isolated GAMMA inventory and opt-in RAG probes. Adapted from 2ffdf919e6."""
import argparse
import hashlib
import subprocess
from pathlib import Path

import dual_model_advisory as dual
from dgx_fallback_router import lab_pair

FILES = ("ai_runtime.py", "ai_invocation_ledger.py", "dual_model_advisory.py",
         "rag_model_advisory.py", "dgx_deadline.py", "dgx_circuit_breaker.py",
         "dgx_fallback_router.py", "http_demo.py", "operator.html", "dgx_advisory.py",
         "dependency_ai_review.py", "enterprise_observation_correlation.py")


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
    selected = os.getenv("AIOPS_V3_GAMMA_DGX_LOCAL_PROFILE") == "qwen35-9b-shared"
    ready &= selected
    print("qwen35-9b-shared", selected, flush=True)
    for path in ("ai-runtime/status", "incident-catalog"):
        try:
            data = InferenceDeadline().run(lambda p=path: get(p), 8)
            if path.endswith("status"):
                ready &= (data.get("enabled") is True and data.get("dgx_routing", {}).get("enabled") is True
                          and data.get("operational_decision") == "DENY" and data.get("production_authorized") is False)
            print(path, data.get("enabled") is True if path.endswith("status")
                  else len(data["items"]), flush=True)
        except Exception as exc:
            ready = False
            print(path, type(exc).__name__, flush=True)

    try:
        url = "http://llm-critic:11434/api/tags"
        with build_opener(ProxyHandler({}), NoRedirect()).open(url, timeout=5) as response:
            inventory = strict_json(response.read(1048577))
        matches = [item for item in inventory["models"] if item.get("name") == local_model or item.get("model") == local_model]
        if len(matches) != 1:
            print("QWEN_9B_NOT_INSTALLED_OR_AMBIGUOUS", flush=True)
            return 1
        item = matches[0]
        digest = item.get("digest")
        if not isinstance(digest, str) or not re.fullmatch(r"(?:sha256:)?[0-9a-f]{64}", digest):
            print("QWEN_9B_DIGEST_UNVERIFIED", flush=True)
            return 1
        print("QWEN_9B_INSTALLED", local_model, "digest", digest, "size_bytes", item.get("size"), flush=True)
    except (OSError, ValueError, TypeError, KeyError) as exc:
        print("OLLAMA_INVENTORY_FAILED", type(exc).__name__, flush=True)
        return 1
    if inventory_only:
        print("INVENTORY_ONLY_NO_INFERENCE", "runtime_matches", ready, flush=True)
        return 0 if ready else 2

    if not ready:
        print("RUNTIME_MISMATCH_NO_INFERENCE", flush=True)
        return 2

    import sys
    sys.path.insert(0, str(root))
    from rag_model_advisory import invoke, critic_task
    candidate = {"candidate_id": "C001", "evidence_ids": ["E001", "E002"],
                 "reference_context": [], "temporal_order": "DEPENDENCY_OBSERVED_FIRST",
                 "dependency_resource": "lab-db", "dependent_resource": "lab-app"}
    wire = {"classification": "SYNTHETIC_RAG_WIRE_ALIASES_E25",
            "production_authorized": False, "candidates": [candidate]}
    critic = dict(wire, review_task=critic_task(), analyst_selection={
        "candidate_id": "C001", "evidence_ids": ["E001", "E002"], "reference_ids": []})
    ok = True
    slot = InferenceDeadline()
    for provider, role, seconds in checks:
        payload = critic if role == "CRITIC" else wire

        def call(p=provider, r=role, body=payload, limit=seconds):
            return invoke(p, r, body, [candidate], limit, strict_transport=True)

        try:
            InferenceDeadline().run(lambda p=provider: socket.getaddrinfo(
                urlsplit(p["endpoint"]).hostname, None), 5)
            output, receipt = slot.run(call, seconds)
            verdict = output[0]["verdict"] if output else None
            print(provider["model"], role, receipt["status"], verdict,
                  receipt["latency_ms"], "ms", flush=True)
            ok &= receipt["status"] == "VALIDATED"
        except (socket.gaierror, TimeoutError) as exc:
            print(provider["model"], role, type(exc).__name__, flush=True)
            ok = False
            # A timed-out worker may not have exited; do not send another role.
            if isinstance(exc, TimeoutError):
                break
    print("model_checks", ok, "runtime_matches", ready, flush=True)
    return (0 if ready else 2) if ok else 1


def program(*, inventory_only=True, include_dgx=False):
    # Compare checkout hashes before importing the isolated LAB runtime.
    root = Path(__file__).resolve().parent
    hashes = {name: hashlib.sha256((root / name).read_bytes()).hexdigest() for name in FILES}
    dgx = {"endpoint": dual.DGX_ENDPOINT, "model": dual.DGX_MODEL}
    analyst, critic = lab_pair("qwen35-9b-shared")
    checks = ([(dgx, "ANALYST", 60), (dgx, "CRITIC", 60)] if include_dgx else []) + [
        (analyst, "ANALYST", 120), (critic, "CRITIC", 120)]
    imports = """import hashlib,json,os,queue,re,socket,threading,time
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import Request,build_opener,ProxyHandler,HTTPRedirectHandler
from http.client import HTTPException
"""
    constants = dict(hashes=hashes, checks=checks, inventory_only=inventory_only,
                     local_model=analyst["model"])
    import inspect
    import dgx_deadline
    definitions = (dgx_deadline.InferenceDeadline, dual.NoRedirect, dual.strict_json, probe)
    return (imports + "".join(f"{key}={value!r}\n" for key, value in constants.items())
            + "\n".join(map(inspect.getsource, definitions)) + "\nraise SystemExit(probe())\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--infer", action="store_true", help="enable synthetic model calls")
    parser.add_argument("--include-dgx", action="store_true", help="also check primary for both roles")
    args = parser.parse_args()
    if args.include_dgx and not args.infer:
        parser.error("--include-dgx requires --infer")
    # Never target the production/active Enterprise GAMMA container.
    result = subprocess.run(["docker", "--context", "rootless", "exec", "-i",
                             "aiops-e36-gamma-qualification", "python", "-B", "-"],
                            input=program(inventory_only=not args.infer, include_dgx=args.include_dgx),
                            text=True, timeout=420)
    raise SystemExit(result.returncode)
