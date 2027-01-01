"""Cross-check using generated archives only, never production data."""
import json
from pathlib import Path
from check_enterprise_twin_cmdb import (
    PROFILES, check, cmdb_graph, dc, digest, expanded, ingest, smoke_rows,
)
import tempfile


def fixture(profile):
    graph = cmdb_graph(profile is dc)
    at = "2026-01-01T10:00:00Z"
    rows = list(smoke_rows(profile))
    for row in rows:
        name, rid, iid = row["scenario_id"], row["run_id"], row["incident_id"]
        records = profile.batch(name, 1, at)
        inc, = ingest(records)["incidents"]
        refs, signals = [], []
        for signal in inc["evidence"]:
            h = digest(dict(run_id=rid, incident_id=iid, signal=signal,
                            correlation_id=inc["id"], resource=inc["resource"]))
            ref = dict(evidence_id="EVD-" + h[:16].upper(), payload_hash=h)
            refs.append(ref)
            signals.append(dict(ref, signal=signal))
        details = dict(root=row["asset_id"], run_id=rid, policy="DENY", production_authorized=False,
                       evidence=refs, verified_signals=signals)
        projection = graph.project(details, dict(run_id=rid, incident_id=iid))
        unit, base, fault = profile.BY_ID[name][4:7]
        row.update(evidence=refs, projection_sha256=digest(projection),
                   binding_sha256=projection["scenario_bindings"][0]["binding_sha256"],
                   classification="MODEL_GENERATED_PERSISTED", actual_recovery="N/M",
                   qualification="PASS_MODELED_PERSISTENCE", action_executed=False,
                   production_authorized=False, signals=4, batch_sha256=digest(records),
                   unit=unit, modeled_baseline=base, modeled_incident=fault)
    return dict(classification=next(k for k,v in PROFILES.items() if v is profile),
                production_authorized=False, operational_decision="DENY", result="PASS",
                worker_executions=0, real_ai="NOT_RUN", independent_verify="NOT_RUN",
                idempotent_replays=len(rows), source_sha="a"*40, campaign_at=at,
                catalog_sha256=profile.describe(graph)["catalog_sha256"],
                distinct_runs=len(rows), distinct_evidence=len(rows)*4, scenarios=rows)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        paths = [Path(folder) / (p.__name__ + ".json") for p in (dc, expanded)]
        for path, profile in zip(paths, (dc, expanded)):
            path.write_text(json.dumps(fixture(profile)))
        archives = [json.loads(p.read_text()) for p in paths]
        print(check(archives))
        first, second = archives[0]["scenarios"][:2]
        first["run_id"], second["run_id"] = second["run_id"], first["run_id"]
        try:
            check(archives)
        except ValueError as exc:
            if "foreign Evidence payload" not in str(exc):
                raise
            print("cross-run evidence rejected")
        else:
            raise AssertionError("mixed runs accepted")
