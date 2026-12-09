"""Private named E17 HITL decision, not an installed submission endpoint."""
from hitl_demo import DurableApprovalGate
from e17_scoped_submission import ScopedSubmission
from portal.e17_identity_binding import scoped_resolver
from portal.e17_decision_permission import check_decision_permission


class NamedDecision:
    def __init__(self, scoped, read_tenant, read_grant):
        if (type(scoped) is not ScopedSubmission
                or type(scoped.gate) is not DurableApprovalGate
                or scoped.gate.require_named is not True
                or not callable(read_grant)):
            raise ValueError("private named HITL gate required")
        self.scoped = scoped
        self.resolve = scoped_resolver(scoped, read_tenant)
        self.read_grant = read_grant

    def _permission(self, request, run_id, args, action, digest):
        scope = check_decision_permission(request, run_id, self.resolve, self.read_grant)
        if (scope is None or (scope.incident_id, scope.run_id) != args[:2]
                or scope.context_sha256 != digest or scope.resource != action["resource"]
                or scope.target_id != action["target_id"] or scope.action != action["action"]):
            raise PermissionError("named E17 decision refused")
        return {"issuer": scope.issuer, "audience": scope.audience,
                "subject": scope.subject, "tenant": scope.tenant}

    def request(self, request, run_id):
        # Resolve identity/permission before Policy or HITL mutation.
        args, action, digest = self.scoped._context(run_id, check_policy=False)
        actor = self._permission(request, run_id, args, action, digest)
        if self.scoped._context(run_id) != (args, action, digest):
            raise PermissionError("changed E17 context")
        if self._permission(request, run_id, args, action, digest) != actor:
            raise PermissionError("changed E17 actor")
        return self.scoped.gate.request(*args, lab_action=action, named_actor=actor)

    def decide(self, request, run_id, request_id, approved):
        if type(approved) is not bool:
            raise ValueError("explicit boolean decision required")
        args, action, digest = self.scoped._context(run_id, check_policy=False)
        actor = self._permission(request, run_id, args, action, digest)
        if self.scoped._context(run_id) != (args, action, digest):
            raise PermissionError("changed E17 context")
        return self.scoped.gate.decide(request_id, *args, approved, lab_action=action,
                                      named_actor=actor,
                                      recheck=lambda: self._permission(request, run_id, args, action, digest))
