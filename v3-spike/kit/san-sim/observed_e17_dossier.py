"""Private Demo LAB callback for the E17 read_owner_bound contract.

Only the Enterprise permission service may supply the scope. The trusted LAB
store must resolve the complete scope under a consistent snapshot, including
the incident and context fingerprint. Never use a browser receipt as a store.
"""
from copy import deepcopy

from observed_enterprise_exchange import reconcile_observed_sources_read_only
from observed_receiver_preflight import prepare_receiver_batch_from_play
from observed_source_presentation import project_observed_source_status

SCENARIO = "storage.block.ontap.path-loss"


def make_ontap_reader(*, load_bound_play, adapter):
    """Supply this callback to read_e17_dossier, never expose it as a route."""
    if not callable(load_bound_play):
        raise ValueError("authoritative LAB play lookup required")

    def read_owner_bound(scope):
        fields = ("issuer", "audience", "subject", "tenant", "run_id",
                  "incident_id", "context_sha256")
        if any(type(getattr(scope, k, None)) is not str or not getattr(scope, k).strip()
               for k in fields):
            raise ValueError("missing E17 scope")
        row = load_bound_play(scope)
        if (type(row) is not dict or row.get("scope") != scope
                or row.get("classification") != "SYNTHETIC_LAB_OBSERVED_DRAFTS"):
            raise ValueError("unbound LAB play")
        receipt = deepcopy(row["receipt"])
        tenant, run = scope.tenant, scope.run_id
        plan = prepare_receiver_batch_from_play(receipt, SCENARIO, tenant, run)
        if row.get("play_receipt_sha256") != plan["play_receipt_sha256"]:
            raise ValueError("LAB play changed")
        result = reconcile_observed_sources_read_only(receipt, SCENARIO, tenant, run,
                                                      adapter=adapter)
        if result.get("tenant_id") != tenant or result.get("core_run_id") != run:
            raise ValueError("foreign readback")
        presentation = project_observed_source_status(result, plan["observations"])
        return {"scope": scope, "dossier": {
            "incident_id": scope.incident_id, "synthetic_ui_fixture": True,
            "presentation": presentation, "production_authorized": False}}

    return read_owner_bound
