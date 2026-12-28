"""Standalone E36 model checks, never a deployed GAMMA qualification."""
import argparse
from urllib.error import HTTPError
from urllib.request import build_opener, ProxyHandler
from dgx_deadline import InferenceDeadline
from dgx_fallback_router import lab_pair
from dual_model_advisory import DGX_ENDPOINT, DGX_MODEL, NoRedirect, strict_json
from rag_model_advisory import invoke, critic_task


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
        print(url, type(e).__name__)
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


def main(infer, routed=False):
    catalog = read("http://127.0.0.1:18080/api/v1/incident-catalog")
    print("GAMMA_CATALOG", len(catalog["items"]) if isinstance(catalog.get("items"), list) else "UNVERIFIED")
    print("STANDALONE_ONLY", "production_authorized=false", "DENY")
    found = {}
    for p in lab_pair():
        url = p["endpoint"]
        models = read(url.split("/v1/")[0]+"/api/tags").get("models", [])
        found[url] = [m.get("name") or m.get("model") for m in models if isinstance(m, dict)]
        print(url, ascii(found[url])[:1200], flush=True)
    dgx = dict(endpoint=DGX_ENDPOINT, model=DGX_MODEL)
    if routed:
        from unittest.mock import patch
        from dgx_fallback_router import DGXFallbackRouter
        index = read(DGX_ENDPOINT.rsplit("/", 1)[0] + "/models")
        ids = [m.get("id") for m in index.get("data", []) if isinstance(m, dict)]
        print("DGX_MODEL_LIST", ascii(ids)[:800], "EXACT_MATCH", DGX_MODEL in ids)
        pair = lab_pair()
        if not all(found[p["endpoint"]].count(p["model"]) == 1 for p in pair):
            print("LEGACY_PAIR_UNCONFIRMED")
            return 1
        router = DGXFallbackRouter(*pair)
        with patch("rag_model_advisory.build_opener", traced_opener):
            ok = check(pair, router)
        print("ROUTED_PAIR", ok, router.breaker.snapshot(), "DEPLOYED_RUNTIME_NOT_QUALIFIED")
        return int(not ok)
    results = {}
    for profile in ("dgx", "legacy", "qwen35-9b-shared"):
        pair = (dgx, dgx) if profile == "dgx" else lab_pair(profile)
        if profile != "dgx" and not all(found[p["endpoint"]].count(p["model"]) == 1 for p in pair):
            print(profile, "SKIP_UNCONFIRMED_MODELS")
            continue
        if infer:
            try:
                results[profile] = check(pair)
            except TimeoutError:
                print(profile, "TIMEOUT_STOP")
                return 1
    print("DIRECT_ROLE_PAIRS", results, "DEPLOYED_RUNTIME_NOT_QUALIFIED")
    return int(infer and not (results.get("dgx") and
               (results.get("legacy") or results.get("qwen35-9b-shared"))))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--infer", action="store_true")
    modes.add_argument("--route-legacy", action="store_true")
    args = parser.parse_args()
    raise SystemExit(main(args.infer, args.route_legacy))
