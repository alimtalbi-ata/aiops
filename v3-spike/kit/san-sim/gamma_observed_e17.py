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
