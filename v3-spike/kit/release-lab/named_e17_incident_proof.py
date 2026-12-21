"""Read-only, bounded #845 proof for the signed synthetic E17 HTTP episode."""
import json
from pathlib import Path
import re
import sys

from installed_latency_845 import refs as evidence_inventory
from named_e17_native_readback import digest, require

# Reuse this checkout's vertical, never execute anything from the OCI archive.
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "vertical"))
from analyst_critic import analyze, critique
from ingestion_demo import ingest
from rca_preview import preview

ROOT = "NODE-CI-ROOT"
APP = "NODE-CI-ENT-APP-PAY"
ASSET = "NODE-CI-ENT-ASSET-PAR"
KINDS = {"baseline": "metric", "fault": "event", "incident": "metric", "http-log": "log"}


def rule_review(refs):
    ctx = dict(evidence=refs, production_authorized=False, classification="SYNTHETIC_LAB_CONTEXT")
    analyst = analyze(ctx)
    critic = critique(analyst, ctx)
    require(analyst["root_cause"] == "UNKNOWN" and analyst["confidence"] is None
            and not critic["causality_established"] and critic["operational_decision"] == "DENY",
            "unsupported causal or operational claim")
    return dict(hypothesis=analyst["hypothesis"], supported=critic["evidence_supported"],
                decision=critic["operational_decision"], root_cause=analyst["root_cause"])


def signal_rows(sql, rid, iid):
    require(re.fullmatch(r"RUN-[A-F0-9]{16}", rid) and
            re.fullmatch(r"INC-CI-INGEST-[a-f0-9]{32}", iid), "invalid dossier")
    # Read only this synthetic owner's original batch. No payload leaves the receiver.
    rows = json.loads(sql(f"""BEGIN TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY;
SELECT coalesce(json_agg(row_to_json(q)), '[]'::json) FROM (
 SELECT e.evidence_id, e.payload_hash, e.payload
 FROM aiops.evidence e
 JOIN aiops.e17_lab_ownership o ON o.run_id = (e.provenance->>'run_id')
 WHERE o.run_id='{rid}' AND o.incident_id='{iid}' AND o.tenant_id='ACME'
   AND e.source='v3-synthetic-ingestion' AND e.provenance->'synthetic'='true'::jsonb
 ORDER BY e.evidence_id LIMIT 5
) q;
COMMIT;"""))
    require(len(rows) == 4 and len({r["evidence_id"] for r in rows}) == 4, "expected four original signals")
    return rows


def correlate_original(sql, run, verified):
    rid, iid = run["run_id"], run["incident_id"]
    rows = signal_rows(sql, rid, iid)
    refs = verified["original_evidence"]
    inventory = evidence_inventory(refs)
    records, proofs, observations, prefixes = [], {}, [], set()
    for row in rows:
        doc = row["payload"]
        ref = dict(evidence_id=row["evidence_id"], payload_hash=digest(doc))
        require(inventory.get(ref["evidence_id"]) == row["payload_hash"] == ref["payload_hash"]
                and doc["run_id"] == rid and doc["incident_id"] == iid
                and doc["resource"] == ROOT, "foreign Evidence")
        signal = doc["signal"]
        meta = signal["enterprise"]
        prefix, role = signal["event_id"].split("-", 1)
        require(re.fullmatch("[a-f0-9]{32}", prefix) and role in KINDS and role not in proofs
                and signal["source"] == KINDS[role] + ":measured-recovery-ci"
                and meta["asset_id"] == ASSET and meta["application_id"] == APP,
                "unexpected signal scope")
        prefixes.add(prefix)
        record = dict(id=signal["event_id"], resource=ROOT, source="measured-recovery-ci",
                      kind=KINDS[role], tenant="synthetic-demo", severity="critical",
                      synthetic=True, enterprise=meta)
        if KINDS[role] == "metric":
            obs = signal["observation"]
            require(obs["phase"] == role and "measurement" in meta and
                    obs["value"] == verified["measurements"][role + "_ms"], "foreign measurement")
            record["observation"] = obs
            observations.append(dict(obs, synthetic=True, evidence_id=ref["evidence_id"]))
        else:
            expected = {"fault": "Controlled lab response delay applied",
                        "http-log": "Lab HTTP log: 10 requests completed with status 200"}
            require(meta.get("message") == expected[role], "unverified event or HTTP log")
        records.append(record)
        proofs[role] = dict(ref, kind=KINDS[role], utc=meta["occurred_at"])

    # Rebuild with the canonical normalizer and require the complete persisted batch hash.
    baseline, fault, incident_time, log = (proofs[k]["utc"] for k in KINDS)
    require(len(prefixes) == 1 and baseline < fault <= incident_time <= log,
            "mixed episode or chronology")
    result = ingest(records)
    require(len(result["incidents"]) == 1 and len(proofs) == 4, "ambiguous incident")
    incident = result["incidents"][0]
    require(digest(incident) == run["batch_sha256"] and iid == "INC-CI-INGEST-" + digest(incident)[:32]
            and sorted((r["payload"]["signal"] for r in rows), key=lambda s: s["event_id"]) == incident["evidence"]
            and all(r["payload"]["correlation_id"] == incident["id"] for r in rows),
            "correlation mismatch")
    diagnosis = preview(observations)
    require(diagnosis["hypothesis"] == "LATENCY_REGRESSION_OBSERVED", "unconfirmed latency")
    positive = rule_review(refs)
    require(positive["hypothesis"] == "INCIDENT_OBSERVED" and positive["supported"] is True,
            "missing rule support")
    return dict(application=APP, asset=ASSET, resource=ROOT, signals=proofs,
                unique=result["ingestion"]["unique"], correlated_incidents=len(result["incidents"]),
                measured_symptom=diagnosis["hypothesis"], rule_review=positive)


def project(sql, native, verified, core, temporal, denial, submitted):
    """Called after native SQL, Temporal, Worker and Core reconciliation checks."""
    rid, other = verified["original_run_id"], verified["comparison_run_id"]
    runs = {r["run_id"]: r for r in native["runs"]}
    require(len(native["runs"]) == 2 and rid != other and set(runs) == {rid, other}
            and runs[rid]["incident_id"] != runs[other]["incident_id"]
            and runs[rid]["status"] == "RESOLVED" and runs[other]["status"] == "CREATED"
            and all(r["tenant_id"] == "ACME" and r["synthetic"] is True for r in runs.values()),
            "foreign comparison")
    require(verified["production_authorized"] is verified["causality_established"] is False
            and verified["status"] == "RECOVERED" and verified["operational_decision"] == "DENY"
            and verified["measurements"]["within_baseline_tolerance"] is True
            and core["receipt"]["verify_sha256"] == digest(verified)
            and core["native"]["learn"] == "PENDING" and core["receipt"]["learn_eligible"] is False
            and temporal["workflow_id"] == denial["run_id"] == core["run_id"] == rid
            and temporal["action_receipt_sha256"] == verified["action_receipt_sha256"]
            and submitted["run_id"] == rid and submitted["explicit_refusal"] is True
            and submitted["production_authorized"] is False
            and submitted["approval"]["decision"] == "SIMULATE_ONLY"
            and submitted["approval"]["receipt_sha256"] == core["receipt"]["hitl_receipt_sha256"]
            and denial["identity"] is True and denial["production_authorized"] is False
            and denial["anonymous_refused"] is denial["without_grant_refused"] is True,
            "unbound Verify or refusal")
    policy, = [p for p in native["policy"] if p["run_id"] == rid]
    require(policy["decision"] == "SIMULATE" and policy["state"] == "PASS", "foreign Policy")
    negative = rule_review([])
    require(negative["hypothesis"] == "UNKNOWN" and negative["supported"] is False,
            "missing Evidence must abstain")
    return dict(classification="E17_845_SYNTHETIC_HTTP_READBACK", offline_empty_control=negative, run_id=rid,
                incident_id=runs[rid]["incident_id"], comparison_run_id=other,
                comparison_incident_id=runs[other]["incident_id"],
                **correlate_original(sql, runs[rid], verified),
                policy=policy["decision"], operational_decision=verified["operational_decision"],
                anonymous_refused=True, without_grant_refused=True, explicit_refusal=True,
                lab_approval="SIMULATE_ONLY",
                temporal_run_id=temporal["temporal_run_id"], history_events=temporal["history_events"],
                verify_sha256=core["receipt"]["verify_sha256"],
                action_receipt_sha256=verified["action_receipt_sha256"],
                measurements={k: verified["measurements"][k] for k in
                              ("baseline_ms", "incident_ms", "recovery_ms")},
                verification=verified["status"], learn=core["native"]["learn"],
                new_inference=False, causality_established=False, production_authorized=False)
