"""Bind private E33 approval to a live OIDC session and a separate LAB grant.

No routes, grant issuance, Policy admission, Worker call or production authority.
The runtime supplies trusted plan, canonical ownership and grant readers.
"""
from dataclasses import dataclass, field
import hashlib
import json
import re
import time

from portal.e17_identity_binding import _live_session

PERMISSION = "e33:decide"
PROFILE = "ENTERPRISE_DISPOSABLE_PROXY_LAB_V1"


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def matches(raw, pattern):
    return type(raw) is str and re.fullmatch(pattern, raw) is not None


def digest(row):
    return hashlib.sha256(json.dumps(row, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()


@dataclass(frozen=True)
class DecisionScope:
    issuer: str = field(repr=False)
    audience: str = field(repr=False)
    subject: str = field(repr=False)
    tenant: str
    run_id: str
    incident_id: str
    review_id: str
    plan_sha256: str
    target_id: str


@dataclass(frozen=True)
class DecisionGrant:
    scope: DecisionScope
    permission: str
    expires_at: int
    revoked: bool


def bind_actor_reader(request, review_id, load_plan, resolve_tenant, read_grant):
    """Return the reader for N8nNamedApproval, pinned to the originating session.

    Resolve ownership independently of OIDC claims. The grant must match the
    full scope, and must remain live after a second read of session and plan.
    Callers must never substitute an E17 grant or a default tenant/grant.
    """
    require(matches(review_id, r"N8N-[a-f0-9]{32}")
            and all(callable(fn) for fn in (load_plan, resolve_tenant, read_grant)),
            "E33 trusted deployment readers required")
    session = _live_session(request)
    require(session is not None, "live named LAB session required")

    def snapshot():
        require(_live_session(request) is session, "E33 named session expired or changed")
        plan = load_plan(review_id)
        require(type(plan) is dict and plan.get("classification") == "N8N_ENTERPRISE_PROXY_PRIVATE_PREFLIGHT_ONLY"
                and plan.get("profile") == PROFILE and plan.get("action_authorized") is False
                and plan.get("production_authorized") is False and plan.get("operational_decision") == "DENY"
                and matches(plan.get("run_id"), r"RUN-[A-F0-9]{16}")
                and matches(plan.get("incident_id"), r"INC-N8N-LAB-(?:VCENTER_API_DOWN|NAS_PROTOCOL_UNAVAILABLE|NETWORK_PACKET_LOSS)-[A-Z0-9]{1,32}")
                and matches(plan.get("target_id"), r"[a-f0-9]{32}")
                and matches(plan.get("review_record_sha256"), r"[a-f0-9]{64}")
                and review_id == "N8N-" + digest([plan["run_id"], plan["review_record_sha256"]])[:32]
                and type(plan.get("deadline_monotonic_ns")) is int
                and time.monotonic_ns() < plan["deadline_monotonic_ns"],
                "foreign or expired E33 plan")
        actor = session.identity
        tenant = resolve_tenant(plan["incident_id"], plan["run_id"])
        require(tenant == actor.tenant_id == "synthetic-demo", "unverified LAB ownership")
        return DecisionScope(actor.issuer, actor.audience, actor.subject,
                             tenant, plan["run_id"], plan["incident_id"], review_id,
                             digest(plan), plan["target_id"])

    def valid(grant, scope):
        return (type(grant) is DecisionGrant and grant.scope == scope and grant.permission == PERMISSION
                and grant.revoked is False and type(grant.expires_at) is int
                and int(time.time()) < grant.expires_at)

    bound = snapshot()

    def read_actor(permission):
        require(permission == PERMISSION and snapshot() == bound, "E33 scope changed")
        first = read_grant(bound)
        require(valid(first, bound) and snapshot() == bound, "E33 named grant denied")
        second = read_grant(bound)
        require(valid(second, bound) and second == first and _live_session(request) is session,
                "E33 named grant changed")
        return {"issuer": bound.issuer, "audience": bound.audience,
                "subject": bound.subject, "tenant": bound.tenant}

    return read_actor
