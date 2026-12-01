"""Offline cross-archive evidence audit for an exact #1022 LAB candidate.
Not an independent runtime execution, signature verification, or merge approval.
Usage: python audit_1022_bundle.py SOURCE_SHA KIT.zip CAMPAIGN.zip OCI.zip
"""
import hashlib
import json
import re
import struct
import sys
import zipfile
from pathlib import Path

FAMILIES = {"CPU_SATURATION", "DISK_CAPACITY", "DB_CONNECTION_SATURATION"}

def require(ok, message):
    if not ok:
        raise ValueError(message)

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

def digest(value):
    return sha(json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode())

def load(path):
    with zipfile.ZipFile(path) as z:
        names = [n for n in z.namelist() if n.endswith((".json", ".png"))]
        require(len(names) <= 100 and sum(i.file_size for i in z.infolist()) <= 80*1024*1024, "archive bounds")
        require(z.testzip() is None, "archive CRC")
        raw = {Path(n).name: z.read(n) for n in names}
        require(len(raw) == len(names), "ambiguous basename")
    return raw

def obj(raw, name):
    return json.loads(raw[name])

def check_source(row, source):
    require(row["source_sha"] == source and row["production_authorized"] is False, "source or authority")

def campaign(raw, source, browser_name):
    r, b, ui = (obj(raw, n) for n in ("capacity-real-ai.json", "capacity-real-ai-readback.json", browser_name))
    for row in (r, b, ui):
        check_source(row, source)
    require(r["result"] == "PASS_CONDITIONAL_CAMPAIGN" and b["result"] == ui["result"] == "PASS", "campaign verdict")
    require(b["inference_performed"] is ui["inference_performed"] is False and b["workflow_submissions"] == 0, "readback replay")
    require(r["recovered"] == r["learned"] == r["negative_escalated"] == b["recovered"] == b["learned"] == b["negative_escalated"] == 3, "campaign counts")
    rows = {x["run_id"]: x for x in b["cases"]}
    require(len(rows) == len(b["cases"]) == 9, "readback inventory")
    runs, reviews, learns, receipts, shots = set(), set(), set(), set(), set()
    expected_views, prior = {}, {}
    calls = []
    for group, status in (("cases", "RECOVERED"), ("negative_cases", "ESCALATED"), ("recurrences", "ADVISORY_ONLY")):
        cases = r[group]
        require(len(cases) == 3 and {c["incident_type"] for c in cases} == FAMILIES, "family coverage")
        for c in cases:
            rid, kind, review = c["original_run_id"], c["incident_type"], c["review"]
            ident = review["review_id"]
            rb = rows[rid]
            require(re.fullmatch("RUN-[A-F0-9]{16}", rid) and rid not in runs and ident not in reviews, "duplicate Run/review")
            runs.add(rid); reviews.add(ident)
            require(rb["status"] == c["status"] == status and rb["incident_type"] == kind and rb["review_id"] == ident, "readback identity")
            receipt, handoff = review["receipt"], review["handoff"]
            record, decision = receipt["record"], handoff["decision"]
            require(digest(record) == receipt["receipt_sha256"] and digest(decision) == handoff["decision_sha256"], "review/decision digest")
            require(decision["review_id"] == ident and decision["action_authorized"] is decision["production_authorized"] is False, "decision authority")
            inv = record["invocations"]
            require(len(inv) == 2 and {x["role"] for x in inv} == {"ANALYST", "CRITIC"} and all(x["status"] == "VALIDATED" for x in inv), "model receipts")
            calls.extend(inv)
            if group == "cases":
                v, t, l = c["verification"], c["temporal"], c["learn"]
                lr = l["record"]
                require(c["worker_submissions"] == c["action_attempts"] == t["attempt"] == 1 and t["workflow_id"] == rid, "Temporal binding")
                require(c["receipt_sha256"] == t["receipt_sha256"] == rb["receipt_sha256"] == v["receipt_sha256"] == lr["action_receipt_sha256"], "action receipt binding")
                require(digest(v) == rb["verification_sha256"] == lr["verification_sha256"] and digest(t) == rb["history_sha256"] == lr["temporal_history_sha256"], "Verify/history digest")
                require(digest(lr) == l["case_sha256"] == rb["case_sha256"] and lr["case_id"] == l["case_id"] == rb["case_id"], "Learn digest")
                require(lr["source_run_id"] == v["original_run_id"] == rid and lr["comparison_run_id"] == v["comparison_run_id"] == c["comparison_run_id"], "Learn Run binding")
                require(lr["review_id"] == ident and lr["decision_sha256"] == handoff["decision_sha256"] and lr["review_receipt_sha256"] == receipt["receipt_sha256"] == rb["review_sha256"], "Learn review binding")
                require(v["policy_readback_sha256"] == lr["policy_readback_sha256"] == rb["policy_sha256"], "Policy binding")
                require(v["status"] == "RECOVERED" and v["causality_established"] is False and lr["observed_evidence"] is False and lr["production_authorized"] is False, "Learn scope")
                require(v["worker_action_verified"] is v["learn_eligible"] is False, "legacy Verify limitations changed")
                require(l["case_id"] not in learns and c["receipt_sha256"] not in receipts, "duplicate Learn/action")
                learns.add(l["case_id"]); receipts.add(c["receipt_sha256"])
                prior[kind] = (rid, l["case_id"], l["case_sha256"])
                expected_views.update({rid: True, c["comparison_run_id"]: True, c["fresh_observation"]["run_id"]: False})
            else:
                require(c["worker_submissions"] == c["action_attempts"] == 0 and c["workflow_readback"] == "NOT_FOUND" and rb["learned"] is False, "unexpected action")
                if group == "negative_cases":
                    require(c["policy_http"]["http_status"] == 409 and c["policy_http"]["admission_granted"] is False and c["fault_still_present"] is True, "refusal")
                    expected_views.update({rid: False, c["fresh_observation"]["run_id"]: False})
                else:
                    lc = review["learned_context"]
                    ref, = lc["references"]
                    require((ref["run_id"], ref["reference_id"], ref["sha256"]) == prior[kind] and ref["observed_evidence"] is False and lc == rb["learned_context"], "recurrence binding")
    require(set(rows) == runs and len(calls) == 18, "campaign inventory")
    require(len(ui["views"]) == len(expected_views) == 15 and {v["run_id"]: v["learned_reference_present"] for v in ui["views"]} == expected_views, "browser inventory")
    for v in ui["views"]:
        png = raw[v["screenshot"]]
        h = sha(png)
        require(h == v["screenshot_sha256"] and h not in shots and png[:8] == b"\x89PNG\r\n\x1a\n" and struct.unpack(">II", png[16:24]) == (1600, 1000), "PNG binding")
        shots.add(h)
    return dict(runs=runs, reviews=reviews, learns=learns, receipts=receipts, shots=shots,
                calls=len(calls), tokens=sum(x["total_tokens"] for x in calls))

def cold(raw, source):
    c, p, s, signature, sbom, before, after = (obj(raw, n) for n in (
        "cold-no-checkout.json", "cold-content-pull.json", "lab-release-status.json",
        "cold-signature-verify.json", "cold-sbom-verify.json", "cold-support-verify.json", "cold-support-after.json"))
    for row in (c, p, s, sbom, before, after, signature["statement"]):
        check_source(row, source)
    require(c["result"] == p["result"] == signature["result"] == sbom["result"] == before["result"] == after["result"] == "PASS", "OCI verdict")
    require(c["checkout_present"] is c["product_build"] is p["product_build"] is p["product_references_present_before_pull"] is False and p["empty_distinct_daemon"] is True, "cold boundary")
    require(s["cold_receipt_sha256"] == sha(raw["cold-no-checkout.json"]) and before == after, "cold/support digest")
    require(c["bom_sha256"] == p["bom_sha256"] == s["bom_sha256"] == sbom["bom_sha256"] == signature["statement"]["bom_sha256"], "BOM identity")
    require(c["archive_sha256"] == s["archive_sha256"] == signature["statement"]["archive_sha256"], "distribution identity")
    require(c["support_manifest_sha256"] == before["manifest_sha256"] == signature["statement"]["support_manifest_sha256"] == "sha256:"+sha(raw["runtime-manifest.json"]), "support identity")
    require(c["sbom_index_sha256"] == s["sbom_index_sha256"] == signature["statement"]["sbom_index_sha256"] == "sha256:"+sha(raw["index.json"]), "SBOM identity")
    require(signature["statement_sha256"] == "sha256:"+sha(raw["manifest.json"]) and signature["statement"] == obj(raw, "manifest.json"), "signed statement receipt")
    require(p["images"] == len(p["manifests"]) == len(sbom["images"]) == 10 and p["manifests"] == {k:v["manifest_digest"] for k,v in sbom["images"].items()}, "image inventory")
    for name in ("e17-application-pg-restore.json", "e17-business-pg-restore.json", "e17-temporal-restore.json", "e17-hitl-sqlite-restore.json"):
        row = obj(raw, name)
        check_source(row, source)
        require(row["result"] == "PASS", "restore receipt")
    require(c["atomic_multistore_recovery"] is False and s["product_bom"] == "NOT_QUALIFIED" and s["vulnerability_scan"] == "NOT_RUN", "release limitations")
    return {"images":p["images"], "restore_receipts":4, "cold_receipt_bound":True}

def audit(source, kit, component, oci):
    require(re.fullmatch("[a-f0-9]{40}", source), "source syntax")
    a = campaign(kit, source, "capacity-client-browser.json")
    b = campaign(component, source, "capacity-learn-browser.json")
    for k in ("runs", "reviews", "learns", "receipts", "shots"):
        require(not a[k].intersection(b[k]), "cross-campaign duplicate "+k)
    return {"source_sha":source, "result":"PASS_OFFLINE_CONSISTENCY",
            "episodes":18, "recovered":6, "validated_calls":a["calls"]+b["calls"],
            "tokens":a["tokens"]+b["tokens"], "desktop_hashes":30,
            "oci":cold(oci, source), "legacy_worker_history_bound":False,
            "runtime_independently_executed":False, "independent_go":False, "l4_ready":False}

if __name__ == "__main__":
    if len(sys.argv) != 5:
        raise SystemExit(__doc__)
    source, *paths = sys.argv[1:]
    result = audit(source, *(load(p) for p in paths))
    result["archive_sha256"] = [sha(Path(p).read_bytes()) for p in paths]
    print(json.dumps(result, sort_keys=True))
