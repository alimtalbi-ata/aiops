"""Private Demo LAB callback for the E17 read_owner_bound contract.

Only the Enterprise permission service may supply the scope. The trusted LAB
store must resolve the complete scope under a consistent snapshot, including
the incident and context fingerprint. Never use a browser receipt as a store.
"""
import re
from copy import deepcopy

from ontap_path_symptoms import project_ontap_path_symptoms
from observed_enterprise_exchange import reconcile_observed_sources_read_only
from observed_receiver_preflight import prepare_receiver_batch_from_play
from observed_source_presentation import project_observed_source_status

SCENARIO = "storage.block.ontap.path-loss"


def checked_ids(ids):
    """The pinned Evidence service generates EVD- followed by 16 hex digits."""
    if (type(ids) is not list or len(ids) != 3
            or any(type(eid) is not str or not re.fullmatch(r"EVD-[A-F0-9]{16}", eid)
                   for eid in ids) or len(set(ids)) != 3):
        raise ValueError("three distinct Evidence identities required")
    return tuple(ids)


class _BoundSources:
    """Check the server's Evidence identity in addition to the packet bytes."""

    def __init__(self, adapter, observations, ids):
        self.authorize = adapter.authorize
        self._get = adapter.read_source
        self._expected = {item["external_id"]: eid
                          for item, eid in zip(observations, ids, strict=True)}

    def read_source(self, tenant, run, external_id):
        expected = self._expected[external_id]
        source = self._get(tenant, run, external_id)
        if type(source) is not dict or source.get("evidence_id") != expected:
            raise ValueError("Evidence identity mismatch")
        return source


def verify_bound_sources(receipt, plan, ids, *, adapter):
    """Reconcile against server IDs and bytes using only the two read operations."""
    sources = _BoundSources(adapter, plan["observations"], ids)
    tenant, run = plan["tenant_id"], plan["core_run_id"]
    result = reconcile_observed_sources_read_only(receipt, SCENARIO, tenant, run,
                                                  adapter=sources)
    if result.get("tenant_id") != tenant or result.get("core_run_id") != run:
        raise ValueError("foreign readback")
    return project_observed_source_status(result, plan["observations"])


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
        ids = checked_ids(row.get("evidence_ids"))
        presentation = verify_bound_sources(receipt, plan, ids, adapter=adapter)
        # No raw response fields are forwarded. The phase order and revisions
        # were validated against the original packets before the three GETs.
        for item, phase, eid in zip(presentation["observations"], receipt["phases"], ids, strict=True):
            item.update(revision=phase["revision"], evidence_id=eid)
        return {"scope": scope, "dossier": {
            "symptoms": project_ontap_path_symptoms(receipt),
            "incident_id": scope.incident_id, "synthetic_ui_fixture": True,
            "presentation": presentation, "production_authorized": False}}

    return read_owner_bound
