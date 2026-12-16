"""LAB only. Check a stop/start of the installed technical project, without reseeding."""
import hashlib
import json
from oci_transport import require

# Include the original opened_at and complete rows so even a new seed with the
# same public IDs is distinguishable. Only the digest leaves the process.
SNAPSHOT = """
SELECT json_build_object('server', pg_postmaster_start_time(), 'rows',
    (SELECT json_build_array(i, r, a, b, e)
     FROM aiops.incidents i JOIN aiops.runs r USING (incident_id)
     JOIN aiops.twin_edges e ON e.edge_id='EDGE-CI-01' AND e.relation_type='depends'
     JOIN aiops.twin_nodes a ON a.node_id=e.source_id
     JOIN aiops.twin_nodes b ON b.node_id=e.target_id
     WHERE i.incident_id='INC-CI-CONTEXT' AND i.synthetic IS TRUE
       AND i.opened_at IS NOT NULL AND r.run_id='RUN-CI-CONTEXT'
       AND a.node_id='NODE-CI-ROOT' AND b.node_id='NODE-CI-CHILD'))
"""


def fingerprint(snapshot):
    rows = snapshot["rows"]
    require(isinstance(rows, list) and len(rows) == 5 and
            all(isinstance(row, dict) and row for row in rows), "missing seed linkage")
    require(isinstance(snapshot["server"], str) and snapshot["server"], "missing server start")
    return hashlib.sha256(json.dumps(rows, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def verify_restart(run, sql, docker, ids, daemon):
    require(len(ids) == 13 and "postgres" in ids and
            len({v["container_id"] for v in ids.values()}) == 13, "technical inventory")
    def inspect(running):
        require(docker("info", "--format", "{{.ID}}") == daemon, "receiver changed")
        times = {}
        for role, expected in sorted(ids.items()):
            row, = json.loads(docker("inspect", expected["container_id"]))
            state = row["State"]
            require(row["Id"] == expected["container_id"] and row["Image"] == expected["image_id"]
                    and state["Running"] is running, "unexpected container state: " + role)
            if running:
                require(state["Status"] == "running" and state["StartedAt"] and
                        state.get("Health", {}).get("Status") == expected["health"], "health: " + role)
                times[role] = state["StartedAt"]
            else:
                require(state["Status"] == "exited", "stop incomplete: " + role)
        return times

    start = inspect(True)
    before = sql(SNAPSHOT)
    initial = fingerprint(before)
    run("stop", timeout=120)
    inspect(False)
    run("up", "-d", "--no-recreate", "--no-build", "--pull", "never",
        "--wait", "--wait-timeout", "300", timeout=360)
    end = inspect(True)
    require(all(end[k] != start[k] for k in start), "unchanged start time")
    after = sql(SNAPSHOT)
    final = fingerprint(after)
    require(before["server"] != after["server"], "PostgreSQL did not restart")
    require(initial == final, "seed changed across restart")
    return {"classification": "V3_TECHNICAL_STOP_START_SYNTHETIC_SEED", "result": "PASS",
            "before_sha256": initial, "after_sha256": final, "receiver_daemon": daemon,
            "postgres_before": before["server"], "postgres_after": after["server"],
            "restarted_services": sorted(end), "reseeded": False, "runtime_qualified": False,
            "backup_restore_qualified": False, "production_authorized": False}
