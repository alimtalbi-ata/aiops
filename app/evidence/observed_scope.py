"""Enterprise server-side tenant/Run authorization boundary.

The trusted principal must come from verified server authentication, never
request JSON or a client-supplied tenant header. This module is deliberately
not a substitute for an installed authentication mechanism.
"""
import re

_TENANT = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}\Z")
_RUN = re.compile(r"RUN-[A-F0-9]{16}\Z")


class AdmissionDenied(PermissionError):
    pass


def authorize_observed_scope(*, principal, tenant_id, run_id, run_owner_lookup):
    """Deny unless a trusted principal and server-owned Run mapping agree.

    principal: a verified, server-created object with subject and tenant_id.
    run_owner_lookup: trusted database callback returning the owning tenant
      for an existing canonical Core Run; no caller-provided ownership claims.
    """
    if not isinstance(principal, dict) or set(principal) != {"subject", "tenant_id", "verified"}:
        raise AdmissionDenied("missing trusted principal")
    if principal["verified"] is not True:
        raise AdmissionDenied("unverified principal")
    if not isinstance(principal["subject"], str) or not principal["subject"].strip():
        raise AdmissionDenied("missing principal subject")
    if not isinstance(tenant_id, str) or not _TENANT.fullmatch(tenant_id):
        raise AdmissionDenied("invalid tenant")
    if not isinstance(run_id, str) or not _RUN.fullmatch(run_id):
        raise AdmissionDenied("invalid Core Run")
    if principal["tenant_id"] != tenant_id:
        raise AdmissionDenied("foreign tenant")
    if not callable(run_owner_lookup):
        raise AdmissionDenied("missing server ownership lookup")
    try:
        owner = run_owner_lookup(run_id)
    except Exception as exc:
        raise AdmissionDenied("server ownership lookup unavailable") from exc
    if owner != tenant_id:
        raise AdmissionDenied("Core Run not owned by tenant")
    return {"tenant_id": tenant_id, "run_id": run_id, "subject": principal["subject"]}
