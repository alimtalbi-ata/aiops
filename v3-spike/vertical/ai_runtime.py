"""Opt-in E27 synthetic advisory runtime. No automatic inference or operational actions."""
import json,os,stat,threading
from urllib.parse import urlsplit
from dual_model_advisory import config
from ai_invocation_ledger import InvocationLedger

def provider_pair(value, forbidden_ports=()):
    if not isinstance(value, dict) or set(value) != {
        "analyst", "critic"
    }:
        raise ValueError("explicit two providers required")

    from dgx_fallback_router import lab_pair

    lab_analyst, lab_critic = lab_pair()

    # Exact role-bound LAB pair only.
    if (
        value["analyst"] == lab_analyst
        and value["critic"] == lab_critic
    ):
        ports = {
            urlsplit(p["endpoint"]).port
            for p in (lab_analyst, lab_critic)
        }

        if ports & set(forbidden_ports):
            raise ValueError("forbidden provider port")

        return dict(lab_analyst), dict(lab_critic)

    # Preserve the historical Enterprise validation.
    a = config(value["analyst"])
    c = config(value["critic"])

    ports = [
        urlsplit(p["endpoint"]).port
        for p in (a, c)
    ]

    if (
        len(set(ports)) != 2
        or a["model"] == c["model"]
        or set(ports) & set(forbidden_ports)
    ):
        raise ValueError("distinct isolated providers required")

    return a, c


def read_config(root):
    # Explicit file only, not environment-discovered or caller-supplied endpoints.
    path=root/"ai-runtime.json"
    try:fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    except FileNotFoundError:return None
    with os.fdopen(fd,"rb") as f:
        info=os.fstat(f.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_uid!=os.getuid() or info.st_mode&0o077 or info.st_nlink!=1:
            raise ValueError("unsafe AI runtime config")
        raw=f.read(4097)
    if len(raw)>4096:raise ValueError("oversized AI runtime config")
    from dual_model_advisory import strict_json
    data=strict_json(raw)
    provider_pair(data)
    return data

class AdvisoryRuntime:
    def __init__(self,clock,providers,forbidden_ports=(),*,include_sre=False):
        if type(include_sre) is not bool:raise ValueError("invalid SRE mode")
        if include_sre and os.getenv("AIOPS_V3_GAMMA_CONTAINER_LAB")=="1":
            raise ValueError("SRE requires isolated advisory LAB")
        self.include_sre=include_sre
        if clock is None:raise ValueError("dedicated clock required")
        self.providers=provider_pair(providers,forbidden_ports)

        self.rag_providers=self.providers
        self.router=None

        fallback=os.getenv(
            "AIOPS_V3_GAMMA_DGX_FALLBACK_LAB","0"
        )

        if fallback not in ("0","1"):
            raise ValueError("invalid fallback mode")

        if fallback=="1":
            if (
                os.getenv("AIOPS_V3_GAMMA_CONTAINER_LAB")!="1"
                or os.getenv("AIOPS_V3_GAMMA_DGX_LAB")!="1"
            ):
                raise ValueError("explicit DGX LAB required")

            from dual_model_advisory import DGX_ENDPOINT,DGX_MODEL
            from dgx_fallback_router import DGXFallbackRouter,lab_pair

            primary={
                "endpoint":DGX_ENDPOINT,
                "model":DGX_MODEL
            }

            profile=os.getenv("AIOPS_V3_GAMMA_DGX_LOCAL_PROFILE","legacy")
            a,c=lab_pair(profile)

            ports={
                urlsplit(p["endpoint"]).port
                for p in (primary,a,c)
            }

            if ports & set(forbidden_ports):
                raise ValueError("forbidden DGX provider port")

            # Only the opt-in routed RAG path accepts the exact shared LAB pair.
            # Keep provider_pair and the non-RAG Enterprise paths unchanged.
            if profile=="qwen35-9b-shared":
                self.router=DGXFallbackRouter(a,c)
            else:
                self.router=DGXFallbackRouter(
                    *provider_pair({"analyst":a,"critic":c},forbidden_ports)
                )

            self.rag_providers=(dict(primary),dict(primary))

        self.ledger=InvocationLedger(clock.path.parent.parent)
        if self.ledger.clock.path!=clock.path:raise ValueError("ledger clock mismatch")
        self.lock=threading.Lock()
    def routing_status(self):
        """Passive process-local routing snapshot; not a provider health probe."""
        if self.router is None:
            return {"enabled": False, "breaker": None, "policy": None}
        from dgx_circuit_breaker import (
            DGX_TIMEOUT_SECONDS, FAILURE_THRESHOLD, RECOVERY_SECONDS)
        return {"enabled": True, "breaker": self.router.breaker.snapshot(),
                "policy": {"timeout_seconds": DGX_TIMEOUT_SECONDS,
                           "failure_threshold": FAILURE_THRESHOLD,
                           "recovery_seconds": RECOVERY_SECONDS}}

    def execute(self,history_loader):
        if not self.lock.acquire(blocking=False):raise ValueError("advisory runtime busy")
        try:
            history=history_loader()
            options={"include_sre":True} if self.include_sre else {}
            result=self.ledger.execute_rag(history,*self.rag_providers,timeout_seconds=120,router=self.router,**options)
            persisted=self.ledger.read(result["review_id"])
            if persisted["receipt_sha256"]!=result["receipt_sha256"] or persisted["record"]["invocations"]!=result["assessment"]["invocations"]:
                raise ValueError("unverified persisted review")
            return {"classification":"SYNTHETIC_GAMMA_AI_RUNTIME_E27","review_id":result["review_id"],
                "receipt_sha256":result["receipt_sha256"],"run_ids":persisted["record"]["run_ids"],
                "assessment":result["assessment"],"operational_decision":"DENY","production_authorized":False,
                "tenant_acl_qualified":False}
        finally:self.lock.release()

    def execute_modeled(self,projection_loader):
        """Share the existing advisory lock and providers; no fabricated ledger Run."""
        if not self.lock.acquire(blocking=False):raise ValueError("advisory runtime busy")
        try:
            return self.ledger.execute_modeled(projection_loader(),*self.providers,timeout_seconds=120)
        finally:self.lock.release()

    def execute_dependency(self,read_context,run_id):
        if not self.lock.acquire(blocking=False):raise ValueError("advisory runtime busy")
        try:return self.ledger.execute_dependency(read_context,run_id,*self.providers,timeout_seconds=120)
        finally:self.lock.release()
