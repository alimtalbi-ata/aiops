"""Private host adapter. Never register the reader on the public Demo launcher."""
import re

from portal.e17_authorized_dossier_read import DossierReadState
from observed_e17_play_store import read_ontap_dossier


def gamma_ontap_panel(request, run_id, *, scoped, owners, grant_store, plays, adapter):
    """Build a bounded view using the caller's live portal request on each read."""
    if type(run_id) is not str or not re.fullmatch(r"RUN-[A-F0-9]{16}", run_id):
        return None
    result = read_ontap_dossier(request, run_id, scoped=scoped, owners=owners,
                                grant_store=grant_store, plays=plays, adapter=adapter)
    if result.state is not DossierReadState.ALLOWED:
        return None
    dossier = result.data
    source, symptoms = dossier["presentation"], dossier["symptoms"]
    if (source["core_run_id"] != run_id or dossier["synthetic_ui_fixture"] is not True
            or source["source_packet_bytes_verified"] is not True
            or dossier["production_authorized"] is not False):
        return None
    rows = []
    for phase, obs, signal in zip(("BASELINE", "DEGRADED", "RESTORED"),
                                  source["observations"], symptoms["observations"], strict=True):
        if obs["phase"] != phase or signal["phase"] != phase:
            return None
        rows.append(dict(phase=phase, revision=obs["revision"], evidence=obs["evidence_id"],
                         active=signal["active_paths"], expected=signal["expected_paths"]))
    # Timeline comes from the same authorized E17 read, not browser-supplied phases.
    timeline = [dict(phase=row["phase"], revision=row["revision"],
                     evidence_id=row["evidence"], source="SYNTHETIC_LAB") for row in rows]
    return dict(schema="gamma.ontap.synthetic-paths.v1", run=run_id,
                incident=dossier["incident_id"], observations=rows,
                timeline=timeline, core_admitted=False,
                diagnosis_status="NOT_EXECUTED", remediation_status="NOT_EXECUTED")


def gamma_enterprise_evidence_panel(request, run_id, *, scoped, owners,
                                    grant_store, plays, adapter, receipts,
                                    enterprise_adapter):
    """Host-only Enterprise readback for an E17-authorized operator session.

    The browser supplies only run_id; Enterprise authorization, receipts and
    credentials remain on the host. This function performs no POST or Core write.
    """
    if type(run_id) is not str or not re.fullmatch(r"RUN-[A-F0-9]{16}", run_id):
        return None
    authorized = read_ontap_dossier(
        request, run_id, scoped=scoped, owners=owners,
        grant_store=grant_store, plays=plays, adapter=adapter)
    if authorized.state is not DossierReadState.ALLOWED:
        return None
    dossier = authorized.data
    if (type(dossier) is not dict or dossier.get("synthetic_ui_fixture") is not True
            or dossier.get("production_authorized") is not False
            or type(dossier.get("presentation")) is not dict
            or dossier["presentation"].get("core_run_id") != run_id
            or dossier["presentation"].get("source_packet_bytes_verified") is not True):
        return None
    observations = dossier["presentation"].get("observations")
    if (type(observations) is not list or len(observations) != 3
            or any(type(obs) is not dict or obs.get("phase") != phase
                   for obs, phase in zip(observations,
                       ("BASELINE", "DEGRADED", "RESTORED"), strict=True))):
        return None
    authorization = getattr(enterprise_adapter, "authorization", None)
    if (type(authorization) is not dict
            or authorization.get("authorized") is not True
            or authorization.get("tenant_id") != dossier["presentation"].get("tenant_id")
            or authorization.get("core_run_id") != run_id
            or not callable(getattr(enterprise_adapter, "verify_three_phase_sources", None))):
        return None
    if (type(receipts) is not list or len(receipts) != 3
            or any(type(item) is not dict or item.get("phase") != phase
                   or item.get("core_run_id") != run_id
                   or item.get("tenant_id") != dossier["presentation"].get("tenant_id")
                   for item, phase in zip(receipts,
                       ("BASELINE", "DEGRADED", "RESTORED"), strict=True))):
        return None
    verified = enterprise_adapter.verify_three_phase_sources(receipts)
    if (type(verified) is not dict
            or verified.get("schema") != "aiops.demo.enterprise-three-phase-readback.v1"
            or verified.get("source_readback_verified") is not True
            or verified.get("source_to_core_provenance_verified") is not False
            or verified.get("source_evidence_attached_to_core") is not False
            or verified.get("tenant_acl_qualified") is not False
            or verified.get("core_admitted") is not False):
        return None
    phases = verified.get("phases")
    if (type(phases) is not list or len(phases) != 3
            or any(type(row) is not dict
                   or row.get("phase") != expected
                   or row.get("external_id") != receipt.get("external_id")
                   or row.get("evidence_id") != receipt.get("evidence_id")
                   or row.get("source_sha256") != receipt.get("source_sha256")
                   or type(row.get("evidence_id")) is not str
                   or not row["evidence_id"]
                   or type(row.get("source_sha256")) is not str
                   or len(row["source_sha256"]) != 64
                   or any(ch not in "0123456789abcdef" for ch in row["source_sha256"])
                   for row, receipt, expected in zip(
                       phases, receipts, ("BASELINE", "DEGRADED", "RESTORED"), strict=True))):
        return None
    return verified


def make_gamma_enterprise_reader(*, scoped, owners, grant_store, plays,
                                 adapter, receipts_for_run, enterprise_adapter_for_run):
    """Create the opt-in http_demo.server(ontap_enterprise_reader=...) callback.

    Trusted host code owns all dependencies and per-Run receipt/credential lookup.
    No browser-controlled tenant, bearer, Evidence IDs or receipt bytes are accepted.
    """
    if not callable(receipts_for_run) or not callable(enterprise_adapter_for_run):
        raise ValueError("trusted per-run providers required")

    def read(request, run_id):
        if type(run_id) is not str or not re.fullmatch(r"RUN-[A-F0-9]{16}", run_id):
            return None
        # Fail closed before looking up Enterprise credentials or receipts.
        # The panel independently revalidates E17 after the provider lookup.
        authorized = read_ontap_dossier(
            request, run_id, scoped=scoped, owners=owners,
            grant_store=grant_store, plays=plays, adapter=adapter)
        if authorized.state is not DossierReadState.ALLOWED:
            return None
        dossier = authorized.data
        if (type(dossier) is not dict
                or dossier.get("synthetic_ui_fixture") is not True
                or dossier.get("production_authorized") is not False
                or type(dossier.get("presentation")) is not dict
                or dossier["presentation"].get("core_run_id") != run_id
                or dossier["presentation"].get("source_packet_bytes_verified") is not True
                or type(dossier["presentation"].get("tenant_id")) is not str
                or not dossier["presentation"]["tenant_id"]
                or type(dossier["presentation"].get("observations")) is not list
                or len(dossier["presentation"]["observations"]) != 3
                or any(type(obs) is not dict or obs.get("phase") != phase
                       for obs, phase in zip(dossier["presentation"]["observations"],
                                             ("BASELINE", "DEGRADED", "RESTORED")))):
            return None
        receipts = receipts_for_run(run_id)
        enterprise_adapter = enterprise_adapter_for_run(run_id)
        return gamma_enterprise_evidence_panel(
            request, run_id, scoped=scoped, owners=owners,
            grant_store=grant_store, plays=plays, adapter=adapter,
            receipts=receipts, enterprise_adapter=enterprise_adapter)

    return read


def make_gamma_ontap_server(*, open_context, receipts_for_run,
                            enterprise_adapter_for_run, publication_for_run,
                            core_port, core_token, port=0):
    """Private loopback only, behind a trusted same-process portal host.

    open_context() yields keyword arguments scoped, owners, grant_store,
    plays and adapter with request-local SQLite connections. The host must
    share the portal session registry and forward the original Cookie fields.
    """
    from functools import partial
    from starlette.requests import Request
    from core_read import read_run
    from http_demo import server
    from observed_e17_play_store import make_gamma_core_mapping_reader

    if not all(map(callable, (open_context, receipts_for_run,
                              enterprise_adapter_for_run, publication_for_run))):
        raise ValueError("trusted ONTAP providers required")

    def bridge(factory, **options):
        def read(handler, run_id):
            # Preserve duplicates for the portal's cookie ambiguity check.
            cookies = handler.headers.get_all("Cookie", [])
            request = Request({"type": "http", "headers": [
                (b"cookie", value.encode("latin-1")) for value in cookies]})
            with open_context() as context:
                return factory(**context, **options)(request, run_id)
        return read

    def observations(**context):
        return partial(gamma_ontap_panel, **context)

    return server(
        port=port,
        ontap_observations_reader=bridge(observations),
        ontap_enterprise_reader=bridge(
            make_gamma_enterprise_reader, receipts_for_run=receipts_for_run,
            enterprise_adapter_for_run=enterprise_adapter_for_run),
        ontap_core_mapping_reader=bridge(
            make_gamma_core_mapping_reader, publication_for_run=publication_for_run,
            published_adapter_for_run=enterprise_adapter_for_run,
            core_read_run=partial(read_run, core_port, core_token)))
