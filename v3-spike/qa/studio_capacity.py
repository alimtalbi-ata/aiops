"""Read the two isolated LAB campaigns with the pinned #1219 auditor."""
import base64
import hashlib
import json
from pathlib import Path
from datetime import datetime
import audit_client_autonomy as auditor

SOURCES = [
    (18428758082, "a4d250b0e81b9c89a8e38714912f35139c30c0750eac714521ea8c0c82cadd73", "445879824b2b19adeac09f834684bf6d2659e06b"),
    (18457282499, "83a93f74ee6c78594a2943e23b3c574660420af0c66c2d75d61feabcb56fc5f6", "de79ab5eda534f1fbee817c24ec7628b476b01d1"),
]


def campaign(src, out, aid, sha, revision):
    path = src / f"{aid}.zip"
    assert hashlib.sha256(path.read_bytes()).hexdigest() == sha
    files = auditor.read_archive(path)
    options = dict(require_worker_history=True, require_detection=True, require_navigation=True)
    audit = auditor.audit(files, revision, **options)
    assert auditor.self_test(files, revision, **options) == 18
    assert audit["decision_quality"]["root_cause"] == "UNKNOWN" and not audit["l4_ready"]
    evidence = files["capacity-real-ai.json"]
    browser = files["capacity-client-browser.json"]
    restart = {x["run_id"]: x for x in files["capacity-real-ai-readback.json"]["cases"]}
    images = {x["run_id"]: x for x in browser["views"] + browser["recurrence_views"]}
    assert len(images) == 18 and len(restart) == 9
    rows = []
    for case in evidence["cases"] + evidence["negative_cases"] + evidence["recurrences"]:
        run = case["original_run_id"]
        family = case["incident_type"]
        status = case["status"]
        review = case["review"]
        decision = review["handoff"]["decision"]
        saved = restart.pop(run)
        assert saved["status"] == status and saved["review_id"] == review["review_id"]
        detection = case["detection"]
        windows = detection["baseline_windows"] + detection["fault_windows"]
        points = [[w["p"], w["at"], w["m"]] for w in windows]
        shots = [("incident", run)]
        details = {}
        if status != "ADVISORY_ONLY":
            fresh = case["fresh_observation"]
            assert fresh["original_run_id"] == run and fresh["incident_type"] == family
            shots.append(("fresh", fresh["run_id"]))
            points.append(["fresh", fresh["measured_at"], fresh["probe"]])
        if status == "RECOVERED":
            proof = case["verification"]
            after = proof["measurements"]["after"]
            assert proof["fresh_post_action_observation"] and proof["worker_action_verified"]
            assert saved["receipt_sha256"] == case["receipt_sha256"] == after["a"]
            assert after["m"] == windows[1]["m"]
            shots.append(("after", proof["comparison_run_id"]))
            points.append(["after", after["at"], after["m"]])
            delta = datetime.fromisoformat(after["at"]) - datetime.fromisoformat(windows[-1]["at"])
            details = dict(seconds=delta.total_seconds(), action=case["plan"]["plan"]["lab_action"]["action"],
                           receipt=case["receipt_id"], verification=saved["verification_sha256"],
                           workflow=case["temporal"]["workflow_id"], comparison=proof["comparison_evidence"][0]["evidence_id"])
        else:
            assert case["worker_submissions"] == case["action_attempts"] == 0
            ref, = decision["learned_references"]
            assert ref["run_id"] == next(r["run"] for r in rows if r["family"] == family)
            details = dict(history=ref["run_id"], opinions=ref["model_reviews"])
            if status == "ESCALATED":
                assert case["policy_http"]["http_status"] == 409 and case["fault_still_present"]
                assert case["scenario"] == "REVERSE_OBSERVATION_ORDER"
            else:
                assert status == "ADVISORY_ONLY" and images[run]["historical_run_id"] == ref["run_id"]
                shots = [("recurrence",run)]
        captures = []
        for phase, key in shots:
            image = images.pop(key)
            assert image.get("incident_type",family) == family
            name = image["screenshot"]
            assert Path(name).name == name and name.endswith("-"+key+".png")
            raw = files[name]
            assert hashlib.sha256(raw).hexdigest() == image["screenshot_sha256"]
            (out/name).write_bytes(raw)
            captures.append(dict(phase=phase, run=key, file=name))
        cited = decision["observed_evidence"]
        incident, = {p["incident_id"] for p in cited if p["run_id"] == run}
        record = review["receipt"]["record"]
        assert record["review_id"] == saved["review_id"]
        models = {}
        for call in record["invocations"]:
            role = call["role"].lower()
            assert role in ("analyst", "critic") and role not in models
            assert call["status"] == "VALIDATED"
            assert set(decision[role]["evidence_ids"]) <= {p["evidence_id"] for p in cited}
            models[role] = call["model"]
        assert len(models) == 2 and decision["analyst"]["candidate_id"] == decision["critic"]["candidate_id"]
        assert decision["analyst"]["verdict"] == "SELECT_CANDIDATE"
        assert decision["critic"]["verdict"] == ("CHALLENGE_CANDIDATE" if status == "ESCALATED" else "AGREE_CANDIDATE")
        rows.append(dict(family=family,run=run,status=status,points=points,shots=captures,details=details,
                         incident=incident, models=models, recorded=record["recorded_at"], evidence=cited,
                         attempts=case["action_attempts"],review=saved["review_id"],
                         analyst=decision["analyst"],critic=decision["critic"]))
    assert not images and not restart
    return dict(revision=revision,artifact=aid,sha256=sha,rows=rows)


def build_capacity(src, dest):
    out = dest / "capacity"
    out.mkdir()
    data = [campaign(src, out, *entry) for entry in SOURCES]
    assert len(list(out.glob("*.png"))) == 36
    # Keep the byte-identical PNGs available to offline exports on file://.
    # Browsers cannot reliably fetch adjacent files or read their canvas pixels.
    pictures = {p.name: base64.b64encode(p.read_bytes()).decode("ascii")
                for p in sorted(out.glob("*.png"))}
    html = Path(__file__).with_name("studio_capacity.html").read_text().replace(
        "/*PICTURES*/", json.dumps(pictures))
    (out/"index.html").write_text(html.replace("/*CAPACITY*/", json.dumps(data).replace("<",r"\u003c")))
