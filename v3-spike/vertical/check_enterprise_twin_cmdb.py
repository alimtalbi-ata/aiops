"""Offline contract smoke. Run from GAMMA vertical with adapter on PYTHONPATH."""
import argparse
import json
from pathlib import Path
import subprocess

import enterprise_catalog_v2 as expanded
import enterprise_datacenter_scenarios as dc
from enterprise_context import digest
from enterprise_twin_wire import serialize_graph_for_twin
from gamma_rag_score import cmdb_cases, cmdb_graph
from ingestion_demo import ingest

ADAPTER = Path(__file__).with_name("enterprise_twin_schema_adapter.cjs")
PROFILES = {"V3_DATACENTER_CMDB_PERSISTENCE": dc, "V3_EXPANDED_CMDB_PERSISTENCE": expanded}


def check_row(graph, row):
    run, incident = row["run_id"], row["incident_id"]
    roots = [row["asset_id"]]
    wire = serialize_graph_for_twin(graph, run_id=run, incident_id=incident, incident_roots=roots)
    result = subprocess.run(["node", str(ADAPTER)], input=json.dumps(wire), text=True,
                            capture_output=True, timeout=10)
    if result.returncode:
        raise ValueError(f"{run}: {result.stderr.strip()}")
    data = json.loads(result.stdout)
    inv = data["inventory"]
    edges = [dict(source_id=a, target_id=b, relation_type=r) for a, b, r in graph.edges]
    if (any(x["run_id"] != run or x["incident_id"] != incident
            or x["production_authorized"] is not False or x["operational_decision"] != "DENY"
            for x in (inv, data)) or data["causality_established"] is not False
            or inv["incident_roots"] != roots or inv["nodes"] != wire["graph"]["nodes"]
            or inv["edges"] != edges or data["node_count"] != len(graph.nodes)
            or data["edge_count"] != len(edges)):
        raise ValueError(f"{run}: changed Twin inventory or policy")


def smoke_rows(profile):
    for name in profile.BY_ID:
        records = profile.batch(name, 1, "2026-01-01T10:00:00Z")
        incident, = ingest(records)["incidents"]
        yield dict(scenario_id=name, run_id="RUN-" + digest(records)[:16].upper(),
                   incident_id="INC-CI-INGEST-" + digest(incident)[:32], asset_id=records[0]["resource"])


def check(archives):
    campaigns = {}
    for archive in archives:
        # Reuse GAMMA's verification of Evidence, incident, graph and scenario bindings.
        cmdb_cases(archive)
        profile = PROFILES[archive["classification"]]
        if profile in campaigns:
            raise ValueError("duplicate campaign profile")
        campaigns[profile] = archive["scenarios"]
    if archives and set(campaigns) != set(PROFILES.values()):
        raise ValueError("both CMDB profiles required")
    seen = set()
    for profile, size in ((dc, 27), (expanded, 16)):
        graph = cmdb_graph(profile is dc)
        rows = campaigns[profile] if archives else list(smoke_rows(profile))
        if len(rows) != size:
            raise ValueError("unexpected CMDB coverage")
        for row in rows:
            if row["run_id"] in seen:
                raise ValueError("reused run across campaigns")
            seen.add(row["run_id"])
            check_row(graph, row)
    return dict(mode="archive" if archives else "smoke", runs=len(seen),
                operational_decision="DENY", production_authorized=False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archives", type=Path, nargs=2, metavar=("DC", "EXPANDED"))
    args = parser.parse_args()
    print(json.dumps(check([json.loads(p.read_text()) for p in args.archives or []])))
