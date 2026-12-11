"""Compose one private named E33 LAB episode without issuing an admission.

The caller supplies the existing live measurement owner, ledger and grant
environment. The operator page only records a decision. A separate, trusted,
explicit invocation is required for the fixed disposable proxy execution.
No listener or Worker starts by importing or composing this module.
"""
import asyncio
from copy import deepcopy
from dataclasses import dataclass
import re
from urllib.parse import urlsplit

from hitl_demo import DurableApprovalGate
from n8n_enterprise_execution_owner import N8nExecutionOwner
from n8n_e33_private_worker import run_private_fixture
from n8n_hitl_authorization import N8nNamedApproval
from enterprise_proxy_preaction import EnterprisePreactionOwner
from enterprise_proxy_policy_preflight import prepare_n8n
from n8n_measured_handoff import read_admission
from policy.lab_admission_journal import N8nEnterpriseAdmissionJournal
from portal.e33_core_permission_source import read_grant, read_tenant
from portal.e33_decision_permission import bind_actor_reader, digest
from portal.e33_named_operator_app import compose_private_e33_decision_app
from portal.oidc_session import _config


def require(ok, message):
    if not ok:
        raise ValueError(message)


@dataclass(frozen=True)
class PrivateEpisode:
    app: object
    run_id: str
    review_id: str
    launch_after_separate_confirmation: object


def compose_episode(*, gate, owner, receipt, ledger, guard, run_id, review_id,
                    core_port, token, evidence_port, connect_policy, connect_attempts,
                    enabled, verify_storage=None):
    require(type(gate) is DurableApprovalGate and gate.require_named is True
            and type(owner) is EnterprisePreactionOwner and callable(enabled)
            and enabled() is True and callable(connect_policy) and callable(connect_attempts)
            and type(run_id) is str and re.fullmatch(r"RUN-[A-F0-9]{16}", run_id)
            and type(review_id) is str and re.fullmatch(r"N8N-[a-f0-9]{32}", review_id),
            "explicit live LAB episode required")
    if verify_storage is not None:
        from pathlib import Path
        require(type(verify_storage) is dict and set(verify_storage)=={"journal","policy_journal","connect_core"}
                and callable(verify_storage["connect_core"]), "trusted Verify storage required")
        verify_storage = dict(verify_storage)
        for key in ("journal","policy_journal"):
            require(Path(verify_storage[key]).is_absolute(), "absolute private journal path required")
        require(Path(verify_storage["journal"]) != Path(verify_storage["policy_journal"]),
                "distinct journals required")
    # The named runtime crosses request and activity threads. Only the
    # deployment-owned configuration may cross these boundaries, not an
    # already-open SQLite connection.
    from n8n_guarded_evidence import N8nEvidenceReadback
    require(type(guard) is N8nEvidenceReadback and guard.evidence_port == evidence_port,
            "thread-local private Evidence configuration required")
    receipt = deepcopy(receipt)
    origin = _config().origin
    host = urlsplit(origin).netloc

    def load_plan(candidate):
        require(enabled() is True and candidate == review_id, "disabled or foreign LAB review")
        admission = read_admission(core_port, token, run_id)
        require(getattr(owner, "_n8n_admission_sha256", None) == digest(admission),
                "foreign live LAB owner")
        plan = prepare_n8n(ledger, owner, receipt, run_id, core_port, token, evidence_port,
                           publication_guard=guard, enabled=True)
        require(plan["run_id"] == run_id and review_id == "N8N-" + digest(
            [run_id, plan["review_record_sha256"]])[:32], "foreign live review")
        return plan

    app = compose_private_e33_decision_app(gate, review_id, load_plan, enabled=True)

    def prepare_launch(request, plan_sha256):
        require(enabled() is True and request.method == "POST"
                and request.url.scheme == "https" and request.url.path == "/e33/submit"
                and not request.url.query
                and request.headers.getlist("host") == [host]
                and request.headers.getlist("origin") == [origin]
                and not any(k in request.headers for k in (
                    "forwarded", "x-forwarded-host", "x-forwarded-proto", "x-forwarded-for"))
                and type(plan_sha256) is str and re.fullmatch(r"[a-f0-9]{64}", plan_sha256),
                "separate same-origin named LAB confirmation required")
        approval = N8nNamedApproval(gate, load_plan,
            bind_actor_reader(request, review_id, load_plan, read_tenant, read_grant))
        plan = load_plan(review_id)
        require(digest(plan) == plan_sha256, "confirmed plan changed")
        auth = approval.read_authorization(review_id)
        require(auth["run_id"] == run_id and auth["plan_sha256"] == plan_sha256,
                "foreign stored approval")
        policy = N8nEnterpriseAdmissionJournal(connect_policy, load_plan, enabled,
                                               approval.read_authorization)
        execution_owner = N8nExecutionOwner(
            owner=owner, receipt=receipt, ledger=ledger, guard=guard, run_id=run_id,
            core_port=core_port, token=token, evidence_port=evidence_port, policy=policy,
            approval=approval, connect_attempts=connect_attempts, enabled=enabled,
        )
        if verify_storage is not None:
            # Fail before issuing an admission if independent verification
            # storage is unavailable. The execution owner has initialized its
            # attempt journal; the Policy constructor initializes its journal.
            from e33_verify_journal_readback import open_private_journal
            for key in ("journal", "policy_journal"):
                with open_private_journal(verify_storage[key]) as db:
                    db.execute("SELECT 1").fetchone()
            with verify_storage["connect_core"]() as conn:
                with conn.transaction():
                    conn.execute("SET TRANSACTION READ ONLY")
                    conn.execute("SELECT 1").fetchone()
        issued = policy.issue(review_id)
        return execution_owner, {**issued, "review_id":review_id, "plan_sha256":plan_sha256}

    async def launch(request, plan_sha256, *, temporal_port, confirmed=False):
        require(confirmed is True and enabled() is True,
                "trusted caller must confirm a separate LAB submission")
        require(type(temporal_port) is int and 1024 <= temporal_port <= 65535,
                "explicit loopback Temporal port required")
        execution_owner, args = await asyncio.to_thread(prepare_launch, request, plan_sha256)
        if verify_storage is None:
            return await run_private_fixture(execution_owner, args,
                                             temporal_port=temporal_port, enabled=True)
        from e33_verify_core_evidence_readback import persist_verified_context
        async def persist_outcome(client, **scope):
            require(scope["run_id"] == run_id, "foreign completed Run")
            return await persist_verified_context(client, **scope,
                target_id=receipt["observation"]["target_id"],
                clock=ledger.clock, guard=guard, core_port=core_port,
                token=token, evidence_port=evidence_port, **verify_storage)
        return await run_private_fixture(execution_owner, args,
            temporal_port=temporal_port, enabled=True, persist_outcome=persist_outcome)

    return PrivateEpisode(app, run_id, review_id, launch)
