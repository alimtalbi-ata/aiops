"""Bounded E17 GLPI ticket draft from the verified native Core readback.

No GLPI client, network call, entity mapping, ticket status change or action.
The live caller must first qualify the independent SQL and Temporal readback.
An archived receipt may be used for offline preview only, never submission.
"""
import hashlib
import json
import math
import re


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"),
                                     allow_nan=False).encode()).hexdigest()


def project(core, report, source_sha):
    require(re.fullmatch(r"[a-f0-9]{40}", source_sha)
            and core["source_sha"] == source_sha
            and core["classification"] == "V3_E17_CORE_NATIVE_RECONCILIATION_READBACK"
            and report["classification"] == "V3_E17_NAMED_RUNTIME_READBACK", "foreign readback")
    q, native = core["receipt"], core["native"]
    p = report["verification"]
    v, w = p["verification"], p["worker"]
    a = w["action_receipt"]
    rid, other = q["run_id"], q["comparison_run_id"]
    iid, uuid = q["incident_id"], q["temporal_run_id"]
    require(all(re.fullmatch(r"RUN-[A-F0-9]{16}", x) for x in (rid, other)) and rid != other
            and rid == core["run_id"] == report["run_id"] == v["original_run_id"] == w["run_id"]
            == a["binding"]["run_id"] == a["binding"]["workflow_id"]
            and other == v["comparison_run_id"]
            and iid == a["binding"]["incident_id"] and re.fullmatch(r"INC-CI-INGEST-[a-f0-9]{32}", iid)
            and re.fullmatch(r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}", uuid), "run mismatch")
    require(q["classification"] == "V3_E17_CORE_RECONCILIATION_RECORDED"
            and q["status"] == "RESOLVED" and q["final_version"] == 4 and q["expected_version"] == 1
            and q["component_verdict"] == v["status"] == "RECOVERED"
            and q["idempotent"] is False and q["reconciliation_only"] is True
            and all(x.get("production_authorized") is False for x in (core, report, q, p, v, w, a))
            and all(x.get("operational_decision") == "DENY" for x in (p, v, w, a))
            and q["action_authorized"] is False and q["learn_eligible"] is False
            and q["causality_established"] is False and v["causality_established"] is False
            and a["executed_on_host"] is False, "unverified terminal state")
    require(native == {"events": [{k: val for k, val in q.items() if k != "idempotent"}],
                       "stage": "PASS", "learn": "PENDING", "commands": 2}
            and core["native_sha256"] == digest(native) and q["verify_sha256"] == digest(v)
            and q["action_receipt_sha256"] == w["action_receipt_sha256"] == v["action_receipt_sha256"] == digest(a)
            and q["hitl_receipt_sha256"] == a["binding"]["receipt_sha256"], "receipt mismatch")
    refs = {rid: v["original_evidence"], other: v["comparison_evidence"]}
    require(q["evidence"] == {k: sorted(rows, key=lambda x: x["evidence_id"]) for k, rows in refs.items()}
            and all(1 <= len(rows) <= 20 for rows in refs.values()), "Evidence mismatch")
    m = v["measurements"]
    base, fault, after = (m[k] for k in ("baseline_ms", "incident_ms", "recovery_ms"))
    require(all(type(x) in (int, float) and math.isfinite(x) and x > 0 for x in (base, fault, after))
            and fault >= 2 * base and after < fault and after <= 1.5 * base
            and m["within_baseline_tolerance"] is True, "invalid recovery measurements")
    fields = {"name": "[SYNTHETIC] HTTP latency regression - " + rid,
              "content": "\n".join(("AIOPS V3 LAB - E17 measured HTTP recovery",
                  "Incident: " + iid, "Run: " + rid, "Comparison: " + other,
                  "Core status: RESOLVED v4", "Verify: RECOVERED", "Temporal run: " + uuid,
                  "Action receipt SHA-256: " + q["action_receipt_sha256"],
                  f"Median latency: {base:.3f} / {fault:.3f} / {after:.3f} ms (baseline / incident / recovery)",
                  f"Evidence: {len(refs[rid])} original + {len(refs[other])} comparison",
                  "Root cause: UNKNOWN", "Learn: PENDING", "Operational decision: DENY",
                  "Synthetic LAB only; no host action or production authorization."))}
    return {"classification": "V3_E17_GLPI_DRAFT_ONLY", "source_sha": source_sha,
            "run_id": rid, "incident_id": iid, "core_readback_sha256": digest(core),
            "draft": fields, "draft_sha256": digest(fields), "ticket_id": None,
            "native_rest_created": False, "entity_mapping_qualified": False,
            "action_authorized": False, "production_authorized": False}
