"""Private composition of E17 permission, durable grant and owner-bound reader.

This module deliberately creates no route, ownership mapping or grant. Its
caller must supply a server-owned resolver and a transactional owner-bound
reader; Core's unscoped Run API is not an eligible reader.
"""
from portal.e17_authorized_dossier_read import read_dossier_checked
from portal.e17_read_grant_store import ReadGrantStore


def read_e17_dossier(request, run_id, *, resolve_scope, grant_store,
                     read_owner_bound, check_permission=None):
    """Double-check the existing E17 permission around a scoped data read.

    The grant store must be the same durable store used by the trusted grant
    provisioner. No default or synthetic tenant is ever selected.
    """
    if not callable(resolve_scope) or not callable(read_owner_bound):
        raise ValueError("authoritative resolver and owner-bound reader required")
    if type(grant_store) is not ReadGrantStore:
        raise ValueError("explicit persistent E17 grant store required")
    if check_permission is None:
        # Lazy import keeps the standalone security-contract tests independent
        # of the HTTP/OIDC runtime; production always uses this actual check.
        from portal.e17_read_permission import check_read_permission
        check_permission = check_read_permission
    if not callable(check_permission):
        raise ValueError("E17 permission checker required")

    def authorize(req, rid):
        return check_permission(req, rid, resolve_scope, grant_store.read)

    return read_dossier_checked(request, run_id, authorize, read_owner_bound)


def read_e17_from_scoped_submission(request, run_id, *, scoped, owners,
                                    grant_store, read_owner_bound):
    """Private runtime entry point using the actual identity permission check.

    No injected checker or tenant resolver. Ownership and grants must already
    have been provisioned independently. No HTTP exposure or Core fallback.
    """
    from portal.e17_identity_binding import persisted_owner_resolver

    resolver = persisted_owner_resolver(scoped, owners)
    return read_e17_dossier(
        request, run_id, resolve_scope=resolver, grant_store=grant_store,
        read_owner_bound=read_owner_bound)
