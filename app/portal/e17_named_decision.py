"""Private named E17 HITL decision and submission, not an installed endpoint."""
from datetime import datetime, timezone
import hmac
from e17_submission_journal import SubmissionJournal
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


    def submit(self, request, run_id, approval):
        """One durable attempt for the same live operator and named receipt.

        The trusted transport must point to the named target composition.
        Target-side current permission/Policy/reservation remain independent.
        No session data is sent to Temporal. No distributed atomicity claimed.
        """
        scoped = self.scoped
        if type(scoped.journal) is not SubmissionJournal:
            raise ValueError("durable E17 submission journal required")
        _, receipt_id, digest = scoped.journal._binding(run_id, approval)
        args, action, context = scoped._context(run_id, check_policy=False)
        actor = self._permission(request, run_id, args, action, context)

        def verify_receipt():
            receipt = scoped.gate.read_receipt(receipt_id)
            record = receipt["record"]
            age = (datetime.now(timezone.utc) -
                   datetime.fromisoformat(record["recorded_at"])).total_seconds()
            if (not hmac.compare_digest(receipt["receipt_sha256"], digest)
                    or record.get("receipt_id") != receipt_id
                    or record.get("decision") != "SIMULATE_ONLY"
                    or record.get("decision_permission") != "e17:decide"
                    or record.get("named_actor") != actor
                    or record.get("incident_id") != args[0]
                    or record.get("run_id") != run_id
                    or record.get("lab_action") != action
                    or record.get("context_sha256") != context
                    or record.get("evaluated_context_sha256") != context
                    or not 0 <= age <= 300):
                raise PermissionError("named E17 receipt refused")

        verify_receipt()
        if scoped._context(run_id) != (args, action, context):
            raise PermissionError("changed E17 context")

        def recheck():
            if self._permission(request, run_id, args, action, context) != actor:
                raise PermissionError("changed E17 actor")
            verify_receipt()
            return True

        # The same journal commits UNKNOWN before dispatch. The final recheck
        # runs before entering the SQLite write transaction to avoid opening
        # a second receipt connection under a held SQLite write lock.
        return scoped.journal.submit(scoped.post, run_id,
            {"receipt_id": receipt_id, "receipt_sha256": digest}, recheck=recheck)
