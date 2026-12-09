"""Compose the existing named E17 owner, without exposing a command endpoint.

Only a trusted LAB server may supply the target, context reader, clock and
Worker transport. No browser data selects an owner, target or transport.
This module is not a launcher, grant issuer or OCI qualification.
"""
from dataclasses import dataclass
from copy import deepcopy
from hitl_demo import DurableApprovalGate
from e17_scoped_submission import ScopedSubmission
from e17_submission_journal import SubmissionJournal
from policy_demo import simulation_decision
from core.v3_e17_lab_ownership import read_tenant
from portal.e17_core_permission_source import compose_named_decision, read_receipt_permission
from portal.e17_named_decision import NamedDecision


@dataclass(frozen=True)
class NamedEpisode:
    run_id: str
    incident_id: str
    target_id: str
    decision: NamedDecision


def compose_episode(*, target, clock, run_id, incident_id, evidence,
                    read_context, policy_port, post):
    """Private, one-target owner composition; fail closed before binding."""
    if not callable(read_context) or not callable(post):
        raise ValueError("private owner adapters required")
    tenant = read_tenant(incident_id, run_id)
    if not tenant:
        raise ValueError("unowned E17 episode")
    refs = deepcopy(evidence)
    gate = DurableApprovalGate(clock, require_named=True)
    # Check live evidence before creating the journal or binding the target.
    fresh = target._check_context(read_context, gate, incident_id, run_id, refs)
    if gate.binding(incident_id, run_id, fresh) != gate.binding(incident_id, run_id, refs):
        raise ValueError("changed E17 evidence")
    journal = SubmissionJournal(clock)
    scope = target.bind(gate, incident_id, run_id, refs,
                        read_context=read_context, policy_port=policy_port,
                        named_permission_reader=read_receipt_permission)

    def lookup(selected):
        if selected != run_id or read_tenant(incident_id, run_id) != tenant:
            raise ValueError("foreign or changed owner")
        current = target._check_context(read_context, gate, incident_id, run_id, refs)
        return {"run_id":run_id,"incident_id":incident_id,"mode":"DEMO",
                "evidence":current,"lab_action":dict(scope)}

    scoped = ScopedSubmission(gate, journal, lookup,
                              lambda count:simulation_decision(policy_port,count), post)
    return NamedEpisode(run_id, incident_id, scope["target_id"], compose_named_decision(scoped))
