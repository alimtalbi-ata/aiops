"""E36.1 LAB routing for modeled observations and archived dependencies."""
from dgx_fallback_router import DGXFallbackRouter, lab_pair
from dual_model_advisory import DGX_ENDPOINT, DGX_MODEL, MODELED_PROMPT_VERSION, config
from enterprise_context import digest

PRIMARY = {"endpoint": DGX_ENDPOINT, "model": DGX_MODEL}
PROFILES = ("legacy", "qwen35-9b-shared")
ROLES = ("ANALYST", "CRITIC")


def route_hash(profile):
    return digest(["DGX_ADVISORY_V1", PRIMARY, *lab_pair(profile)])


def profile_for(router):
    if type(router) is DGXFallbackRouter:
        for profile in PROFILES:
            if router.providers == dict(zip(ROLES, lab_pair(profile))):
                return profile
    raise ValueError("unrecognized advisory router")


def pair_hash(a, c, router):
    return digest([a, c]) if router is None else route_hash(profile_for(router))


def review_pair(a, c, router):
    if router is None:
        return config(a), config(c)
    profile_for(router)
    from ai_runtime import provider_pair
    return provider_pair({"analyst": a, "critic": c})


def invoke(router, call, role, provider, payload, timeout, *, domain):
    if router is None:
        return call(role, provider, payload, timeout, domain=domain)
    from rag_model_advisory import routed_transport
    version = {"MODELED_OBSERVATION_V1": MODELED_PROMPT_VERSION,
               "DEPENDENCY_ARCHIVE_V1": "E31_V1"}[domain]
    fallback = dict(zip(ROLES, lab_pair(profile_for(router))))[role]

    def transport(target, seconds):
        if target not in (PRIMARY, fallback):
            raise ValueError("unexpected advisory provider")
        return call(role, target, payload, seconds, domain=domain, strict_transport=True)

    return routed_transport(router, role, transport, timeout, version)


def validate_call(receipt, version, pair):
    from ai_invocation_ledger import validate_receipt, validate_routed_receipt
    if receipt.get("prompt_version") != version:
        raise ValueError("unexpected advisory prompt")
    profile = next((p for p in PROFILES if route_hash(p) == pair), None)
    if profile is None:
        return validate_receipt(receipt)
    role = receipt.get("role")
    if version not in (MODELED_PROMPT_VERSION, "E31_V1") or role not in ROLES:
        raise ValueError("unexpected routed advisory")
    if "dgx_attempt" in receipt:
        expected = lab_pair(profile)[ROLES.index(role)]["model"]
        if receipt.get("model") != expected:
            raise ValueError("wrong fallback model")
        return validate_routed_receipt(receipt, (version,))
    if receipt.get("model") != DGX_MODEL or receipt.get("status") == "UNAVAILABLE_OR_INVALID":
        raise ValueError("missing fallback receipt")
    return validate_receipt(receipt)
