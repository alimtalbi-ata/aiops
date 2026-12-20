"""Cross-check installed receipts without opening a service or requesting a decision."""
from hashlib import sha256
import json
from pathlib import Path
import sys
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "vertical"), str(ROOT / "kit/release-lab")]
from analyst_critic import analyze, critique
from named_e17_native_readback import digest, require

SOURCE = "e4e006cff5cd36828135a31c550b767aaad444d3"
SHA = "e195a0d4ee22ee39ae9ba788b5066d01a44ddb7e"
ARCHIVE = "c7f0e153bd45300eae68971742fc4bd4d714991e271cf5000e3d1a94e2e70e97"
KEYS = ("payment-845", "named-postgres-native", "named-temporal-native",
        "named-denial-proof", "named-console-capture", "named-signed-cold-functional")


def read(path, expected, names):
    require(sha256(path.read_bytes()).hexdigest() == expected, "foreign archive")
    with ZipFile(path) as z:
        return [json.loads(z.read(name + ".json")) for name in names]


def review(refs):
    ctx = dict(evidence=refs, production_authorized=False, classification="SYNTHETIC_LAB_CONTEXT")
    analyst = analyze(ctx)
    critic = critique(analyst, ctx)
    require(analyst["root_cause"] == "UNKNOWN" and analyst["confidence"] is None
            and not critic["causality_established"] and critic["operational_decision"] == "DENY",
            "unsupported causal or operational claim")
    return dict(hypothesis=analyst["hypothesis"], supported=critic["evidence_supported"],
                decision=critic["operational_decision"])


def verify(docs):
    p, pg, temporal, refusal, ui, functional = docs
    rid, other = p["run_id"], p["comparison_run_id"]
    require(all(x["production_authorized"] is False for x in docs)
            and all(x["source_sha"] == SOURCE for x in (p, pg, temporal, ui, functional))
            and p["receiver_sha"] == functional["receiver_sha"] == SHA
            and p["job_run"] == "50606241605" and p["producer_run"] == functional["producer_run"] == 50549280079
            and functional["product_build"] is False and p["learn_qualified"] is False, "foreign receiver")
    require(rid != other and rid == temporal["workflow_id"] == pg["run_id"] == ui["run_id"]
            == functional["run_id"] == refusal["run_id"] and pg["comparison_run_id"] == ui["comparison_run_id"] == other
            and refusal["anonymous_refused"] is refusal["without_grant_refused"] is True, "scope")
    data = pg["snapshot"]
    require(pg["snapshot_sha256"] == digest(data), "snapshot digest")
    runs = {r["run_id"]:r for r in data["runs"]}
    require(len(data["runs"]) == 2 and set(runs) == {rid,other}
            and runs[rid]["incident_id"] == p["incident_id"] != runs[other]["incident_id"]
            and runs[rid]["status"] == "RESOLVED"
            and all(r["tenant_id"] == "ACME" and r["synthetic"] is True and r["mode"] == "DEMO"
                    and r["scenario_id"] == "CI-INGEST" and r["source"] == "v3-synthetic-ingestion"
                    and r["incident_id"] == "INC-CI-INGEST-" + r["batch_sha256"][:32]
                    for r in runs.values()), "foreign dossier")
    refs = {rid:p["original_evidence"], other:p["comparison_evidence"]}
    expected = [dict(row,run_id=run) for run, rows in refs.items() for row in rows]
    require(len(refs[rid]) == 4 and len(refs[other]) == 6 and len({r["evidence_id"] for r in expected}) == 10
            and sorted(expected,key=digest) == sorted(data["evidence"],key=digest), "evidence mismatch")
    require(sorted(data["policy"],key=digest) == sorted(
        [dict(run_id=r, state="PASS", decision="SIMULATE") for r in runs],key=digest), "policy mismatch")
    grant, = data["grants"]
    require(grant["run_id"] == rid and grant["incident_id"] == p["incident_id"]
            and grant["tenant_id"] == "ACME" and grant["permission"] == "e17:decide"
            and grant["action"] == "RESET_LAB_HTTP_DELAY" and grant["revoked"] is False, "grant scope")
    events = temporal["events"]
    kinds = [e["event_type"] for e in events]
    require(temporal["event_projection_sha256"] == ui["temporal_event_projection_sha256"] == digest(events)
            and p["history_events"] == temporal["history_events"] == len(events)
            and [e["event_id"] for e in events] == list(range(1, len(events)+1))
            and kinds[0] == "EVENT_TYPE_WORKFLOW_EXECUTION_STARTED"
            and kinds[-1] == "EVENT_TYPE_WORKFLOW_EXECUTION_COMPLETED"
            and kinds.count("EVENT_TYPE_ACTIVITY_TASK_COMPLETED") == 1
            and temporal["activity_attempt"] == 1 and temporal["activity_type"] == "v3_e17_reset_lab_http_delay"
            and temporal["temporal_run_id"] == ui["temporal_run_id"]
            and temporal["action_receipt_sha256"] == ui["action_receipt_sha256"] == p["action_receipt_sha256"],
            "foreign Worker or Temporal history")
    m = p["measurements"]
    before, during, after = (m[k + "_ms"] for k in ("baseline","incident","recovery"))
    require(0 < before <= during/2 and 0 < after <= 1.5*before and after < during
            and p["verification"] == functional["verification"] == "RECOVERED"
            and ui["result"] == functional["result"] == "PASS" and ui["same_origin_write_attempts"] == 0,
            "recovery not supported")
    return dict(source_sha=SOURCE, receiver_sha=SHA, incident_id=p["incident_id"], run_id=rid,
                comparison_run_id=other, evidence=refs, measurements=m, history_events=len(events),
                temporal_run_id=temporal["temporal_run_id"], action_receipt_sha256=p["action_receipt_sha256"],
                observed_reduction_ms=round(during-after,3), reduction_pct=round(100*(during-after)/during,2),
                verification="RECOVERED", scope="INSTALLED_SYNTHETIC_HTTP_LAB",
                offline_rule_review=review(refs[rid]), offline_without_evidence=review([]),
                new_inference=False, learn_qualified=False, production_authorized=False, l4="HOLD")


if __name__ == "__main__":
    print(json.dumps(verify(read(Path(sys.argv[1]), ARCHIVE, KEYS)), indent=2))
