"""Read-only semantic verification shared by source and restored PostgreSQL."""
import json
from named_e17_native_readback import (
    pins, sql_query, validate_sql, reconciliation_snapshot, require, digest,
)

def verify(sql, episode, report, native, core_readback):
    def read(statement):
        value = sql(statement)
        return value.decode().strip() if isinstance(value, bytes) else value
    p = pins(episode, report)
    require(core_readback["classification"] == "V3_E17_CORE_NATIVE_RECONCILIATION_READBACK"
            and core_readback["run_id"] == p["run_id"]
            and core_readback["production_authorized"] is False
            and core_readback["native_sha256"] == digest(core_readback["native"]),
            "invalid source reconciliation readback")
    restored = validate_sql(json.loads(read(sql_query(p))), p)
    require(restored == native, "named PostgreSQL native evidence differs")
    reconciliation = reconciliation_snapshot(read, p["run_id"])
    require(reconciliation == core_readback["native"],
            "named PostgreSQL reconciliation differs")
    require(reconciliation["stage"] == "PASS" and reconciliation["learn"] == "PENDING"
            and reconciliation["commands"] == 2, "unexpected terminal state")
    return {"run_id": p["run_id"], "comparison_run_id": p["comparison_run_id"],
            "native_sha256": digest(restored),
            "reconciliation_sha256": digest(reconciliation),
            "production_authorized": False}
