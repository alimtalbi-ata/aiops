"""Private, read-only operator adapter for persisted E33 LAB measurements.

The deployment must provide independent historical read authorization;
a live session or an action approval alone is insufficient.
"""
from portal.e17_identity_binding import _live_session
from core.v3_e33_verify_receipt import project_lab_verify_receipt
from shared.db import db


def read_for_operator(request, run_id, *, authorize_read):
    """No public route; authorize_read must be supplied by the trusted runtime."""
    if not callable(authorize_read):
        raise ValueError("historical read authorization required")
    session = _live_session(request)
    if session is None or session.identity.tenant_id != "synthetic-demo":
        return None
    if authorize_read(session.identity, run_id) is not True:
        return None
    with db() as c:
        c.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        view = project_lab_verify_receipt(c, run_id, authorized_tenant=session.identity.tenant_id)
    if (_live_session(request) is not session
        or authorize_read(session.identity, run_id) is not True):
        return None
    return view
