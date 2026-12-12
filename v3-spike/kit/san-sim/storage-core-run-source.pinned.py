"""Server-side read of a coordinator-bound Storage LAB Run. No route or writes."""
import re
from shared.db import db

SOURCE = "aiops-storage-sim-lab/v1"
BINDING = "V3_STORAGE_LAB_CORE_BINDING_V1"
_RUN = r"RUN-[A-F0-9]{16}"
_FIELDS = {"classification", "scenario_id", "sim_run_id", "simulator_instance",
           "revision", "profile", "target", "input_sha256"}
_SQL = """
    SELECT r.run_id,r.incident_id,r.mode,r.scenario_id,r.status,r.version,
           i.synthetic,i.source,i.state,i.payload
      FROM aiops.runs r JOIN aiops.incidents i USING (incident_id)
     WHERE r.run_id=%s
"""


def _matches(value, expression):
    return type(value) is str and re.fullmatch(expression, value) is not None


def read_storage_selection(run_id):
    """Use Core's own database connection and a service-owned intake binding.

    The caller must enforce the coordinator's LAB access rights before use.
    This is not a public lookup, an intake writer, or action authorization.
    """
    if not _matches(run_id, _RUN):
        raise ValueError("invalid_storage_run_id")
    with db() as c:
        c.execute("SET TRANSACTION READ ONLY")
        row = c.execute(_SQL, (run_id,)).fetchone()
    if row is None:
        raise ValueError("storage_run_not_found")
    rid, iid, mode, scenario, status, version, synthetic, source, state, p = row
    if not (rid == run_id and _matches(iid, r"INC-[A-Za-z0-9-]{1,90}")
            and mode == "DEMO" and status == "CREATED" and synthetic is True
            and source == SOURCE and state == "OPEN" and type(version) is int
            and 0 < version <= 2**53-1 and _matches(scenario, r"(SAN|NAS)_[A-Z0-9_]{2,64}")):
        raise ValueError("unqualified_storage_core_run")
    if not (type(p) is dict and set(p) == _FIELDS and p["classification"] == BINDING
            and p["scenario_id"] == scenario and _matches(p["sim_run_id"], _RUN)
            and p["sim_run_id"] != rid and _matches(p["simulator_instance"], r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}")
            and type(p["revision"]) is int and 0 < p["revision"] <= 2**53-1
            and _matches(p["profile"], r"[a-z0-9][a-z0-9-]{0,40}")
            and p["target"] in ("lab-array-01", "lab-nas-share-01")
            and _matches(p["input_sha256"], r"[a-f0-9]{64}")):
        raise ValueError("unqualified_storage_core_binding")
    return {"run_id":rid, "incident_id":iid, "version":version, "mode":mode,
            "status":status, "synthetic":synthetic,
            **{k:p[k] for k in _FIELDS if k != "classification"}}
