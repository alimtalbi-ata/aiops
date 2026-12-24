"""Fail-closed, read-only GAMMA view model for optional signed Demo storage catalog.

No Enterprise imports, network, Docker, file writes, or action authority.
"""
import json
import sys
from multivendor_catalog import simulator_scenario

SOURCE_BLOB = "e67515adb6d0f4dfa9317d919e9ac17eb69b4018"
FAMILIES = {"block": {"powermax", "powerstore", "flasharray", "ontap"},
            "nas": {"ontap-nas", "flashblade", "powerscale"}}
FAULTS = {"block": {"capacity", "path-loss", "replication-link",
                     "replication-lag", "snapshot-failure", "snapshot-copy-lag"},
          "nas": {"nfs-unavailable", "smb-unavailable", "quota-saturated",
                   "snapshot-failure", "replication-link", "replication-lag"}}
DENIED = ("real_io_qualified", "enterprise_evidence_qualified",
          "enterprise_verify_qualified", "gamma_readback_qualified")

def view(doc):
    if not isinstance(doc, dict) or doc.get("schema") != "aiops.demo.storage-catalog.v1":
        raise ValueError("unknown storage catalog schema")
    if doc.get("classification") != "MODEL_GENERATED":
        raise ValueError("untrusted classification")
    if doc.get("production_authorized") is not False or doc.get("enterprise_dependency") is not False:
        raise ValueError("unsafe demo authority/dependency")
    if doc.get("san_scenarios_qualified") is not False or doc.get("san_profiles") != ["brocade-fos", "cisco-mds", "iscsi"]:
        raise ValueError("unsupported SAN declaration")
    if doc.get("source_blob_sha") != SOURCE_BLOB:
        raise ValueError("missing source provenance")
    rows = doc.get("scenarios")
    if not isinstance(rows, list) or len(rows) != 42:
        raise ValueError("incomplete storage coverage")
    seen = set()
    resolved_rows = []
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("invalid scenario")
        family, profile, fault = row.get("family"), row.get("profile"), row.get("scenario")
        if family not in FAMILIES or profile not in FAMILIES[family] or fault not in FAULTS[family]:
            raise ValueError("unknown profile/scenario")
        expected = f"storage.{family}.{profile}.{fault}"
        if row.get("id") != expected or expected in seen:
            raise ValueError("duplicate or inconsistent scenario")
        if row.get("simulation_level") != "LOGICAL_MODEL" or any(row.get(k) is not False for k in DENIED):
            raise ValueError("unqualified evidence or I/O claim")
        engine_key = simulator_scenario(family, fault)
        if row.get("simulator_scenario", engine_key) != engine_key:
            raise ValueError("invalid simulator scenario binding")
        # A legacy signed v1 catalog may omit the additive field.
        resolved_rows.append({**row, "simulator_scenario": engine_key})
        seen.add(expected)
    expected_ids = {f"storage.{family}.{profile}.{fault}" for family in FAMILIES
                    for profile in FAMILIES[family] for fault in FAULTS[family]}
    if seen != expected_ids:
        raise ValueError("missing scenario")
    return {"schema": "aiops.gamma.demo-storage-view.v1",
            "source_schema": doc["schema"], "source_blob_sha": doc["source_blob_sha"],
            "classification": "MODEL_GENERATED", "read_only": True,
            "connected_to_enterprise": False, "enterprise_evidence_qualified": False,
            "enterprise_verify_qualified": False, "real_io_qualified": False,
            "production_authorized": False, "scenarios": sorted(resolved_rows, key=lambda x: x["id"])}

if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: gamma_storage_catalog.py signed-catalog.json")
    with open(sys.argv[1], encoding="utf-8") as stream:
        print(json.dumps(view(json.load(stream)), sort_keys=True))
