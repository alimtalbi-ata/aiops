"""Offline, read-only recheck of pinned public GitHub Actions receipts, 2026-12-13.

A successful audit means the recorded outcomes match, including two historical failures if supplied.
No extraction, Docker, credentials, inference, workflow, admission or network.
"""
import argparse
import hashlib
import io
import json
from pathlib import Path
from zipfile import ZipFile

# Fix the expected GitHub blob independently of any embedded checksum.
ORIGINALS = {
    "s3": (49149407596, 16690373533, 2681,
           "ebb8c03cfcb64452bfede794064078dd5c2b2e96d6c8f99ef03f6e24c1eb1b8b",
           "960728fbfea3ffc1fb5326a7d69ebeef438d96cb", "independent.json"),
    "noc": (49149407524, 16690764102, 4044630,
           "5e737bfa5ff5608b247e3135f9de329a38ef43ad4c87db16dbb762a8bcf3baa0",
           "960728fbfea3ffc1fb5326a7d69ebeef438d96cb", "browser-audit.json"),
    "kit": (49149882099, 16691308217, 3253996,
           "9359bbec62f75ea9d2ed42c897cc36c50e7ef2c6aa4b1de3c983e5b05e1cb5aa",
           "0e39f027006c1eb5c9cdaa80a0f3b27ef6600668", "home/runner/work/_temp/capacity-client-audit.json"),
    "repeat": (49149877164, 16690219667, 2623,
           "b8523b88a9042586104113d483546aa4fb8ed212e3b8ef2361a8d2f0178d9766",
           "960728fbfea3ffc1fb5326a7d69ebeef438d96cb", "independent.json"),
    "e32": (49106636475, 16673526713, 4707,
            "f7b4e5e9f2302920a699e878d12b0b5ff1d326fd22623a60a8a696f2cb323d12",
            "63606ba994a23940bdbc22999018bbef0d156262", "e32-persisted.json"),
    "e33": (49105068967, 16672163860, 1924,
            "35d635c744fe94081417eea85b4f5daf575afb7bd097fa411806ccfa511864b7",
            "1792428ddd5a5516c55ad4c32a5a056274659a5f", "report.json"),
}


def check(condition, message):
    if not condition:
        raise ValueError(message)


def digest(value):
    raw = json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(raw).hexdigest()


def read(key, path):
    run, artifact, length, sha, commit, member = ORIGINALS[key]
    with path.open("rb") as stream:
        raw = stream.read(length + 1)
    check(len(raw) == length and hashlib.sha256(raw).hexdigest() == sha,
          f"{key}: expected original ZIP {artifact} from GitHub Actions {run}")
    with ZipFile(io.BytesIO(raw)) as archive:
        check(archive.testzip() is None, "corrupt archive")
        data = json.loads(archive.read(member))
        if "sha.txt" in archive.namelist():
            check(archive.read("sha.txt").decode().strip() == commit, "wrong checkout")
        if key == "noc":
            items = data["captures"] + data["dossier_captures"]
            check(len({x["screenshot"] for x in items}) == 24 and
                  all(hashlib.sha256(archive.read(x["screenshot"])).hexdigest() == x["sha256"]
                      for x in items), "capture binding")
            check(hashlib.sha256(archive.read("GAMMA-NOC.html")).hexdigest() == data["offline_sha256"],
                  "wrong offline projection")
        if key == "kit":
            return kit_proof(archive, data, commit)
    check(data["source_sha"] == commit and data["production_authorized"] is False,
          "source or authority mismatch")
    return data


def media(rows, status):
    keys = {"products/1/image.png", "products/1/description.txt", "products/1/demo.mp4"}
    check(len(rows) == 3 and {m["key"] for m in rows} == keys and
          all(m["status"] == status for m in rows), "unexpected HTTP media")
    return {m["key"]: m["sha256"] for m in rows}


def samples(d, expected_run="RUN-46242DD8A6AB1768"):
    check(d["classification"] == "E34_INDEPENDENT_SAMPLE_LAB" and d["result"] == "PASS"
          and d["action_owner"] == "LAB_TEST_CLEANUP" and d["operational_decision"] == "DENY",
          "wrong S3 scope")
    s = d["snapshot"]
    run, observations, refs = s["run"], s["observations"], s["evidence"]
    check(run["mode"] == "DEMO" and run["status"] == "CREATED"
          and run["run_id"] == expected_run, "unexpected Core state")
    roles = ["BASELINE", "FAULT", "REFRESH"]
    check([ref["observation_role"] for ref in refs] == roles and
          len({ref["evidence_id"] for ref in refs}) == 3, "missing or repeated Evidence")
    for ref in refs:
        role = ref["observation_role"]
        fields = {k: run[k] for k in ("run_id", "incident_id")}
        check(all(ref[k] == v for k, v in fields.items()) and
              ref["payload_hash"] == digest(dict(fields, observation_role=role,
                                                 observation=observations[role])), "unbound Evidence")
    base, first, second = [observations[k] for k in roles]
    check(base == d["baseline"] and base["target"]["replicas"] == 1
          and first["target"] == second["target"] and first["target"]["replicas"] == 0
          and all(base["target"][k] == first["target"][k] for k in ("image","volume","service_id")),
          "target changed")
    for obs in (first, second):
        check(obs["baseline_sha256"] == digest(base["target"])
              and obs["observation_sha256"] == digest({k:v for k,v in obs.items() if k != "observation_sha256"})
              and obs["operational_decision"] == "DENY" and obs["max_attempts"] == 0
              and all(obs[k] is False for k in ("action_authorized","worker_action_verified","production_authorized")),
              "observation identity or authority mismatch")
        media(obs["media"], 503)
    deltas = {}
    for key, value in (("s3", 0), ("postgres", 1)):
        a, b = first[key], second[key]
        check(a["value"] == b["value"] == value and
              a["oldest_sample_at"] <= a["observed_at"] < b["oldest_sample_at"] <= b["observed_at"]
              and all(0 <= x["observed_at"]-x["oldest_sample_at"] <= 20 for x in (a,b)),
              "repeated, stale or future sample")
        deltas[key] = round(b["oldest_sample_at"] - a["oldest_sample_at"], 3)
    polls = d["polls"]
    check(polls[0]["observation_sha256"] == first["observation_sha256"], "wrong initial observation")
    index = next(i for i, p in enumerate(polls) if p["observation_sha256"] == second["observation_sha256"])
    check(index > 0 and all(any(p[k]["oldest_sample_at"] <= first[k]["observed_at"]
                               for k in ("s3","postgres")) for p in polls[1:index]), "skipped eligible sample")
    for k in ("s3", "postgres"):
        series = [p[k] for p in polls[:index+1]]
        check(all(0 <= p["observed_at"] - p["oldest_sample_at"] <= 20 for p in series)
              and all(n["oldest_sample_at"] >= p["oldest_sample_at"]
                      and n["observed_at"] >= p["observed_at"]
                      for p, n in zip(series, series[1:])), "invalid intermediate time")
    check(base["s3"]["value"] == d["restored"]["value"] == 1
          and media(d["before"],200) == media(d["after"],200)
          and 8000 <= d["remaining_ms"] <= 60000, "cleanup or budget mismatch")
    return dict(run=run, sample_delta_seconds=deltas, intermediate_reads_not_selected=index-1,
                evidence=[r["evidence_id"] for r in refs], http=[200,503,503,200],
                fault_to_readback_ms=d["fault_to_readback_ms"], owner_budget_left_ms=d["remaining_ms"],
                result="PASS_SAMPLE_READBACK_ONLY", cleanup=d["action_owner"], decision="DENY")


def noc(d):
    check(d["classification"] == "GAMMA_NOVASHOP_RETAINED_REPLAY_BROWSER" and d["result"] == "PASS"
          and d["offline_verified"] and d["replay_isolation_verified"] and d["altered_projection_rejected"]
          and d["live_service_readback"] is False and d["new_replay_requests"] == 0
          and d["dossier_sources"] == [49117451819, 49002041790] and d["audit_run"] == 49040643796
          and len(d["dossier_captures"]) == 21 and len(d["captures"]) == 3
          and sorted(x["viewport"] for x in d["captures"]) == [[1440,900],[1600,1000],[1920,1080]]
          and all(x["tamper_rejected"] and x["clear_verified"] and x["new_http_requests"] == 0
                  for x in d["captures"]), "wrong GAMMA offline scope")
    return dict(result="PASS_OFFLINE_ONLY", captures=24, offline_sha256=d["offline_sha256"],
                replay_isolation=True, new_replay_requests=0)


def kit_proof(archive, audit, commit):
    prefix = "tmp/aiops-v3-ci/capacity-client-proof/"
    browser = json.loads(archive.read(prefix + "capacity-client-browser.json"))
    post = json.loads(archive.read(prefix + "capacity-real-ai-readback.json"))
    check(audit["source_sha"] == commit and audit["integrity_pass"] is True
          and audit["l4_ready"] is False and audit["runtime_independently_executed"] is False
          and audit["worker_history"]["production_authorized"] is False and
          audit["navigation"] == {"strict_pass": True, "transitions": 7}, "unexpected kit scope")
    check(all(d["source_sha"] == commit and d["result"] == "PASS" and
              d["production_authorized"] is False and d["inference_performed"] is False
              for d in (browser, post)), "wrong kit readback")
    check(browser["classification"] == "V3_CAPACITY_LEARN_BROWSER_READBACK" and
          post["classification"] == "V3_CAPACITY_POST_RESTART_READBACK" and
          post["recovered"] == post["negative_escalated"] == post["learned"] == 3
          and len(post["cases"]) == 9 and post["workflow_submissions"] == 0
          and audit["post_action_restart_receipt_present"] is True, "post-restart scope")
    views, replay = browser["views"], browser["recurrence_views"]
    check(len(views) == audit["gamma_views"] == 15 and len(replay) == audit["recurrences"] == 3
          and len({v["screenshot"] for v in views + replay}) == audit["desktop_png"] == 18
          and len({v["review_id"] for v in replay}) == 3
          and len(browser["navigation_views"]) == 7, "unexpected kit coverage")
    for v in views + replay:
        check(hashlib.sha256(archive.read(prefix + "browser/" + v["screenshot"])).hexdigest()
              == v["screenshot_sha256"], "kit screenshot mismatch")
    cases = {c["run_id"]: c for c in post["cases"]}
    for v in replay:
        run, history = cases[v["run_id"]], cases[v["historical_run_id"]]
        check(run["review_id"] == v["review_id"] and history["learned"] is True
              and history["case_id"] == v["learn_reference"]
              and history["incident_type"] == run["incident_type"]
              and run["run_id"] != history["run_id"], "wrong decision, history or Run")
    return dict(result="PASS_CAPACITY_ONLY", views=len(views), recurrences=len(replay),
                desktop_png=audit["desktop_png"], navigation=audit["navigation"]["transitions"],
                l4_ready=False, measured_after_restart=True)


def e32(d):
    cases = d["cases"]
    failed = [x for x in cases if x["result"] != "VALIDATED_PAIR_PERSISTED"]
    check(d["result"] == "INCOMPLETE" and len(cases) == 4 and len(failed) == 1 and
          failed[0]["error"] == "ValueError: incomplete validated model pair" and
          failed[0]["incident_type"] == "CACHE_CONNECTION_FAILURE" and
          d["policy_action_admissions"] == d["worker_executions"] == 0 and not d["learn_eligible"],
          "wrong E32 result")
    expected = [("ANALYST", "qwen2.5:0.5b-instruct"), ("CRITIC", "qwen2.5:7b-instruct")]
    for case in cases:
        if case["result"] == "VALIDATED_PAIR_PERSISTED":
            calls = case["record"]["assessment"]["invocations"]
            check([(c["role"], c["model"]) for c in calls] == expected
                  and all(c["status"] == "VALIDATED" for c in calls), "wrong model attestations")
    check(d["reviews"] == d["guarded_publications"] == 3 and d["evidence"] == 9
          and "record" not in failed[0] and failed[0]["published_run_id"] == "RUN-794A4A7E80F06E07",
          "wrong E32 persistence scope")
    return dict(result=d["result"], validated_pairs=3, attempts=4, error=failed[0]["error"],
                published_run=failed[0]["published_run_id"], role_attribution="UNKNOWN")


def e33(d):
    cases = d["cases"]
    check(d["result"] == "FAIL" and d["action_authorized"] is False and
          d["live_core_readback"] is False and d["live_freshness_attested"] is False and
          all(c["operational_decision"] == "DENY" and not c["causality_established"] and
              len(c["invocations"]) == 2 and all(r["status"] == "VALIDATED" for r in c["invocations"])
              for c in cases), "unexpected E33 scope")
    states = {c["scenario_id"]: c["state"] for c in cases}
    check(states == {"NOVASHOP_S3_DOWN":"OBSERVATION_SUPPORTED",
                     "NOVASHOP_S3_MEDIA_MISSING":"DISPUTED"}, "unexpected E33 cases")
    return dict(result="FAIL", states=states, action_authorized=False)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("s3", type=Path)
    cli.add_argument("--e32", type=Path)
    cli.add_argument("--e33", type=Path)
    cli.add_argument("--noc", type=Path)
    cli.add_argument("--kit", type=Path)
    cli.add_argument("--repeat", type=Path)
    args = cli.parse_args()
    checks = {"s3": samples, "e32": e32, "e33": e33, "noc": noc, "kit": lambda data: data,
              "repeat": lambda data: samples(data, "RUN-844335CE9B65ACCB")}
    try:
        results = {k: dict(checks[k](read(k, v)), checkout=ORIGINALS[k][4], artifact=ORIGINALS[k][1])
                   for k, v in vars(args).items() if v}
        if "repeat" in results:
            first, second = results["s3"], results["repeat"]
            check(first["checkout"] == second["checkout"]
                  and first["run"]["incident_id"] != second["run"]["incident_id"]
                  and set(first["evidence"]).isdisjoint(second["evidence"]),
                  "repeat must use its own incident and observations on the same checkout")
    except (ValueError, OSError, KeyError) as error:
        cli.error(str(error))
    print(json.dumps(results, indent=2, sort_keys=True))
