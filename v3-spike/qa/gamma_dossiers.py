"""Rebuild GAMMA's read-only dossiers from the original E34 and E32 action ZIPs.
No network, no extraction, no execution of code from archives. The operator page
stores only a public LAB projection, never the source payloads or credentials.
"""
import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from zipfile import ZipFile

PINS = {
    "E34": (49117451819, 16677069486, "8d00b039e9ec6eec7ade513a9b79898957bb40a2dfcc79c047dd4100373d4923"),
    "E32": (49002041790, 16628408685, "94a078b6beb4ab0e5d37950aa25b21da3f3d2952de5eec947462d5014c15e93b"),
}
START = "// BEGIN GAMMA DOSSIERS"
END = "// END GAMMA DOSSIERS"
OPERATOR = Path(__file__).resolve().parents[1] / "vertical" / "operator.html"


def check(ok, label):
    if not ok:
        raise ValueError(label)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def archive(path, name):
    from io import BytesIO
    check(path.stat().st_size < 2**20, "oversize " + name)
    data = path.read_bytes()
    check(digest(data) == PINS[name][2], "foreign archive " + name)
    return ZipFile(BytesIO(data))


def common(key, row, models, ids, resource, history, verify):
    run, artifact, sha = PINS[key]
    check([m["role"] for m in models] == ["ANALYST", "CRITIC"] and
          all(m["status"] == "VALIDATED" for m in models), "model pair")
    check(row["production_authorized"] is False, "production")
    return dict(code=key, campaign=run, artifact=artifact, sha=sha,
                run=row["run_id"], incident=row["incident_id"], resource=resource,
                evidence=ids, events=history["history_event_count"], verify=verify,
                models=[{k: m[k] for k in ("role", "model", "latency_ms", "total_tokens", "status")} for m in models])


def utc(seconds):
    return datetime.fromtimestamp(seconds, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def nova(path):
    with archive(path, "E34") as z:
        d = json.loads(z.read("e34/e34.json"))
    core = d["signed_core_read"]["readback"]
    r, v, review = core["recorded"], d["private_verify"], d["review"]["review"]
    action, history, case = d["worker_effect"], d["temporal_history"], d["private_learn"]["case"]
    check(r["run_id"] == v["run_id"] == review["run_id"] == history["workflow_id"] ==
          case["source_run_id"] == core["terminal"]["run_id"] == "RUN-EB1620BEB14FEF14", "E34 run")
    check(r["incident_id"] == v["incident_id"] == review["incident_id"] == case["incident_id"], "E34 incident")
    check(r["effect_sha256"] == v["action_receipt_sha256"] == d["worker_effect_sha256"] and
          r["verify_sha256"] == case["verification_sha256"] == d["private_verify_sha256"] and
          r["temporal_history_sha256"] == history["history_sha256"] == v["history_sha256"], "E34 links")
    check(r["terminal_status"] == core["postgres_status"] == "RESOLVED" and
          d["private_verify_attested"] and not d["aiops_verify_attested"] and
          v["status"] == "RECOVERED" and not v["causality_established"] and
          case["root_cause"] == "UNKNOWN" and d["private_learn_result"] == "PASS", "E34 outcome")
    check(action["admission_id"] == v["admission_id"] and d["policy_admission_consumed"] and
          action["status"] == "SERVICE_UPDATE_ACCEPTED" and history["activity_attempt"] == 1 and
          d["physical_recovery_verified_by_campaign"] and not d["production_authorized"], "E34 effect")
    result = common("E34", r, review["invocations"], review["analyst"]["evidence_ids"],
                    action["binding"]["lab_action"]["resource"], history, r["verify_sha256"])
    m = v["measurements"]
    table = []
    for key, label in [("image.png", "Image"), ("description.txt", "Description"), ("demo.mp4", "Vidéo")]:
        samples = [next(x for x in phase["media"] if x["key"] == "products/1/" + key)
                   for phase in (d["physical_baseline"], d["observation"], m)]
        check(samples[0]["sha256"] == samples[2]["sha256"], "media mismatch")
        table.append([label] + [x["status"] for x in samples])
    order = m["order_replay"]["body"]
    check(order["replayed"] and len(v["checks"]) == 5 and all(v["checks"].values()), "private checks")
    result.update(source=d["source_sha"], rows=table, version=r["final_version"],
                  status=r["terminal_status"], verdict=r["component_verdict"],
                  cents=order["total_cents"], learn=case["case_id"], checks=list(v["checks"]),
                  times=[utc(d["observation"]["observed_at"]), action["consumed_at"],
                         action["completed_at"], utc(m["observed_at_ns"] / 1e9), case["learned_at"]])
    return result


def cache(path):
    with archive(path, "E32") as z:
        def read(name):
            return json.loads(z.read("tmp/aiops-v3-rootless-ci/e32-action-proof/" + name + ".json"))
        r, m, pg, t, ui, j = map(read, ["core-terminal-readback", "e32-demo-measurements",
            "postgres-terminal-readback", "temporal-terminal-readback", "temporal-ui-receipt", "joined-cache-receipt"])
        check(digest(z.read("tmp/aiops-v3-rootless-ci/e32-action-proof/temporal-history.png")) ==
              ui["capture_sha256"], "E32 screenshot")
    check(all(x["run_id"] == "RUN-94158055D713B6A4" for x in (r, m, pg["run"], t, ui, j)), "E32 run")
    check(all(x["incident_id"] == r["incident_id"] for x in (m, pg["run"], t, j)), "E32 incident")
    check(t["temporal_run_id"] == r["temporal_run_id"] == ui["temporal_run_id"] == j["temporal_run_id"]
          and ui["history_sha256"] == j["temporal_history_sha256"] == t["history"]["history_sha256"]
          and j["verify_record_sha256"] == m["verify_record_sha256"], "E32 history")
    check(pg["matches_core_api"] and pg["run"]["status"] == r["status"] == "BLOCKED" and
          pg["event"]["decision"] == r["component_verdict"] == "NOT_RECOVERED" and
          not any(x["learn_eligible"] for x in (r, pg, j, t)) and
          ui["execution_status_badge"] == "Completed" and not m["continuous_series"], "E32 outcome")
    w = m["measurement_windows"]["items"]
    check([x["phase"] for x in w] == ["baseline", "incident", "after"] and
          all(x["successes"] == j["probe_successes"][x["phase"]] for x in w), "E32 windows")
    result = common("E32", r, m["model_receipts"]["items"], r["original_evidence_ids"],
                    j["resource"], t["history"], m["verify_record_sha256"])
    result.update(source=r["source_sha"], version=r["version"], status=r["status"], verdict=r["component_verdict"],
                  rows=[["Connexions"] + [str(x["successes"]) + "/" + str(x["attempts"]) for x in w]],
                  temporal=r["temporal_run_id"], times=[w[1]["started_at_utc"], t["events"][0]["event_time_utc"],
                  t["events"][-1]["event_time_utc"], w[2]["ended_at_utc"]])
    return result


def projection(e34, e32):
    data = json.dumps([nova(e34), cache(e32)], ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    check(not any(c in data for c in ("<", ">", "&", "'", chr(92))), "unsafe literal")
    return "const pinned='" + digest(data.encode()) + "', raw='" + data + "';"


def export(page, payload):
    script = page.split(START, 1)[1].split(END, 1)[0]
    check(script.count(payload) == 1, "operator projection does not match the two original archives")
    return ('<!doctype html><html lang="fr"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; '
            'script-src \'unsafe-inline\'; connect-src \'none\'; base-uri \'none\'; form-action \'none\'">'
            '<title>GAMMA · Dossiers d’exploitation</title><body><div id="gamma-offline"></div>'
            '<noscript>Activer JavaScript pour consulter ces deux archives locales.</noscript><script>' +
            script + '</script></body></html>')


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("e34", type=Path)
    parser.add_argument("e32", type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    payload = projection(args.e34, args.e32)
    if args.out:
        args.out.write_text(export(OPERATOR.read_text(encoding="utf-8"), payload), encoding="utf-8")
    else:
        print(payload)
