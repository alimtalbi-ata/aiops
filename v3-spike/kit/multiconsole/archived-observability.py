"""Generate native Prometheus/Grafana historical observation inputs from one qualified archive.

No incident replay, inference, operational action or live telemetry claim.
Prometheus backfill and native UI must be qualified separately.
"""
import datetime
import hashlib
import json
import pathlib
import statistics
import sys
import zipfile

ARCHIVE = "bc8b8b2b2a4b8a6924607d4f3118accd493fcc40965fc693f45c547bbc5ca3e5"
SOURCE = "62f3cdb38baf0c8c6f8b7fcede8177d15ff2bbd3"
BINDING = "97f94ef543619b0325ba12746691e5d975781bfae31340807b84d770d8a9063d"
REPORT = "f6dd1ddb7573609a811c3f2efaafa5a002b3e08ccd40c140c8a950bf96cdac38"
NATIVE = "50d1329a065f910cc279bd4cb1f7c9241286574a7ee20b377aed7f2a0eee52e3"
PHASES = ("baseline", "incident", "after")
EXPECTED = {
    "RUN-F86D591D7ECBCE98": ("VCENTER_API_DOWN", "RECOVERED", (5, 0, 5)),
    "RUN-100D793C5F2D1DC2": ("NAS_PROTOCOL_UNAVAILABLE", "NOT_RECOVERED", (5, 0, 0)),
}
DS = {"type": "prometheus", "uid": "v3-archived-lab-prometheus"}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def canonical(d):
    return json.dumps(d, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False).encode("ascii")


def dump(path, obj):
    with path.open("x") as f:
        json.dump(obj, f, sort_keys=True, indent=2, allow_nan=False)
        f.write("\n")


def timestamp(value):
    dt = datetime.datetime.fromisoformat(value.replace("Z", "+00:00"))
    require(dt.tzinfo is not None, "UTC observation required")
    # Prometheus stores milliseconds; preserve exact original microseconds in provenance.
    return int(dt.timestamp() * 1000)


def generate(archive, out):
    with archive.open("rb") as f:
        require(hashlib.file_digest(f, "sha256").hexdigest() == ARCHIVE, "archive identity")
    with zipfile.ZipFile(archive) as z:
        def read(name, digest):
            raw = z.read("business/" + name)
            require(sha(raw) == digest, "member identity: " + name)
            return json.loads(raw)
        b = read("enterprise-installed-measured-binding.json", BINDING)
        r = read("enterprise-worker-report.json", REPORT)
        n = read("enterprise-installed-native-console-receipt.json", NATIVE)
    h = b["binding"]
    require(b["result"] == h["result"] == n["result"] == "PASS" and
            b["product_source_sha"] == h["source_sha"] == n["product_source_sha"] == r["source_sha"] == SOURCE,
            "qualified source")
    require(b["runtime_attested_at_export"] is True and h["historical_only"] is True and
            h["current_runtime_attested"] is False and n["historical_dossiers_only"] is True and
            all(x["production_authorized"] is False for x in (b, h, n, r)), "historical scope")
    require(sha(canonical(h)) == b["binding_sha256"] and sha(canonical(r)) == h["report_sha256"],
            "canonical binding/report")
    cases = {c["run_id"]: c for c in h["cases"]}
    reports = {c["run_id"]: c for c in r["cases"]}
    require(set(cases) == set(reports) == set(n["run_ids"]) == set(EXPECTED) and n["evidence_count"] == 14,
            "episode inventory")
    metrics = {"aiops_lab_historical_probe_success": [], "aiops_lab_historical_probe_elapsed_seconds": []}
    phases = []
    histories = []
    evidence = set()
    for rid, (family, verdict, counts) in EXPECTED.items():
        c, report = cases[rid], reports[rid]
        v = report["verify"]["record"]["verification"]
        require(c["incident_type"] == v["incident_type"] == family and c["verdict"] == v["component_verdict"] == verdict
                and c["measurements"] == v["measurements"] and v["run_id"] == rid and v["incident_id"] == c["incident_id"]
                and c["workflow_id"] == report["temporal_history"]["workflow_id"] == rid
                and c["history_sha256"] == report["temporal_history"]["history_sha256"], "case receipt concordance")
        for ev in c["original_evidence"] + c["comparison_evidence"]:
            evidence.add(ev["evidence_id"])
        histories.append({"run_id": rid, "incident_id": c["incident_id"], "comparison_run_id": c["comparison_run_id"],
                          "verdict": verdict, "workflow_id": rid, "history_sha256": c["history_sha256"],
                          "events": report["temporal_history"]["history_event_count"], "verify_sha256": c["verify_sha256"],
                          "operational_decision": c["operational_decision"]})
        for phase, count in zip(PHASES, counts):
            p = c["measurements"][phase]
            samples = p["samples"]
            ts = timestamp(p["observed_at"])
            require(len(samples) == 5 and sum(s["status"] == "SUCCESS" for s in samples) == count, "probe verdict")
            for i, s in enumerate(samples, 1):
                require(s["status"] in ("SUCCESS", "UNAVAILABLE") and type(s["elapsed_ns"]) is int and s["elapsed_ns"] >= 0,
                        "probe sample")
                labels = '{incident_type="' + family + '",phase="' + phase + '",provenance="archived_lab_receipt",run_id="' + rid + '",sample="' + str(i) + '"}'
                t = str(ts // 1000) + "." + str(ts % 1000).zfill(3)
                metrics["aiops_lab_historical_probe_success"].append(labels + " " + str(int(s["status"] == "SUCCESS")) + " " + t)
                metrics["aiops_lab_historical_probe_elapsed_seconds"].append(labels + " " + format(s["elapsed_ns"] / 1e9, ".9f") + " " + t)
            phases.append({"run_id": rid, "family": family, "phase": phase, "timestamp_ms": ts,
                           "observed_at_original": p["observed_at"], "success": count, "samples": 5,
                           "median_elapsed_ms": statistics.median(s["elapsed_ns"] for s in samples) / 1e6})
    require(len(evidence) == 14 and len(phases) == 6 and all(len(v) == 30 for v in metrics.values()), "sample closure")
    end = max(p["timestamp_ms"] for p in phases) // 1000 + 2
    start = min(p["timestamp_ms"] for p in phases) // 1000 - 10
    require(end - start < 300, "fixed archive query window")
    lines = []
    for metric, samples in metrics.items():
        lines += ["# HELP " + metric + " Archived LAB proxy observation, not current health.", "# TYPE " + metric + " gauge"]
        lines += [metric + s for s in samples]
    lines.append("# EOF")
    panels, checks = [], []
    def query(metric, rid, phase, agg):
        return agg + '(max_over_time(' + metric + '{run_id="' + rid + '",phase="' + phase + '",provenance="archived_lab_receipt"}[5m] @ ' + str(end) + '))'
    for i, p in enumerate(phases):
        rid, phase = p["run_id"], p["phase"]
        success = query("aiops_lab_historical_probe_success", rid, phase, "sum")
        count = query("aiops_lab_historical_probe_success", rid, phase, "count")
        # quantile aggregation has an additional scalar argument.
        elapsed = query("aiops_lab_historical_probe_elapsed_seconds", rid, phase, "max")
        median = "1000 * quantile(0.5," + elapsed[len("max("):-1] + ")"
        checks.extend([{"expr": success, "expected": p["success"]}, {"expr": count, "expected": 5},
                       {"expr": median, "expected": p["median_elapsed_ms"]}])
        x, y = (i % 3) * 8, 3 + (i // 3) * 9
        panels.append({"id": 10+i, "type": "stat", "title": p["family"] + " / " + phase,
                       "description": rid + " | " + p["observed_at_original"] + " | archived probe successes, not live.",
                       "datasource": DS, "gridPos": {"x": x, "y": y, "w": 8, "h": 5},
                       "targets": [{"refId": "A", "expr": success, "instant": True, "range": False, "legendFormat": "Sondes OK / 5", "datasource": DS}],
                       "fieldConfig": {"defaults": {"min": 0, "max": 5, "decimals": 0, "thresholds": {"mode": "absolute", "steps": [{"color": "red", "value": None}, {"color": "green", "value": 5}]}}, "overrides": []},
                       "options": {"reduceOptions": {"calcs": ["lastNotNull"]}, "graphMode": "none", "colorMode": "value", "textMode": "value_and_name"}})
        panels.append({"id": 20+i, "type": "stat", "title": "Durée médiane de sonde (ms) / " + phase,
                       "description": "Temps de mesure, y compris les échecs. Ne mesure pas la latence métier.",
                       "datasource": DS, "gridPos": {"x": x, "y": y+5, "w": 8, "h": 4},
                       "targets": [{"refId": "A", "expr": median, "instant": True, "range": False, "datasource": DS}],
                       "fieldConfig": {"defaults": {"unit": "ms", "decimals": 3}, "overrides": []},
                       "options": {"reduceOptions": {"calcs": ["lastNotNull"]}, "graphMode": "none", "colorMode": "none"}})
    panels.append({"id": 1, "type": "text", "title": "RELECTURE HISTORIQUE LAB — aucune télémétrie live",
                   "gridPos": {"x": 0, "y": 0, "w": 24, "h": 3},
                   "options": {"mode": "markdown", "content": "Campagne OCI 47923109976 · 2 incidents · 30 sondes mesurées · 14 Evidence. Cibles proxy LAB, DENY production. Timestamps originaux, précision Prometheus à la milliseconde."}})
    out.mkdir(mode=0o700)
    (out/"probes.openmetrics").write_text("\n".join(lines)+"\n")
    dump(out/"query-checks.json", {"time": end, "checks": checks, "phases": phases})
    dump(out/"dashboard.json", {"uid": "v3-archived-lab-probes", "title": "AIOPS V3 | Mesures historiques LAB", "schemaVersion": 39,
                                "version": 1, "editable": False, "refresh": "", "timezone": "utc", "tags": ["historical", "lab", "not-live"],
                                "time": {"from": datetime.datetime.fromtimestamp(start, datetime.timezone.utc).isoformat(),
                                         "to": datetime.datetime.fromtimestamp(end, datetime.timezone.utc).isoformat()}, "panels": panels})
    dump(out/"provenance.json", {"classification": "V3_ARCHIVED_OBSERVABILITY_INPUT_ONLY", "source_sha": SOURCE,
                                "archive_sha256": ARCHIVE, "binding_sha256": b["binding_sha256"], "histories": histories,
                                "samples": 60, "query_checks": len(checks), "historical_only": True, "native_import_qualified": False,
                                "production_authorized": False, "files": {p.name: sha(p.read_bytes()) for p in out.iterdir()}})


if __name__ == "__main__":
    require(len(sys.argv) == 3, "archived-observability.py RECEIVER_ZIP NEW_OUTPUT_DIR")
    generate(pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2]))
