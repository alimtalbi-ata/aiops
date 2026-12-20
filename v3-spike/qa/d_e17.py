"""D #845. Offline recheck of independent Enterprise LAB episodes, no OCI download."""
import copy
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
import zipfile

SOURCE = "e4e006cff5cd36828135a31c550b767aaad444d3"
PROFILE = "sha256:ff4cbc53183f5ca2c141def907fbd40dbfa59341a3f1ceac5134048b95b39d58"
PINS = {
    "producer": {
        "run": 50549280079,
        "job": 155974464258,
        "sha": "e4e006cff5cd36828135a31c550b767aaad444d3",
        "artifact": 17334203676,
        "digest": "275fad29f4186859d09478ff0d0fc28351dd1ff958205c20676f816a17f1481d"
    },
    "functional": {
        "run": 50630896813,
        "job": 156229212361,
        "sha": "56e46f50bdc4e6a46dd7cf5a039daad8665701fa",
        "artifact": 17368465867,
        "digest": "bb911d2cde3156175725ed94ce95bda91383f7f7cdb5af508177cf53f3b9dd50"
    },
    "desktop": {
        "run": 50631877541,
        "job": 156232294353,
        "sha": "fea20648282b541411757c06985dd22e461c9f32",
        "artifact": 17368378127,
        "digest": "4e32eaaf12bd80d0a8a9c5d1d664c7034d8d02575df5dffb639c02c96290bc0f"
    },
    "campaign": {
        "run": 50578186834,
        "job": 156065206586,
        "sha": "3d06ba2e2276a5c30fa73ee3cc1aeb6f1215396d",
        "artifact": 17346567410,
        "digest": "196816028cd98d06ac653999aaea4d7332908cf85209366bbae2c6bf270f5306"
    },
    "payment": {
        "run": 50606241605,
        "job": 156152082914,
        "sha": "e195a0d4ee22ee39ae9ba788b5066d01a44ddb7e",
        "artifact": 17358182218,
        "digest": "c7f0e153bd45300eae68971742fc4bd4d714991e271cf5000e3d1a94e2e70e97"
    }
}


def check(ok, label):
    if not ok:
        raise ValueError(label)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def read(root, key):
    pin = PINS[key]
    path = root / (str(pin["artifact"]) + ".zip")
    check(digest(path.read_bytes()) == pin["digest"], key + " ZIP")
    with zipfile.ZipFile(path) as archive:
        if key == "producer":
            return {name: archive.read("proof/" + name) for name in
                    ("auth/manifest.json", "auth/manifest.sig", "auth/public.der", "image-bom.json")}
        if key == "payment":
            verify_png(archive)
        return {name.split("aiops-v3-rootless-ci/")[-1]: json.loads(archive.read(name))
                for name in archive.namelist() if name.endswith(".json")}


def authenticate(raw):
    with tempfile.TemporaryDirectory() as work:
        for name, data in raw.items():
            (Path(work) / Path(name).name).write_bytes(data)
        subprocess.run(["openssl", "pkeyutl", "-verify", "-pubin", "-keyform", "DER",
                        "-inkey", "public.der", "-rawin", "-in", "manifest.json",
                        "-sigfile", "manifest.sig"], cwd=work, check=True)
    m = json.loads(raw["auth/manifest.json"])
    check(m["source_sha"] == SOURCE and m["production_authorized"] is False, "manifest")
    check(m["bom_sha256"] == "sha256:" + digest(raw["image-bom.json"]), "BOM")
    return m, json.loads(raw["image-bom.json"])["images"], "sha256:" + digest(raw["auth/manifest.json"])


def episode(key, files, signed):
    manifest, images, statement = signed
    cold = files["full-receiver-proof/receipt.json"]
    inventory = files["full-receiver-proof/cold-images.json"]
    profile = files["named-receiver-profile/receipt.json"]
    ready = files["named-base-ready.json"]
    desktop = key == "desktop"
    result = files["named-current-desktop-result.json" if desktop else "named-signed-cold-functional.json"]
    for row in (cold, profile, ready, result):
        check(row["source_sha"] == SOURCE and row["production_authorized"] is False, "scope")
    for row in (cold, profile, result):
        check(row["result"] == "PASS" and row["bom_sha256"] == manifest["bom_sha256"], "manifest BOM")
    check(cold["signature_verified"] and cold["sbom_verified"] and not cold["product_build"]
          and cold["archive_sha256"] == manifest["archive_sha256"]
          and cold["producer_daemon"] == manifest["producer_daemon_id"] != cold["receiver_daemon"], "cold")
    check(cold["receiver_daemon"] == result["receiver_daemon"] and
          cold["producer_run"] == result["producer_run"] == PINS["producer"]["run"]
          and result["receiver_sha"] == PINS[key]["sha"], "receiver")
    check(profile["statement_sha256"] == statement and
          profile["profile_sha256"] == result["profile_sha256"] == PROFILE, "profile")
    check(len(images) == cold["restored_manifests"] == 24 and images.keys() == inventory.keys(), "roles")
    for role, record in inventory.items():
        check(record == {field: images[role][field] for field in
                         ("config_digest", "engine_image_id", "reference")}, "image " + role)
    check(set(ready["services"]) == {"postgres", "core", "twin", "evidence", "policy",
                                     "temporal-postgres", "temporal", "worker", "gamma"}
          and ready["migrations"] == (3 if desktop else 2), "base")
    run = result["run_id"]
    if desktop:
        access = files["named-signed-read-only.json"]
        check(access["result"] == "PASS" and access["read_migration_applied"] is True, "read migration")
        for row in (access, result):
            check(row["run_id"] == run and row["source_sha"] == SOURCE
                  and row["browser_image"] == images["enterprise-browser"]["reference"]
                  and row["production_authorized"] is False and row["authenticated_human_approval"] is False
                  and row["command_attempts"] == access["decision_grants"] == 0, "access")
        witnesses = access["witnesses"]
        for i, stage in enumerate(("before", "with_grant", "revoked")):
            w = witnesses[stage]
            check(w["run_id"] == run and w["incident_id"] == access["incident_id"], "witness identity")
            check(w["anonymous_http"] == result["anonymous_http"] == 401 and
                  w["authenticated_http"] == result["http_sequence"][i] == (403, 200, 403)[i]
                  and w["command_attempts"] == 0 and w["browser_verified"] is True
                  and w["production_authorized"] is False, "rights " + stage)
        cap = witnesses["with_grant"]["capture"]
        check(cap["sha256"] == result["capture_sha256"] and cap["size"] == result["viewport"]
              == [1920, 1080] and result["learn_qualified"] is False, "capture metadata")
    else:
        installed = files["named-installed-result.json"]
        check(installed["run_id"] == run and installed["source_sha"] == SOURCE and
              installed["verification"] == result["verification"] == "RECOVERED"
              and installed["production_authorized"] is False and installed["learn_qualified"] is False
              and installed["target"] == images["e17-target"]["reference"]
              and installed["idp"] == result["external_idp_reference"]
              and result["external_idp_in_signed_bom"] is False, "functional")
    if key == "payment":
        payment(files, run)
    return run, cold["receiver_daemon"]


def campaign(files):
    row = files["full-receiver-proof/campaign-failure/summary.json"]
    cases = {c["incident_type"]: c for c in row["cases"]}
    vc = cases["VCENTER_API_DOWN"]
    check(row["source_sha"] == SOURCE and row["production_authorized"] is False and
          row["completed"] == row["worker_receipts"] == row["temporal_histories"] == 1
          and row["runs"] == 2 and row["validated_model_calls"] == 4, "campaign")
    check(cases["NAS_PROTOCOL_UNAVAILABLE"]["result"] == "PASS" and
          vc["phase"] == "ADMISSION_MODEL_AGREEMENT" and vc["result"] == "REFUSED_OR_FAILED"
          and vc["admission_diagnostics"]["assessment_state"] == "DISPUTED", "disagreement")

def verify_png(archive):
    captures = json.loads(archive.read("named-console-capture.json"))["captures"]
    hd = [c for c in captures if c["viewport"] == [1920, 1080]]
    check(len(hd) == 3, "HD count")
    for item in hd:
        raw = archive.read(item["file"])
        check(digest(raw) == item["sha256"] and raw[:8] == b"\x89PNG\r\n\x1a\n"
              and raw[16:24] == bytes.fromhex("0000078000000438"), "PNG")


def payment(files, run):
    p = files["payment-845.json"]
    pg = files["named-postgres-native.json"]
    ui = files["named-console-capture.json"]
    temporal = files["named-temporal-native.json"]
    denial = files["named-denial-proof.json"]
    after = p["comparison_run_id"]
    for row in (p, pg, ui):
        check(row["run_id"] == run != after and row["comparison_run_id"] == after
              and row["source_sha"] == SOURCE and row["production_authorized"] is False, "payment pair")
    check(denial["anonymous_refused"] and denial["without_grant_refused"] and denial["run_id"] == run,
          "payment denial")
    snapshot = pg["snapshot"]
    records = {r["run_id"]: r for r in snapshot["runs"]}
    check(set(records) == {run, after} and records[run]["status"] == "RESOLVED"
          and records[after]["status"] == "CREATED"
          and records[run]["incident_id"] == p["incident_id"] != records[after]["incident_id"]
          and all(r["synthetic"] is True for r in records.values()), "distinct comparison")
    grant, = snapshot["grants"]
    check(grant["run_id"] == run and grant["incident_id"] == p["incident_id"]
          and grant["action"] == "RESET_LAB_HTTP_DELAY" and grant["revoked"] is False,
          "payment grant snapshot")
    check({(r["run_id"], r["decision"]) for r in snapshot["policy"]} ==
          {(run, "SIMULATE"), (after, "SIMULATE")}, "payment policy")
    check(temporal["workflow_id"] == run and temporal["temporal_run_id"] == ui["temporal_run_id"]
          and p["action_receipt_sha256"] == temporal["action_receipt_sha256"] == ui["action_receipt_sha256"]
          and temporal["event_projection_sha256"] == ui["temporal_event_projection_sha256"]
          and len(temporal["events"]) == p["history_events"] == 11, "Temporal")
    check(all(c["run_id"] == run and c["source_sha"] == SOURCE for c in ui["captures"])
          and ui["same_origin_write_attempts"] == 0, "capture identity")
    ms = p["measurements"]
    check(ms["incident_ms"] > ms["recovery_ms"] > 0 and p["verification"] == "RECOVERED"
          and p["learn_qualified"] is False, "payment measurement")

def verify(root):
    suite = ET.Element("testsuite", name="D845_E17")
    rows = {k: read(root, k) for k in PINS}
    signed = authenticate(rows.pop("producer"))
    ET.SubElement(suite, "testcase", name="manifest_signature_and_bom")
    campaign(rows.pop("campaign"))
    ET.SubElement(suite, "testcase", name="incomplete_nas_vcenter_kept_on_hold")
    seen = {}
    for key, data in rows.items():
        run, daemon = episode(key, data, signed)
        check(all(run != r and daemon != d for r, d in seen.values()), "mixed episodes")
        seen[key] = (run, daemon)
        ET.SubElement(suite, "testcase", name=key)

    def reject(key, path, value, reason):
        data = copy.deepcopy(rows[key])
        target = data
        for field in path[:-1]:
            target = target[field]
        target[path[-1]] = value
        try:
            episode(key, data, signed)
        except ValueError as exc:
            check(str(exc) == reason, "unexpected rejection")
        else:
            raise AssertionError(path)
        ET.SubElement(suite, "testcase", name="reject_" + "_".join(map(str, path)))

    result = "named-current-desktop-result.json"
    access = "named-signed-read-only.json"
    reject("desktop", [result, "production_authorized"], True, "scope")
    reject("desktop", [result, "receiver_daemon"], seen["functional"][1], "receiver")
    reject("desktop", [result, "receiver_sha"], PINS["functional"]["sha"], "receiver")
    reject("desktop", [result, "profile_sha256"], "other", "profile")
    reject("desktop", ["full-receiver-proof/cold-images.json", "gamma", "config_digest"],
           "other", "image gamma")
    reject("desktop", [access, "witnesses", "with_grant", "run_id"], seen["functional"][0], "witness identity")
    reject("desktop", [access, "witnesses", "before", "anonymous_http"], 200, "rights before")
    reject("desktop", [access, "witnesses", "revoked", "authenticated_http"], 200, "rights revoked")
    reject("desktop", [access, "decision_grants"], 1, "access")
    reject("desktop", [result, "capture_sha256"], "other", "capture metadata")
    reject("functional", ["named-installed-result.json", "run_id"], seen["desktop"][0], "functional")
    reject("functional", ["named-installed-result.json", "learn_qualified"], True, "functional")
    pg = "named-postgres-native.json"
    reject("payment", [pg, "comparison_run_id"], seen["desktop"][0], "payment pair")
    reject("payment", ["named-temporal-native.json", "workflow_id"], seen["functional"][0], "Temporal")
    reject("payment", ["named-console-capture.json", "run_id"], seen["desktop"][0], "payment pair")
    reject("payment", [pg, "snapshot", "grants", 0, "run_id"], seen["desktop"][0], "payment grant snapshot")
    reject("payment", [pg, "snapshot", "policy", 0, "decision"], "ALLOW", "payment policy")
    suite.set("tests", str(len(suite)))
    suite.set("failures", "0")
    ET.ElementTree(suite).write(root / "d-e17.xml", encoding="utf-8", xml_declaration=True)
    print(json.dumps({"tests": len(suite), "independent_episodes": seen, "l4": "HOLD",
                      "production_authorized": False, "runtime_replayed_by_audit": False}))


if __name__ == "__main__":
    verify(Path(sys.argv[1]))
