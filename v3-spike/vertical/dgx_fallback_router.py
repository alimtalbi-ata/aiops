"""Process-local routing for the opt-in GAMMA RAG runtime.
"""
from dgx_deadline import InferenceBusy, InferenceDeadline
from dgx_circuit_breaker import DGXCircuitBreaker, DGX_TIMEOUT_SECONDS
from dual_model_advisory import config, DGX_ENDPOINT, DGX_MODEL


def lab_pair(profile="legacy"):
    critic = {"endpoint": "http://llm-critic:11434/v1/chat/completions", "model": "qwen2.5:7b-instruct"}
    if profile == "qwen35-9b-shared":
        shared = dict(critic, model="qwen3.5:9b")
        return dict(shared), dict(shared)
    if profile != "legacy":
        raise ValueError("invalid LAB fallback profile")
    return ({"endpoint": "http://llm-analyst:11434/v1/chat/completions", "model": "qwen2.5:0.5b-instruct"}, critic)


def fallback_config(value):
    """Explicit LAB providers; preserve Enterprise config."""
    if isinstance(value, dict) and set(value) == {
        "endpoint", "model"
    }:
        for provider in (*lab_pair(), *lab_pair("qwen35-9b-shared")):
            if value == provider:
                return dict(provider)

    return config(value)


class DGXFallbackRouter:
    def __init__(self, analyst, critic, *, breaker=None):
        a, c = fallback_config(analyst), fallback_config(critic)
        shared_pair = lab_pair("qwen35-9b-shared")
        shared = (a, c) == shared_pair
        if not shared and any(p == shared_pair[0] for p in (a, c)):
            raise ValueError("shared LAB provider requires both roles")
        if not shared and (a["endpoint"] == c["endpoint"] or a["model"] == c["model"]):
            raise ValueError("distinct fallback providers required outside exact shared LAB profile")
        if any(p["endpoint"] == DGX_ENDPOINT for p in (a, c)):
            raise ValueError("fallback must be isolated from DGX")
        self.deadline = InferenceDeadline()
        self.fallback_deadlines = {role: InferenceDeadline() for role in ("ANALYST", "CRITIC")}
        if shared:
            # A timed-out worker may still be active; both roles share the slot.
            self.fallback_deadlines["CRITIC"] = self.fallback_deadlines["ANALYST"]
        self.providers = {"ANALYST": a, "CRITIC": c}
        self.breaker = breaker if breaker is not None else DGXCircuitBreaker()

    def invoke(self, role, transport, *, fallback_timeout=120):
        """Transport(provider, timeout) returns (output, receipt).

        Transport must enforce its own wall-clock deadline. RECEIVED and
        VALIDATED are transport successes, including valid abstentions.
        Unexpected exceptions propagate rather than silently bypassing checks.
        """
        fallback = self.providers[role]
        if type(fallback_timeout) is not int or not 1 <= fallback_timeout <= 120:
            raise ValueError("invalid fallback timeout")
        attempts = []
        token = self.breaker.acquire()
        if token is not None:
            success = False
            try:
                try:
                    output, receipt = self.deadline.run(
                        lambda: transport({"endpoint": DGX_ENDPOINT, "model": DGX_MODEL},
                                          DGX_TIMEOUT_SECONDS), DGX_TIMEOUT_SECONDS)
                except InferenceBusy:
                    # No DGX attempt to record or count against the breaker.
                    self.breaker.release_unused(token)
                    token = None
                except TimeoutError:
                    output, receipt = None, {"role": role, "model": DGX_MODEL,
                        "status": "UNAVAILABLE_OR_INVALID",
                        "reason": "CALLER_DEADLINE_OR_BUSY"}
                if token is not None:
                    attempts.append(receipt)
                    status = receipt["status"]
                    success = status in ("RECEIVED", "VALIDATED")
                    if success:
                        return output, receipt, attempts
                    if status != "UNAVAILABLE_OR_INVALID":
                        return output, receipt, attempts
            finally:
                if token is not None:
                    self.breaker.complete(token, success=success)
        try:
            output, receipt = self.fallback_deadlines[role].run(
                lambda: transport(dict(fallback), fallback_timeout), fallback_timeout)
        except TimeoutError:
            output, receipt = None, {"role": role, "model": fallback["model"],
                "status": "UNAVAILABLE_OR_INVALID", "reason": "CALLER_DEADLINE_OR_BUSY"}
        attempts.append(receipt)
        return output, receipt, attempts
