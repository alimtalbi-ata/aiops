"""Standalone E36 model checks, never a deployed GAMMA qualification."""
import argparse
from urllib.error import HTTPError
from urllib.request import build_opener, ProxyHandler
from dgx_deadline import InferenceDeadline
from dgx_fallback_router import lab_pair
from e36_backend import DIGEST as QWEN_DIGEST
from dual_model_advisory import DGX_ENDPOINT, DGX_MODEL, NoRedirect, strict_json
from rag_model_advisory import invoke, critic_task


DGX_MODELS = DGX_ENDPOINT.removesuffix("/chat/completions") + "/models"


def inventory_dgx(location):
    data = read(DGX_MODELS)
    if not isinstance(data, dict) or not isinstance(data.get("data"), list):
        print(location, "DGX_INVENTORY_UNVERIFIED")
        return
    ids = [m.get("id") for m in data["data"] if isinstance(m, dict)]
    print(location, "DGX_MODEL_LIST", ascii(ids)[:800], "EXACT_MATCH", DGX_MODEL in ids)


def read(url):
    def get():
        with build_opener(ProxyHandler({}), NoRedirect()).open(url, timeout=5) as r:
            raw = r.read(1048577)
            if len(raw) > 1048576:
                raise ValueError("oversized")
            return strict_json(raw)
    try:
        return InferenceDeadline().run(get, 8)
    except HTTPError as e:
        print(url, "HTTP", e.code)
    except (OSError, ValueError) as e:
        reason = getattr(e, "reason", e)
        print(url, type(reason).__name__, getattr(reason, "errno", None))
    return {}


def traced_opener(*args):
    from http.client import HTTPException
    opener = build_opener(*args)
    original = opener.open

    def send(request, **kwargs):
        if request.full_url != DGX_ENDPOINT:
            return original(request, **kwargs)
        try:
            response = original(request, **kwargs)
            print("DGX_POST_HTTP", response.status, flush=True)
            return response
        except HTTPError as exc:
            print("DGX_POST_HTTP", exc.code, flush=True)
            raise
        except (OSError, HTTPException) as exc:
            reason = getattr(exc, "reason", exc)
            print("DGX_POST_TRANSPORT", type(reason).__name__, getattr(reason, "errno", None), flush=True)
            raise

    opener.open = send
    return opener


def check(pair, router=None):
    if not isinstance(pair, (tuple, list)) or len(pair) != 2:
        return False
    c = dict(candidate_id="C001", evidence_ids=["E001", "E002"],
             reference_context=[], temporal_order="DEPENDENCY_OBSERVED_FIRST",
             dependency_resource="lab-db", dependent_resource="lab-app")
    body = dict(classification="SYNTHETIC_RAG_WIRE_ALIASES_E25",
                production_authorized=False, candidates=[c])
    for role, provider in zip(("ANALYST", "CRITIC"), pair):
        limit = 60 if provider["endpoint"] == DGX_ENDPOINT else 120
        if router is None:
            out, receipt = InferenceDeadline().run(
                lambda: invoke(provider, role, body, [c], limit, strict_transport=True), limit)
        else:
            from rag_model_advisory import routed_invoke
            out, receipt = routed_invoke(router, role, body, [c], 120)
            if "dgx_attempt" in receipt:
                first = receipt["dgx_attempt"]
                print(role, "DGX", first["status"] if first else "SKIPPED",
                      "FALLBACK", receipt["model"], flush=True)
            provider = receipt
        print(role, provider["model"], receipt["status"], receipt["latency_ms"],
              "ms", out[0]["verdict"] if out else "NO_VERDICT", flush=True)
        if receipt["status"] != "VALIDATED" or not out or out[0]["verdict"] == "ABSTAIN":
            return False
        if role == "ANALYST":
            body = dict(body, review_task=critic_task(), analyst_selection={
                k: out[0][k] for k in ("candidate_id", "evidence_ids", "reference_ids")})
    return True


def inventory_qwen():
    """Check the existing E36 pin; inventory is not inference attestation."""
    provider = lab_pair("qwen35-9b-shared")[0]
    endpoint, model = provider["endpoint"], provider["model"]
    data = read(endpoint.split("/v1/")[0]+"/api/tags")
    models = data.get("models") if isinstance(data, dict) else None
    if not isinstance(models, list):
        print("QWEN35_INVENTORY_UNVERIFIED")
        return False
    matches = [m for m in models if isinstance(m, dict)
               and (m.get("name") == model or m.get("model") == model)]
    value = matches[0].get("digest") if len(matches) == 1 else None
    if (len(matches) != 1 or matches[0].get("name") != model
            or matches[0].get("model", model) != model
            or not isinstance(value, str)
            or value.removeprefix("sha256:") != QWEN_DIGEST):
        print("QWEN35_PIN_UNCONFIRMED")
        return False
    print("E36_QWEN_DIGEST", value, "INVENTORY_ONLY")
    return True


class TimeoutTrial:
    """Inject a DGX timeout only in this process. Keep the real Qwen transport."""
    def __init__(self, pair):
        from dgx_fallback_router import DGXFallbackRouter
        self.router = DGXFallbackRouter(*pair)
        self.verified = []

    def invoke(self, role, transport, *, fallback_timeout):
        def simulate(provider, seconds):
            if provider == {"endpoint": DGX_ENDPOINT, "model": DGX_MODEL}:
                if seconds != 60:
                    raise ValueError("unexpected DGX deadline")
                raise TimeoutError("synthetic DGX timeout")
            if provider != lab_pair("qwen35-9b-shared")[0]:
                raise ValueError("unexpected fallback")
            return transport(provider, seconds)

        output, final, attempts = self.router.invoke(
            role, simulate, fallback_timeout=fallback_timeout)
        if (len(attempts) == 2 and attempts[0].get("role") == role
                and attempts[0].get("model") == DGX_MODEL
                and attempts[0].get("status") == "UNAVAILABLE_OR_INVALID"
                and attempts[0].get("reason") == "CALLER_DEADLINE_OR_BUSY"
                and attempts[1] == final and final.get("role") == role
                and final.get("model") == "qwen3.5:9b"
                and final.get("status") == "VALIDATED"):
            self.verified.append(role)
        return output, final, attempts


def fallback_trial():
    if not inventory_qwen():
        return 1
    pair = lab_pair("qwen35-9b-shared")
    trial = TimeoutTrial(pair)
    ok = check(pair, trial)
    if not inventory_qwen() or not ok or trial.verified != ["ANALYST", "CRITIC"]:
        return 1
    print("E36_SYNTHETIC_DGX_TIMEOUT_QWEN_PAIR_OK")
    return 0


def main(infer, routed=False):
    catalog = read("http://127.0.0.1:18080/api/v1/incident-catalog")
    print("GAMMA_CATALOG", len(catalog["items"]) if isinstance(catalog.get("items"), list) else "UNVERIFIED")
    print("STANDALONE_ONLY", "production_authorized=false", "DENY")
    inventory_dgx("E36")
    status = read("http://127.0.0.1:18080/api/v1/ai-runtime/status")
    print("E36_RUNTIME", status.get("enabled"), "ROUTING",
          (status.get("dgx_routing") or {}).get("enabled"), status.get("operational_decision"))
    if not infer and not routed:
        return int(not inventory_qwen())
    dgx = dict(endpoint=DGX_ENDPOINT, model=DGX_MODEL)
    if routed:
        from unittest.mock import patch
        from dgx_fallback_router import DGXFallbackRouter
        pair = lab_pair("qwen35-9b-shared")
        if not inventory_qwen():
            print("QWEN35_UNCONFIRMED")
            return 1
        router = DGXFallbackRouter(*pair)
        with patch("rag_model_advisory.build_opener", traced_opener):
            ok = check(pair, router)
        ok = inventory_qwen() and ok
        print("ROUTED_PAIR", ok, router.breaker.snapshot(), "DEPLOYED_RUNTIME_NOT_QUALIFIED")
        return int(not ok)
    results = {}
    for profile in ("dgx", "qwen35-9b-shared"):
        pair = (dgx, dgx) if profile == "dgx" else lab_pair(profile)
        if profile != "dgx" and not inventory_qwen():
            print(profile, "SKIP_UNCONFIRMED_MODELS")
            continue
        if infer:
            try:
                results[profile] = check(pair)
                if profile != "dgx":
                    results[profile] = inventory_qwen() and results[profile]
            except TimeoutError:
                print(profile, "TIMEOUT_STOP")
                return 1
    print("DIRECT_ROLE_PAIRS", results, "DEPLOYED_RUNTIME_NOT_QUALIFIED")
    return int(infer and not (results.get("dgx") and
               results.get("qwen35-9b-shared")))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--infer", action="store_true")
    modes.add_argument("--route-qwen35", action="store_true")
    modes.add_argument("--simulate-dgx-timeout", action="store_true")
    args = parser.parse_args()
    if args.simulate_dgx_timeout:
        raise SystemExit(fallback_trial())
    code = main(args.infer, args.route_qwen35)
    if code == 0 and (args.infer or args.route_qwen35):
        print("E36_DIRECT_MODELS_OK" if args.infer else "E36_ROUTED_MODELS_OK")
    raise SystemExit(code)
