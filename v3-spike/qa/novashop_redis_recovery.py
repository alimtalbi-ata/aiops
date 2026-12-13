"""Private LAB recovery comparison; no new fault, actuation or Verify/Learn authority."""
from contextlib import closing
from datetime import datetime, timezone
import hashlib
import json
import math
import os
import re

SOURCE = "novashop-redis-verify-comparison"


def require(ok):
    if not ok:
        raise ValueError("unverified Redis recovery comparison")


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def validate(physical, native, recovery, context, policy, effect, history):
    """Use independently re-read Core/Evidence, Policy, owner and Temporal sources."""
    run = native["run"]
    rid = run["run_id"]
    a = native["native_authority"]
    row = policy["record"]
    b = row["binding"]
    e = effect["record"]
    aid = row["admission_id"]
    refs = native["evidence"]
    require(re.fullmatch(r"RUN-[A-F0-9]{16}", rid) and run["mode"] == "DEMO" and run["scenario_id"] == "CI-INGEST"
            and native["classification"] == "NOVASHOP_PHYSICAL_TO_SOURCE_NATIVE_INGESTION"
            and context["core"]["run"] == run
            and physical["publication"]["core"]["run"] == {k: run[k] for k in ("run_id", "incident_id", "mode", "status")}
            and context["classification"] == "NOVASHOP_READONLY_RUN_CONTEXT" and context["operational_decision"] == "DENY"
            and context["evidence"] == refs == physical["publication"]["stored_evidence"] and len(refs) == 1
            and context["historical_observation"] == physical["publication_observation"]
            and context["historical_observation"]["scenario_id"] == "NOVASHOP_REDIS_DOWN"
            and context["historical_observation"]["value"] == 0
            and native["native_authority"] == physical["native_authority"]
            and a["classification"] == "NOVASHOP_NATIVE_LAB_AUTHORITY_QUALIFICATION"
            and a["native_policy_service_admission"] is True and a["product_worker_executed"] is True
            and a["duplicate_consumption_rejected"] is True and a["operational_decision"] == "DENY"
            and a["readback"] == policy and a["owner_effect"] == effect and a["native_temporal_history"] == history
            and a["admission"] == {"admission_id": aid, "admission_sha256": digest(row)}
            and policy["admission_sha256"] == digest(row) and policy["consumed_at"] is not None
            and row["classification"] == "LAB_POLICY_ADMISSION" and row["operational_decision"] == "DENY"
            and b["profile"] == b["rule"] == "NOVASHOP_REDIS_SWARM_LAB_V1"
            and b["incident_type"] == "NOVASHOP_REDIS_DOWN" and b["run_id"] == b["workflow_id"] == rid
            and b["incident_id"] == run["incident_id"] and b["max_attempts"] == 1
            and b["review_receipt_sha256"] == native["model_review_ledger"]["receipt_sha256"]
            and native["model_review"]["state"] == "OBSERVATION_SUPPORTED"
            and b["renewal_sha256"] == native["post_model_revalidation"]["revalidation_sha256"]
            and effect["effect_sha256"] == digest(e) and e["classification"] == "NOVASHOP_NATIVE_OWNER_EFFECT"
            and e["run_id"] == rid and e["admission_id"] == aid and e["admission_sha256"] == digest(row)
            and e["operational_decision"] == "DENY" and e["execution_status"] == "SWARM_UPDATE_READ_BACK"
            and e["replicas_before"] == 0 and e["replicas_after"] == e["attempts"] == 1
            and e["version_after"] > e["version_before"] and e["http_status"] == 200
            and e["target_id"] == b["lab_action"]["target_id"] == digest([e["service_id"], e["version_before"]])[:32]
            and e["renewal_sha256"] == b["renewal_sha256"]
            and e["fence"] == a["owner_effect_fence"] and e["sent_at"] < e["fence"]["expires_at_unix"]
            and history["classification"] == "NOVASHOP_NATIVE_TEMPORAL_HISTORY" and history["result"] == effect
            and history["workflow_id"] == rid and history["temporal_run_id"] == e["temporal_run_id"]
            and history["workflow_type"] == "NovaShopProductRecoveryWorkflow"
            and history["activity_type"] == "v3_novashop_redis_restore" and history["product_worker_executed"] is True
            and history["activity_count"] == history["attempt"] == history["retry_maximum_attempts"] == 1
            and 0 < history["scheduled_event_id"] < history["started_event_id"] < history["completed_event_id"] < history["workflow_completed_event_id"]
            and recovery == native["independent_recovery"]
            and recovery["classification"] == "NOVASHOP_NATIVE_LAB_INDEPENDENT_RECOVERY"
            and recovery["recovery_sha256"] == digest({k: v for k, v in recovery.items() if k != "recovery_sha256"})
            and recovery["run_id"] == rid and recovery["admission_id"] == aid
            and recovery["effect_sha256"] == effect["effect_sha256"] and recovery["service_id"] == e["service_id"] == physical["service_id"]
            and recovery["service_version"] == e["version_after"] and recovery["outcome"] == "RECOVERED"
            and recovery["product_worker_executed"] is True and recovery["catalog_status"] == 200
            and recovery["aiops_verify_attested"] is False and recovery["learn_eligible"] is False
            and recovery["causality_established"] is False and physical["operator_restoration_required"] is False
            and physical["business_recovery"] == "OBSERVED" and native["aiops_worker_executed"] is True
            and all(x["production_authorized"] is False for x in (native, physical, context, a, row, e, history, recovery)))
    def measurement(m, name, value):
        require(m["classification"] == "PROMETHEUS_LAB_OBSERVATION" and m["scenario_id"] == "NOVASHOP_" + name.upper() + "_DOWN"
                and m["resource"] == "novashop-" + name and m["production_authorized"] is False
                and type(m["value"]) in (int, float) and m["value"] == value and m["triggered"] is (value == 0)
                and type(m["oldest_sample_at"]) in (int, float) and math.isfinite(m["oldest_sample_at"]))
        return m["oldest_sample_at"]
    before, during, after = (physical[k] for k in ("before", "during", "after"))
    t0, t1, t2 = (measurement(m["redis"], "redis", v) for m, v in ((before, 1), (during, 0), (after, 1)))
    samples = [measurement(recovery[n], n, 1) for n in ("redis", "postgres")]
    require(t0 < t1 < e["sent_at"] < t2 and all(e["sent_at"] < s <= recovery["checked_at"] and recovery["checked_at"] - s <= 20 for s in samples))
    def order_matches(original, replay):
        x, y = original["body"], replay["body"]
        return original["status"] == 201 and replay["status"] == 200 and x["replayed"] is False and y["replayed"] is True and x["id"] == y["id"] and type(x["total_cents"]) is int and x["total_cents"] == y["total_cents"] > 0
    require(before["order"]["body"]["id"] != during["order"]["body"]["id"]
            and order_matches(before["order"], during["replay_before"])
            and order_matches(before["order"], after["replay_before"])
            and order_matches(during["order"], after["replay_during"])
            and all(m["catalog"]["status"] == 200 for m in (before, during, after)))
    return {"classification": "NOVASHOP_REDIS_PRIVATE_RECOVERY_COMPARISON", "run_id": rid, "incident_id": run["incident_id"],
            "admission_id": aid, "admission_sha256": policy["admission_sha256"], "effect_sha256": effect["effect_sha256"],
            "recovery_sha256": recovery["recovery_sha256"], "temporal_history_sha256": digest(history), "review_receipt_sha256": b["review_receipt_sha256"],
            "original_evidence": refs, "status": "RECOVERED", "checked_at": recovery["checked_at"],
            "checks": {"redis_available": True, "postgres_available": True, "catalog_available": True, "two_orders_replayed": True, "no_operator_fallback": True},
            "measurements": {"redis_before": before["redis"], "redis_during": during["redis"], "redis_after": recovery["redis"], "postgres_after": recovery["postgres"],
                             "first_independent_sample_after_action_seconds": min(samples) - e["sent_at"], "version_before": e["version_before"], "version_after": e["version_after"]},
            "root_cause": "UNKNOWN", "causality_established": False, "action_authorized": False, "production_authorized": False,
            "operational_decision": "DENY", "aiops_verify_attested": False, "learn_eligible": False}


class ComparisonPublisher:
    """Reuse Core/Evidence APIs; reserve once, publish to a distinct comparison Run."""
    def __init__(self, connect, read_record, core_port, token, evidence_port):
        require(os.getenv("GITHUB_ACTIONS") == "true" and os.getenv("RUNNER_ENVIRONMENT") == "github-hosted"
                and callable(connect) and callable(read_record) and core_port != evidence_port)
        self.connect, self.read_record, self.cp, self.token, self.ep = connect, read_record, core_port, token, evidence_port
        with closing(connect()) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS novashop_redis_verify_publication(admission_id TEXT PRIMARY KEY, source_run_id TEXT UNIQUE NOT NULL, verify_sha256 TEXT NOT NULL, comparison_run_id TEXT UNIQUE, payload TEXT, payload_hash TEXT)")

    def publish(self):
        from core_ingest import create_run
        from bounded_http_transport import get_ingestion_evidence, post_legacy_evidence_json
        from evidence_retrieval import validated_reference
        v = self.read_record(); sha = digest(v); aid = v["admission_id"]
        require(v["classification"] == "NOVASHOP_REDIS_PRIVATE_RECOVERY_COMPARISON" and v["status"] == "RECOVERED" and v["learn_eligible"] is False and v["production_authorized"] is False)
        stamp = datetime.fromtimestamp(v["checked_at"], timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        message = json.dumps({"verify_sha256": sha, "original_run": v["run_id"], "verdict": v["status"]}, sort_keys=True, separators=(",", ":"))
        require(len(message) <= 256)
        signal = [{"id": "nova-verify-" + sha[:32], "kind": "event", "source": SOURCE, "resource": "novashop-redis", "tenant": "synthetic-demo", "synthetic": True, "severity": "warning", "enterprise": {"asset_id": "NODE-CI-ENT-NOVASHOP-REDIS", "occurred_at": stamp, "message": message}}]
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("INSERT INTO novashop_redis_verify_publication VALUES(?,?,?,NULL,NULL,NULL)", (aid, v["run_id"], sha))
        created = create_run(signal, self.cp, self.token)
        from core_read import read_run
        rid = created["core"]["run"]["run_id"]
        run = read_run(self.cp, self.token, rid, include_ingestion_scenario=True)["run"]
        require(created["core"]["run"] == {k: run[k] for k in ("run_id", "incident_id", "mode", "status")}
                and run["scenario_id"] == "CI-INGEST" and rid != v["run_id"] and run["incident_id"] != v["incident_id"] and run["status"] == "CREATED" and created["production_authorized"] is False)
        with closing(self.connect()) as db, db:
            require(db.execute("UPDATE novashop_redis_verify_publication SET comparison_run_id=? WHERE admission_id=? AND comparison_run_id IS NULL", (rid, aid)).rowcount == 1)
        require(get_ingestion_evidence(self.ep, rid)["items"] == [])
        payload = self._payload(run, v)
        ref = validated_reference(post_legacy_evidence_json(self.ep, {"source": SOURCE, "external_id": "verify-" + sha[:32], "claim": "Measured Redis recovery comparison, not live fault", "confidence": 0.0, "provenance": {"synthetic": True, "run_id": rid}, "payload": payload}))
        require(ref["payload_hash"] == digest(payload) and ref["evidence_id"] not in {x["evidence_id"] for x in v["original_evidence"]})
        result = {"classification": "NOVASHOP_REDIS_RECOVERY_EVIDENCE_COMPARISON", "original_run_id": v["run_id"], "comparison_run": run, "evidence": ref, "verify_sha256": sha, "status": "RECOVERED", "production_authorized": False, "action_authorized": False, "aiops_verify_attested": False, "learn_eligible": False}
        self._check(result, v)
        with closing(self.connect()) as db, db:
            require(db.execute("UPDATE novashop_redis_verify_publication SET payload=?,payload_hash=? WHERE admission_id=? AND payload IS NULL", (json.dumps(result, sort_keys=True), digest(result), aid)).rowcount == 1)
        return self.read(aid)

    @staticmethod
    def _payload(run, v):
        return {"classification": "NOVASHOP_REDIS_VERIFY_COMPARISON_ONLY", "run_id": run["run_id"], "incident_id": run["incident_id"], "original_run_id": v["run_id"], "verify_sha256": digest(v), "verification": v, "production_authorized": False}

    def _check(self, result, v):
        from core_read import read_run
        from bounded_http_transport import get_ingestion_evidence
        from evidence_retrieval import validated_reference
        run = result["comparison_run"]; rid = run["run_id"]; sha = digest(v)
        require(result["original_run_id"] == v["run_id"] and result["verify_sha256"] == sha and result["status"] == v["status"] and rid != v["run_id"]
                and all(result[k] is False for k in ("action_authorized", "production_authorized", "aiops_verify_attested", "learn_eligible")))
        core = read_run(self.cp, self.token, rid, include_ingestion_scenario=True)
        require(core["run"] == run and core["policy"] == "DENY" and core["production_authorized"] is False)
        rows = get_ingestion_evidence(self.ep, rid)["items"]
        require(type(rows) is list and len(rows) == 1)
        row = rows[0]; payload = self._payload(run, v)
        require(row["payload"] == payload and row["payload_hash"] == digest(payload) and validated_reference(row) == result["evidence"]
                and row["source"] == SOURCE and row["external_id"] == "verify-" + sha[:32] and row["provenance"] == {"synthetic": True, "run_id": rid} and self.read_record() == v)

    def read(self, aid):
        v = self.read_record()
        require(v["admission_id"] == aid)
        with closing(self.connect()) as db:
            row = db.execute("SELECT source_run_id,verify_sha256,comparison_run_id,payload,payload_hash FROM novashop_redis_verify_publication WHERE admission_id=?", (aid,)).fetchone()
        require(row is not None and row[0] == v["run_id"] and row[1] == digest(v) and row[3] is not None)
        result = json.loads(row[3]); require(digest(result) == row[4] and result["comparison_run"]["run_id"] == row[2])
        self._check(result, v)
        return result


def publish_current(root, cp, token, ep, tp, temporal_port):
    """Only called after the existing native campaign and independent readback."""
    import asyncio
    from pathlib import Path
    import sqlite3
    from ai_invocation_ledger import InvocationLedger
    from novashop_context import read_context
    from novashop_native_campaign import read_history
    root = Path(root)
    require(os.getenv("GITHUB_ACTIONS") == "true" and os.getenv("RUNNER_ENVIRONMENT") == "github-hosted")
    physical, native, recovery = (json.loads((root / n).read_text()) for n in ("redis-native.json", "native-readback.json", "recovery-readback.json"))
    rid = native["run"]["run_id"]; aid = native["native_authority"]["admission"]["admission_id"]
    def canonical(r): return read_context(cp, token, r, tp, ep)
    ledger = InvocationLedger(str(root / "ai-ledger"))
    def read_policy(ident):
        require(ident == aid)
        with closing(sqlite3.connect((root / "native-policy/admissions.sqlite3").as_uri() + "?mode=ro", uri=True)) as db:
            rows = db.execute("SELECT payload,payload_hash,consumed_at FROM lab_admissions WHERE admission_id=?", (ident,)).fetchall()
        require(len(rows) == 1)
        raw, sha, used = rows[0]
        return {"record": json.loads(raw), "admission_sha256": sha, "consumed_at": used}
    def read_review_source(review_id, run_id):
        require(run_id == rid and review_id == native["model_review_ledger"]["review_id"])
        receipt = ledger.read_novashop_redis(review_id, canonical, run_id)
        with closing(ledger.clock.connect()) as db:
            rows = db.execute("SELECT run_id,review_id,payload,payload_hash FROM ai_novashop_redis_reviews WHERE review_id=?", (review_id,)).fetchall()
        require(len(rows) == 1)
        stored_run, stored_review, raw, sha = rows[0]
        record = json.loads(raw)
        require(stored_run == run_id and stored_review == review_id and digest(record) == sha == receipt["receipt_sha256"]
                and receipt == native["model_review_ledger"] and record["assessment"] == receipt["assessment"])
        return {"receipt": receipt, "record": record}
    def read_record():
        context = canonical(rid)
        policy = read_policy(aid)
        with closing(sqlite3.connect((root / "ai-ledger/novashop-owner.sqlite3").as_uri() + "?mode=ro", uri=True)) as db:
            rows = db.execute("SELECT payload,payload_hash FROM novashop_owner_effects WHERE admission_id=?", (aid,)).fetchall()
        require(len(rows) == 1)
        raw, sha = rows[0]; effect = {"record": json.loads(raw), "effect_sha256": sha}
        history = asyncio.run(read_history(temporal_port, rid, effect))
        retained = ledger.read_novashop_redis(native["model_review_ledger"]["review_id"], canonical, rid)
        require(retained == native["model_review_ledger"] and retained["assessment"] == native["model_review"])
        return validate(physical, native, recovery, context, policy, effect, history)
    path = root / "redis-recovery-comparison.sqlite3"
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600); os.close(fd)
    publisher = ComparisonPublisher(lambda: sqlite3.connect(path), read_record, cp, token, ep)
    result = publisher.publish()
    require(publisher.read(aid) == result)
    if os.getenv("NOVASHOP_REDIS_LEARN") == "1":
        from novashop_redis_learn import remember_redis
        learned = remember_redis(ledger.clock, read_record=read_record, read_comparison=publisher.read,
                                 read_review=read_review_source, read_policy=read_policy)
        (root / "redis-learn.json").write_text(json.dumps({"classification":"NOVASHOP_REDIS_PRIVATE_LEARN_READBACK",
            "case":learned,"case_sha256":digest(learned),"production_authorized":False,
            "learn_eligible":False}, sort_keys=True, indent=2))
    return result
