"""Private, read-only E17 dossier projection boundary.

Not an HTTP route, a tenant resolver, or a grant store. Callers must supply
server-owned authorization and an owner-bound read. No Core shared-bearer
fallback. The second check prevents returning data after an observed revoke,
identity change or context change; atomicity still requires a transactional
owner-bound data source.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Callable, Any


class DossierReadState(Enum):
    DENIED = "DENIED"
    UNAVAILABLE = "UNAVAILABLE"
    ALLOWED = "ALLOWED"


@dataclass(frozen=True)
class DossierReadResult:
    state: DossierReadState
    data: dict | None = None


def read_dossier_checked(
    request: Any,
    run_id: str,
    authorize: Callable[[Any, str], tuple[Any, Any]],
    read_owner_bound: Callable[[Any], dict],
) -> DossierReadResult:
    """Only return an exact-scope dossier after matching pre/post authorization.

    authorize must wrap the private E17 check_read_permission with authoritative
    ownership and explicit grant lookup. read_owner_bound must query by the
    entire authorized scope, not by a bare Run ID or internal Core bearer.
    """
    from portal.e17_read_permission import ReadOutcome, ReadScope

    try:
        first_state, first_scope = authorize(request, run_id)
    except Exception:
        return DossierReadResult(DossierReadState.UNAVAILABLE)
    if first_state is ReadOutcome.UNAVAILABLE:
        return DossierReadResult(DossierReadState.UNAVAILABLE)
    if (first_state is not ReadOutcome.ALLOWED
            or type(first_scope) is not ReadScope
            or first_scope.run_id != run_id):
        return DossierReadResult(DossierReadState.DENIED)
    try:
        data = read_owner_bound(first_scope)
        second_state, second_scope = authorize(request, run_id)
    except Exception:
        return DossierReadResult(DossierReadState.UNAVAILABLE)
    if second_state is ReadOutcome.UNAVAILABLE:
        return DossierReadResult(DossierReadState.UNAVAILABLE)
    if (second_state is not ReadOutcome.ALLOWED
            or type(second_scope) is not ReadScope
            or second_scope != first_scope):
        return DossierReadResult(DossierReadState.DENIED)
    # No projection of an unscoped payload. This is deliberately strict:
    # the reader must return a scope echo, not a bare Core Run envelope.
    if (type(data) is not dict or set(data) != {"scope", "dossier"}
            or type(data["scope"]) is not ReadScope
            or data["scope"] != first_scope
            or type(data["dossier"]) is not dict):
        return DossierReadResult(DossierReadState.DENIED)
    return DossierReadResult(DossierReadState.ALLOWED, data["dossier"])
