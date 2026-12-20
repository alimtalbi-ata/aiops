"""Receipt replay and separate measured synthetic control. No OCI mutation."""
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
import json
import runpy
import sys
import threading
import time
import zipfile

from analyst_critic import analyze, critique
from ingestion_demo import ingest
from installed_latency_845 import check, signals, SOURCE
from rca_preview import preview
from vertical_demo import execute

HERE = Path(__file__).resolve().parent
ARCHIVE = "5ebc69441731e2993bbab62902738eec4e4bf7b1242679beafc996551b17047d"
RECEIVER = "2872aa50c70ff0f7957167e192e3c88c6e84d890"


def review(evidence):
    context = dict(classification="SYNTHETIC_LAB_CONTEXT", evidence=evidence,
                   production_authorized=False)
    analyst = analyze(context)
    critic = critique(analyst, context)
    check(analyst["root_cause"] == "UNKNOWN" and analyst["confidence"] is None
          and not critic["causality_established"] and critic["operational_decision"] == "DENY",
          "unsupported claim")
    return analyst, critic


def replay(path, data):
    with path.open("rb") as stream:
        check(sha256(stream.read()).hexdigest() == ARCHIVE, "archive identity")
        with zipfile.ZipFile(stream) as z:
            def read(name):
                key, = [f for f in z.namelist() if f.endswith("/"+name)]
                return z.read(key)
            report = json.loads(read("latency-845/report.json"))
            startup = json.loads(read("combined-startup.json"))
            check(report == data["installed"] and report["receiver_sha"] == RECEIVER
                  and report["source_sha"] == startup["source_sha"] == SOURCE
                  and report["producer_run"] == startup["producer_run"] == 50549280079
                  and startup["result"] == report["result"] == "PASS", "receiver binding")
            check(json.loads(read("campaign-inventory.json"))["campaign_executed"] is False
                  and json.loads(read("appliance-admission.json"))["appliance_campaign_executed"] is False
                  and report["ai_runtime_enabled"] is False and report["dispatcher"] == "NO_LOCAL_DISPATCH"
                  and report["production_authorized"] is False, "scope changed")
            for name, digest in report["screenshots"].items():
                check(sha256(read("latency-845/"+name+".png")).hexdigest() == digest, "desktop capture")
    rows = data["rows"]
    signals(rows)
    incident, = ingest(rows)["incidents"]
    encoded = json.dumps(incident, sort_keys=True, separators=(",",":")).encode()
    check(report["incident_id"] == "INC-CI-INGEST-"+sha256(encoded).hexdigest()[:32], "incident")
    duplicate = ingest(rows+[rows[-1]])
    check(duplicate["ingestion"]["received"] == 5 and duplicate["ingestion"]["unique"] == 4
          and duplicate["incidents"] == [incident], "deduplication")
    analyst, critic = review([dict(evidence_id=k, payload_hash=v) for k,v in report["evidence"].items()])
    check(len(analyst["evidence_ids"]) == 4 and critic["evidence_supported"] is True
          and analyst["hypothesis"] == report["hypothesis"] == "INCIDENT_OBSERVED"
          and report["policy"] == "SIMULATE" and report["operational_decision"] == "DENY"
          and report["worker_requested"] is report["new_inference"] is report["measured_recovery"] is False,
          "installed scope")
    empty, challenge = review([])
    check(empty["hypothesis"] == "UNKNOWN" and not challenge["evidence_supported"]
          and preview([])["preview"] is None and execute(rows[0])["policy"]["decision"] == "DENY",
          "abstention")
    return dict(vcenter="NOT_RUN", inference=False, receiver_sha=RECEIVER, source_sha=SOURCE, run_id=report["run_id"],
                incident_id=report["incident_id"], evidence_ids=analyst["evidence_ids"],
                policy=report["policy"], measured_recovery=False, duplicate_replay=duplicate["ingestion"],
                without_evidence=dict(hypothesis=empty["hypothesis"], decision=challenge["operational_decision"]))


def measured(rows):
    # Reuse the E17 disposable HTTP target only, with no external endpoint.
    fixture = runpy.run_path(str(HERE.parent/"kit/poc-multiasset-observed.py"))
    batch = deepcopy(rows)
    observations = []
    with fixture["HTTPServer"](("127.0.0.1",0),fixture["App"]) as app:
        check(app.server_port not in (7770,7777,7790), "reserved port")
        app.records = []
        app.delay = .01
        thread = threading.Thread(target=app.serve_forever,daemon=True)
        thread.start()
        try:
            for index, phase in enumerate(("baseline","incident","recovery")):
                if index:
                    time.sleep(1.05)
                if phase == "incident":
                    app.delay = .12
                if phase == "recovery":
                    check(preview(observations)["hypothesis"] == "LATENCY_REGRESSION_OBSERVED", "regression")
                    receipt = execute(batch[1],approved=True)
                    check(receipt["policy"]["decision"] == "SIMULATE_ONLY" and
                          receipt["run"]["executed_on_host"] is False, "simulation")
                    app.delay = .01
                samples = fixture["measure"](app)
                row = batch[index] if index < 2 else deepcopy(batch[1])
                row["source"] = "local-http-845"
                row["id"] = "lab845-"+phase
                row["enterprise"].update(occurred_at=fixture["now"](),measurement=dict(
                    classification="MEASURED_SYNTHETIC_LAB",method="HTTP_MONOTONIC_MEDIAN_5",samples_ms=samples))
                row["observation"].update(phase=phase, value=round(fixture["statistics"].median(samples),3))
                if index == 1:
                    for auxiliary in batch[2:]:
                        auxiliary["enterprise"]["occurred_at"] = row["enterprise"]["occurred_at"]
                    correlated, = ingest(batch)["incidents"]
                    check(correlated["alert_count"] == 4, "measured incident")
                    sources = [dict(evidence_id=x["event_id"],payload_hash=x["sha256"]) for x in correlated["evidence"]]
                    check(review(sources)[1]["evidence_supported"], "local signal citations")
                if index == 2:
                    ingest([row])
                observations.append(dict(row["observation"], synthetic=True, evidence_id=row["id"],
                    measurement_scope=[row["resource"],row["enterprise"]["asset_id"],row["enterprise"]["application_id"]],
                    occurred_at=row["enterprise"]["occurred_at"],samples_ms=samples))
            check(len(app.records) == 15, "sample count")
        finally:
            app.shutdown()
            thread.join(5)
    result = preview(observations)["recovery"]
    check(result["within_baseline_tolerance"] is True, "no measured recovery")
    return dict(scope="DISPOSABLE_LOOPBACK_ONLY", synthetic=True, samples=observations,
                decision=receipt["policy"]["decision"], comparison=result)


if __name__ == "__main__":
    data = json.loads((HERE/"latency_845.json").read_text())
    installed = replay(Path(sys.argv[1]),data)
    print(json.dumps(dict(installed=installed, separate_control=measured(data["rows"]),
                          production_authorized=False, l4="HOLD"),indent=2))
