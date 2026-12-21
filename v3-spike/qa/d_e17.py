"""D #845. Offline recheck of independent Enterprise LAB episodes, no OCI download."""
import base64
import struct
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
    "runtime1140": {
        "run": 50697577840,
        "job": 156438817967,
        "sha": "94587778dbae3e2b3cf088bc2607ee0281f60030",
        "artifact": 17395425721,
        "digest": "1749a2cac58e874521080bb63f34bc79d9fbf18aac28bbb84698d0f6c234d150"
    },
    "photos1140": {
        "run": 50697577840,
        "job": 156438817967,
        "sha": "94587778dbae3e2b3cf088bc2607ee0281f60030",
        "artifact": 17395465679,
        "digest": "267ea2bb5220f78af423b56d118a6999784400e1a7dd4e59c82a7f69f8ed69d5"
    },
    "gallery1140": {
        "run": 50701676658,
        "job": 156451768392,
        "sha": "8b1d551b55efff482a631369f04cfa5dbf28d10a",
        "artifact": 17396487608,
        "digest": "44ad93081275ad56725d6bc08266f29f0b2d498d19e402090fe2cbd1c2eecc78"
    },
    "cold": {
        "run": 50671626678,
        "job": 156357022196,
        "sha": "75040216859fd9f5e346da6e737b83eae9c8e7c6",
        "artifact": 17383969343,
        "digest": "195695ee0dbeb5299cd5e865b0ecd45a8cc16fe0e580858ef7ba181518a3edfd"
    },
    "pr1140": {
        "run": 50677159799,
        "job": 156374306588,
        "sha": "7b3b9c0b1d9d72a3209e8c60ccc960030e2e4c94",
        "artifact": 17386954869,
        "digest": "bbff0953dbb28d07a6dfd0f83a86a2848a3eff2c945a12303dac1b3b06bad194"
    },
    "native": {
        "run": 50640330916,
        "job": 156258854818,
        "sha": "94651868136448a1106e634d03ca03a2c5254b43",
        "artifact": 17371613760,
        "digest": "cb655ad418500b85c58e18ae6aeab886349f08968735f4a38137993038fad0f2"
    },
    "captures": {
        "run": 50640330916,
        "job": 156258854818,
        "sha": "94651868136448a1106e634d03ca03a2c5254b43",
        "artifact": 17371618680,
        "digest": "ddcaafeb61e5de1d54ef39de07e7f1a5e9ac4b5ce59fbfcb81c6a712ed678053"
    },
    "successor": {
        "run": 50654416833,
        "job": 156302961648,
        "sha": "2c1eccced86a98290c2aeac2715367a85838b5ee",
        "artifact": 17378026588,
        "digest": "5c9337c8e57cd38029bf600a9db4b8a15b46411574d137018a2a86d36f5efe43"
    },
    "viewer": {
        "run": 50664199537,
        "job": 156333522787,
        "sha": "74918620e0061d55593e99c5b224f279f1010053",
        "artifact": 17382095859,
        "digest": "07b2bc01f71c1e33a08a40075294a8a81ca1d0cf1a69605938d86f9167396009"
    },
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
        if key in ("producer", "successor", "pr1140"):
            return {name: archive.read("proof/" + name) for name in
                    ("auth/manifest.json", "auth/manifest.sig", "auth/public.der", "image-bom.json")}
        if key == "viewer":
            return archive.read("GAMMA-six-consoles.html")
        if key in ("captures", "photos1140", "gallery1140"):
            return {n: json.loads(archive.read(n)) if n.endswith(".json") else archive.read(n)
                    for n in archive.namelist()}
        if key == "payment":
            verify_png(archive)
        return {name.split("aiops-v3-rootless-ci/")[-1]: json.loads(archive.read(name))
                for name in archive.namelist() if name.endswith(".json")}


def authenticate(raw, source=SOURCE):
    with tempfile.TemporaryDirectory() as work:
        for name, data in raw.items():
            (Path(work) / Path(name).name).write_bytes(data)
        subprocess.run(["openssl", "pkeyutl", "-verify", "-pubin", "-keyform", "DER",
                        "-inkey", "public.der", "-rawin", "-in", "manifest.json",
                        "-sigfile", "manifest.sig"], cwd=work, check=True)
    m = json.loads(raw["auth/manifest.json"])
    check(m["source_sha"] == source and m["production_authorized"] is False, "manifest")
    check(m["bom_sha256"] == "sha256:" + digest(raw["image-bom.json"]), "BOM")
    return m, json.loads(raw["image-bom.json"])["images"], "sha256:" + digest(raw["auth/manifest.json"])


def episode(key, files, signed, *, source=SOURCE, profile_hash=PROFILE, producer="producer"):
    manifest, images, statement = signed
    cold = files["full-receiver-proof/receipt.json"]
    inventory = files["full-receiver-proof/cold-images.json"]
    profile = files["named-receiver-profile/receipt.json"]
    ready = files["named-base-ready.json"]
    desktop = key == "desktop"
    result = files["named-current-desktop-result.json" if desktop else "named-signed-cold-functional.json"]
    for row in (cold, profile, ready, result):
        check(row["source_sha"] == source and row["production_authorized"] is False, "scope")
    for row in (cold, profile, result):
        check(row["result"] == "PASS" and row["bom_sha256"] == manifest["bom_sha256"], "manifest BOM")
    check(cold["signature_verified"] and cold["sbom_verified"] and not cold["product_build"]
          and cold["archive_sha256"] == manifest["archive_sha256"]
          and cold["producer_daemon"] == manifest["producer_daemon_id"] != cold["receiver_daemon"], "cold")
    check(cold["receiver_daemon"] == result["receiver_daemon"] and
          cold["producer_run"] == result["producer_run"] == PINS[producer]["run"]
          and result["receiver_sha"] == PINS[key]["sha"], "receiver")
    check(profile["statement_sha256"] == statement and
          profile["profile_sha256"] == result["profile_sha256"] == profile_hash, "profile")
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
            check(row["run_id"] == run and row["source_sha"] == source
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
        check(installed["run_id"] == run and installed["source_sha"] == source and
              installed["verification"] == result["verification"] == "RECOVERED"
              and installed["production_authorized"] is False and installed["learn_qualified"] is False
              and installed["target"] == images["e17-target"]["reference"]
              and installed["idp"] == result["external_idp_reference"]
              and result["external_idp_in_signed_bom"] is False, "functional")
    if key == "payment":
        payment(files, run)
    if key == "native":
        native(files, images)
    return run, cold["receiver_daemon"]


def campaign(files):
    row = files["full-receiver-proof/campaign-failure/summary.json"]
    cases = {c["incident_type"]: c for c in row["cases"]}
    vc = cases["VCENTER_API_DOWN"]
    admission = vc["admission_diagnostics"]
    check(admission["analyst_verdict"] == "SELECT_CANDIDATE" and
          admission["critic_verdict"] == "CHALLENGE_CANDIDATE" and
          admission["validated_count"] == admission["invocation_count"] == 2 and
          admission["lease_remaining"] is admission["expected_model_order"] is True, "vCenter votes")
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

def native(files, images):
    base = files["named-signed-cold-functional.json"]
    ui = files["named-console-capture.json"]
    final = files["named-current-multiconsole-result.json"]
    run = base["run_id"]
    check(run == "RUN-636A6156A9694FCB" and ui["comparison_run_id"] == "RUN-B635AD8C9FB0D5F6",
          "native pair")
    check(ui["run_id"] == run and ui["source_sha"] == SOURCE and ui["result"] == "PASS"
          and ui["production_authorized"] is ui["named_operator_browser_qualified"] is False
          and ui["same_origin_write_attempts"] == 0 and ui["phase"] == "FINAL_READBACK"
          and ui["browser_id"] == images["enterprise-browser"]["engine_image_id"]
          and ui["temporal_ui"] == images["temporal-ui"]["reference"], "native browser")
    check(final["profile_sha256"] == PROFILE and final["learn_qualified"] is False
          and final["verification"] == "RECOVERED" and final["consoles"] ==
          ["gamma", "temporal-ui", "prometheus", "grafana", "glpi", "n8n"], "console scope")
    specs = {"named-signed-console-result.json": ("temporal-ui", "enterprise-browser"),
             "named-signed-observability-result.json": ("prometheus", "grafana", "enterprise-browser"),
             "named-signed-business-consoles.json": ("glpi", "glpi-db", "n8n", "enterprise-browser")}
    for row in [final, *(files[name] for name in specs)]:
        check(row["result"] == "PASS" and row["production_authorized"] is False
              and all(row[k] == base[k] for k in ("source_sha", "receiver_sha", "producer_run",
                                                   "receiver_daemon", "bom_sha256", "run_id")), "console binding")
    for name, roles in specs.items():
        check(files[name]["images"] == {role: {k: images[role][k] for k in ("engine_image_id", "reference")}
                                        for role in roles}, "companion image")
    business = files["named-signed-business-consoles.json"]
    check(business["ticket_id"] == 1 and business["native_n8n_reads"] == final["native_n8n_reads"] == 1,
          "business receipt")
    check(ui["captures"] == final["capture_metadata"] == files["named-signed-console-result.json"]["captures"],
          "capture binding")


def screenshots(files, photos, viewer, *, source=SOURCE, pair=("RUN-636A6156A9694FCB", "RUN-B635AD8C9FB0D5F6")):
    for name in ("named-console-capture.json", "named-signed-console-result.json"):
        check(photos[name] == files[name], "crossed screenshots")
    expected = {"gamma-context-1920x1080.png", "gamma-verify-1920x1080.png",
                "temporal-history-1920x1080.png", "gamma-verify-1440x900.png"}
    captures = photos["named-console-capture.json"]["captures"]
    check(len(captures) == 4 and {c["file"] for c in captures} == expected, "desktop views")
    for c in captures:
        name = c["file"]
        raw = photos[name]
        dims = [1440, 900] if "1440x900" in name else [1920, 1080]
        check(raw.startswith(b"\x89PNG\r\n\x1a\n") and digest(raw) == c["sha256"]
              and list(struct.unpack(">II", raw[16:24])) == c["viewport"] == dims
              and c["run_id"] == files["named-signed-cold-functional.json"]["run_id"]
              and c["source_sha"] == source, "native PNG")
        check(viewer.count(base64.b64encode(raw)) == 1, "viewer PNG")
    check(viewer.count(b"data:image/png;base64,") == 4
          and all(v.encode() in viewer for v in pair), "viewer identity")


def compare_producers(root, suite, signed, successor, files):
    old, new = signed[1], successor[1]
    check(old.keys() == new.keys() and len(old) == 24, "producer role set")
    changed = sorted(k for k in old if old[k]["manifest_digest"] != new[k]["manifest_digest"])
    check(len(changed) == 12 and signed[0]["archive_sha256"] != successor[0]["archive_sha256"],
          "distinct signed archives")
    try:
        episode("native", files, successor)
    except ValueError as exc:
        check(str(exc) == "manifest BOM", "unexpected rejection")
    else:
        raise AssertionError("foreign producer accepted")
    ET.SubElement(suite, "testcase", name="reject_successor_bom_for_native_episode")
    report = {"producer": PINS["producer"], "successor": PINS["successor"],
              "native": PINS["native"], "changed_manifest_roles": changed,
              "successor_runtime": "NOT_PROVEN", "l4": "HOLD", "production_authorized": False}
    (root / "d-bom-delta.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")


def sbom(root, key, signed):
    manifest, images, _ = signed
    check(len(images) == 24, "BOM role count")
    with zipfile.ZipFile(root / (str(PINS[key]["artifact"]) + ".zip")) as archive:
        raw = archive.read("proof/sbom/index.json")
        check("sha256:" + digest(raw) == manifest["sbom_index_sha256"], "signed SBOM index")
        index = json.loads(raw)
        check(index["source_sha"] == manifest["source_sha"] and
              index["bom_sha256"] == manifest["bom_sha256"] and
              index["images"].keys() == images.keys() and index["result"] == "PASS" and
              index["production_authorized"] is False, "SBOM scope")
        for role, row in index["images"].items():
            report = archive.read("proof/sbom/" + role + ".spdx.json")
            check("sha256:" + digest(report) == row["report_sha256"] and
                  len(json.loads(report)["packages"]) == row["packages"] and
                  all(row[k] == images[role][k] for k in
                      ("manifest_digest", "config_digest", "engine_image_id", "reference")),
                  "SPDX " + role)
    return {"reports": len(images), "vulnerability_scan": index["vulnerability_scan"],
            "bom_sha256": manifest["bom_sha256"], "source_sha": manifest["source_sha"]}


def cold_only(receipt, inventory, signed, producer="successor"):
    manifest, images, _ = signed
    check(receipt["source_sha"] == manifest["source_sha"] and
          receipt["producer_run"] == PINS[producer]["run"] and
          all(receipt[k] == manifest[k] for k in ("bom_sha256", "archive_sha256")), "cold identity")
    check(receipt["producer_daemon"] == manifest["producer_daemon_id"] and
          receipt["receiver_daemon"] and receipt["receiver_daemon"] != receipt["producer_daemon"],
          "cold daemon")
    check(receipt["classification"] == "V3_FULL_ENTERPRISE_COLD_OCI_READBACK_ONLY" and
          receipt["result"] == "PASS" and receipt["application_containers_started"] == 0 and
          all(receipt[k] is True for k in ("support_verified", "signature_verified", "sbom_verified")) and
          all(receipt[k] is False for k in ("cold_install_qualified", "runtime_qualified",
                                           "production_authorized", "product_build")), "transport only")
    check(receipt["images"] == receipt["restored_manifests"] == len(images) == 24 and
          images.keys() == inventory.keys(), "cold inventory")
    for role, row in inventory.items():
        check(row == {k: images[role][k] for k in ("config_digest", "engine_image_id", "reference")},
              "cold " + role)


def audit_lineage(root, suite, original, successor, latest, files, runtime):
    results = {}
    for key, signed in (("producer", original), ("successor", successor), ("pr1140", latest)):
        results[key] = sbom(root, key, signed)
        ET.SubElement(suite, "testcase", name="signed_sbom_" + key)
    receipt = files["full-receiver-proof/receipt.json"]
    inventory = files["full-receiver-proof/cold-images.json"]
    cold_only(receipt, inventory, successor)
    ET.SubElement(suite, "testcase", name="cold_only_24_images")
    old, new = successor[1], latest[1]
    check(old.keys() == new.keys(), "changed roles")
    changed = sorted(k for k in old if old[k]["manifest_digest"] != new[k]["manifest_digest"])
    mixed = copy.deepcopy(inventory)
    mixed["gamma"]["reference"] = new["gamma"]["reference"]
    for name, row, roles, product, reason in (
        ("wrong_product", receipt, inventory, latest, "cold identity"),
        ("substituted_gamma", receipt, mixed, successor, "cold gamma"),
        ("same_daemon", dict(receipt, receiver_daemon=receipt["producer_daemon"]), inventory,
         successor, "cold daemon"),
        ("runtime_claim", dict(receipt, runtime_qualified=True), inventory, successor, "transport only"),
        ("missing_worker", receipt, {k: v for k, v in inventory.items() if k != "worker"},
         successor, "cold inventory"),
    ):
        try:
            cold_only(row, roles, product)
        except ValueError as exc:
            check(str(exc) == reason, "unexpected rejection " + name)
        else:
            raise AssertionError("accepted " + name)
        ET.SubElement(suite, "testcase", name="reject_cold_" + name)
    report = {"sbom": results, "cold_receiver": PINS["cold"], "readback": receipt,
              "pr1140": PINS["pr1140"], "pr1140_runtime": runtime,
              "changed_roles_since_2c1eccc": changed, "l4": "HOLD", "production_authorized": False}
    (root / "d-lineage.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")


PAIR = ("RUN-21CCEB0A51E95EA3", "RUN-C464880C2E2A9051")
PROFILE_1140 = "sha256:6904acd1ed66a9174ef0f7abf440b51909c634ea2037036a9c75dbefbe621203"


def installed_1140(signed, files, photos, gallery):
    source = PINS["pr1140"]["sha"]
    cold = files["full-receiver-proof/receipt.json"]
    cold_only(cold, files["full-receiver-proof/cold-images.json"], signed, "pr1140")
    rid, daemon = episode("runtime1140", files, signed, source=source,
                          profile_hash=PROFILE_1140, producer="pr1140")
    base = files["named-signed-cold-functional.json"]
    installed = files["named-installed-result.json"]
    check(installed["result"] == "PASS" and installed["browser_qualified"] is False
          and base["application_images_from_signed_archive"] == 10 and base["product_build"] is False
          and len(files["named-base-ready.json"]["services"]) == 9, "runtime scope")
    diag = files["named-failure-diagnostic.json"]
    check(diag["owner_state"] == "exited" and diag["exit_code"] == 0
          and diag["production_authorized"] is False
          and [e["phase"] for e in diag["events"]][-3:] == ["TEMPORAL_READBACK", "VERIFY", "RECONCILE"]
          and "named-current-multiconsole-result.json" not in files, "partial owner scope")
    ui, console = files["named-console-capture.json"], files["named-signed-console-result.json"]
    check((rid, ui["comparison_run_id"]) == PAIR and ui["run_id"] == rid and ui["source_sha"] == source
          and ui["same_origin_write_attempts"] == 0 and ui["named_operator_browser_qualified"] is False
          and ui["phase"] == "FINAL_READBACK" and ui["production_authorized"] is False
          and ui["result"] == console["result"] == "PASS" and console["production_authorized"] is False
          and all(base[k] == console[k] for k in ("producer_run", "receiver_sha", "run_id", "source_sha",
                                                   "bom_sha256", "receiver_daemon")), "browser binding")
    check(ui["temporal_run_id"] == "01a295e7-fd07-7c44-a6ed-981295d0cdc9"
          and ui["temporal_event_projection_sha256"] ==
          "bb1741c6b9824bf7ee2c2f71ceabe0d616ef7151c1bb4ff0e1b678c958e52911"
          and ui["action_receipt_sha256"] ==
          "55d8e8f26a70a9ebd7b1f04370cd811bffa49af510b6f227cd79c3b1b4af9357", "Temporal pins")
    check(console["images"] == ui["signed_console_images"] ==
          {r: {k: signed[1][r][k] for k in ("engine_image_id", "reference")}
           for r in ("enterprise-browser", "temporal-ui")}
          and ui["browser_id"] == signed[1]["enterprise-browser"]["engine_image_id"]
          and ui["temporal_ui"] == signed[1]["temporal-ui"]["reference"], "desktop images")
    check(ui["captures"] == console["captures"] and
          all(ui["console_results"][x]["result"] == "PASS" for x in ("gamma", "temporal")), "capture status")
    screenshots(files, photos, gallery["GAMMA-1140.html"], source=source, pair=PAIR)
    check(all(gallery[c["file"]] == photos[c["file"]] for c in ui["captures"]), "exported originals")
    return {"run_id": rid, "comparison_run_id": PAIR[1], "receiver_daemon": daemon,
            "profile": PROFILE_1140, "source_sha": source, "receiver": PINS["runtime1140"],
            "captures": PINS["photos1140"], "presentation": PINS["gallery1140"],
            "installed_lab": "RECOVERED", "job": "FAIL_GRAFANA_HISTORY_RANGE", "learn_qualified": False,
            "runtime_replayed_by_D": False, "production_authorized": False, "l4": "HOLD"}


def audit_1140(root, suite, signed, files, photos, gallery):
    def passed(name):
        ET.SubElement(suite, "testcase", name="pr1140_" + name)

    result = installed_1140(signed, files, photos, gallery)
    passed("installed_two_consoles_and_originals")
    # Manual transcription from the native Verify PNG, never from gallery captions.
    image = "gamma-verify-1920x1080.png"
    check(digest(photos[image]) == "a9356228bfcc73daf95a7ed0afd6826b462d76ad3e4aa83da73e25675b7852c9",
          "Verify transcription source")
    before, during, after = 10507, 120890, 10548
    check(during >= 2 * before and 2 * after <= 3 * before and after < during, "recovery tolerance")
    result["measured_http_us"] = dict(source=image, transcription=True, baseline=before,
                                      incident=during, recovery=after, reduction=during-after,
                                      reduction_pct=round(100*(during-after)/during, 2),
                                      causality_established=False)
    passed("recompute_latency")
    base = "named-signed-cold-functional.json"
    ui = "named-console-capture.json"
    for label, index, filename, field, value, reason in (
        ("wrong_receiver", 0, base, "receiver_sha", PINS["gallery1140"]["sha"], "receiver"),
        ("wrong_daemon", 0, base, "receiver_daemon", "foreign", "receiver"),
        ("missing_worker", 0, "named-base-ready.json", "services",
         [r for r in files["named-base-ready.json"]["services"] if r != "worker"], "base"),
        ("learn_claim", 0, "named-installed-result.json", "learn_qualified", True, "functional"),
        ("wrong_comparison", 0, ui, "comparison_run_id", PAIR[0], "browser binding"),
        ("browser_write", 0, ui, "same_origin_write_attempts", 1, "browser binding"),
        ("wrong_action", 0, ui, "action_receipt_sha256", "0"*64, "Temporal pins"),
        ("mixed_shot", 1, image, None, photos["gamma-context-1920x1080.png"], "native PNG"),
        ("gallery_swap", 2, image, None, b"other", "exported originals"),
        ("false_final", 0, "named-current-multiconsole-result.json", None, {}, "partial owner scope"),
    ):
        args = copy.deepcopy([files, photos, gallery])
        if field is None:
            args[index][filename] = value
        else:
            args[index][filename][field] = value
        try:
            installed_1140(signed, *args)
        except ValueError as exc:
            check(str(exc) == reason, "unexpected rejection " + label)
        else:
            raise AssertionError("accepted " + label)
        passed("reject_" + label)

    # These are source tests on synthetic data. They cannot establish a live LLM verdict.
    with zipfile.ZipFile(root / (str(PINS["pr1140"]["artifact"]) + ".zip")) as archive:
        raw = archive.read("bundle/named-e17-context-report.json")
    check("sha256:" + digest(raw) == files["named-receiver-profile/receipt.json"]["target_context_sha256"],
          "target context")
    vertical = Path(__file__).resolve().parents[1] / "vertical"
    for name in ("analyst_critic.py", "evidence_retrieval.py", "rca_preview.py"):
        check(digest((vertical / name).read_bytes()) == json.loads(raw)["files"]["vertical/" + name],
              "source mismatch " + name)
    sys.path.insert(0, str(vertical))
    from analyst_critic import analyze, critique
    from rca_preview import preview
    ctx = dict(evidence=[], classification="SYNTHETIC_LAB_CONTEXT", production_authorized=False)
    empty = analyze(ctx)
    fake = dict(empty, hypothesis="INCIDENT_OBSERVED", evidence_ids=["EVD-FFFFFFFFFFFFFFFF"])
    denied = critique(fake, ctx)
    check(empty["hypothesis"] == empty["root_cause"] == "UNKNOWN" and not denied["evidence_supported"]
          and denied["operational_decision"] == "DENY" and denied["causality_established"] is False,
          "unsupported citation")
    passed("source_reject_uncited_diagnosis")
    obs = dict(metric="latency_ms", phase="incident", synthetic=True, value=120.890,
               evidence_id="EVD-AAAAAAAAAAAAAAAA")
    missing = preview([obs])
    check(missing["hypothesis"] == "UNKNOWN" and missing["operational_decision"] == "DENY"
          and missing["preview"] is None, "missing baseline")
    passed("source_abstain_without_baseline")
    return result


def verify(root):
    suite = ET.Element("testsuite", name="D845_E17")
    rows = {k: read(root, k) for k in PINS}
    signed = authenticate(rows.pop("producer"))
    ET.SubElement(suite, "testcase", name="manifest_signature_and_bom")
    campaign(rows.pop("campaign"))
    ET.SubElement(suite, "testcase", name="incomplete_nas_vcenter_kept_on_hold")
    successor = authenticate(rows.pop("successor"), PINS["successor"]["sha"])
    latest = authenticate(rows.pop("pr1140"), PINS["pr1140"]["sha"])
    runtime = audit_1140(root, suite, latest, rows.pop("runtime1140"),
                         rows.pop("photos1140"), rows.pop("gallery1140"))
    audit_lineage(root, suite, signed, successor, latest, rows.pop("cold"), runtime)
    compare_producers(root, suite, signed, successor, rows["native"])
    photos, viewer = rows.pop("captures"), rows.pop("viewer")
    screenshots(rows["native"], photos, viewer)
    ET.SubElement(suite, "testcase", name="native_originals_and_viewer")
    altered = dict(photos, **{"gamma-context-1920x1080.png": photos["gamma-context-1920x1080.png"][:-1]})
    try:
        screenshots(rows["native"], altered, viewer)
    except ValueError as exc:
        check(str(exc) == "native PNG", "unexpected rejection")
    else:
        raise AssertionError("truncated capture accepted")
    ET.SubElement(suite, "testcase", name="reject_truncated_native_png")
    seen = {"runtime1140": (runtime["run_id"], runtime["receiver_daemon"])}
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
    final = "named-current-multiconsole-result.json"
    cap = "named-console-capture.json"
    biz = "named-signed-business-consoles.json"
    reject("native", [final, "learn_qualified"], True, "console scope")
    reject("native", [final, "production_authorized"], True, "console binding")
    reject("native", [cap, "comparison_run_id"], seen["payment"][0], "native pair")
    reject("native", [cap, "same_origin_write_attempts"], 1, "native browser")
    reject("native", [biz, "receiver_daemon"], seen["desktop"][1], "console binding")
    reject("native", [biz, "native_n8n_reads"], 2, "business receipt")
    reject("native", [biz, "ticket_id"], None, "business receipt")
    reject("native", ["named-signed-console-result.json", "images", "enterprise-browser", "reference"],
           successor[1]["enterprise-browser"]["reference"], "companion image")
    reject("native", ["named-signed-observability-result.json", "run_id"], seen["payment"][0], "console binding")
    suite.set("tests", str(len(suite)))
    suite.set("failures", "0")
    ET.ElementTree(suite).write(root / "d-e17.xml", encoding="utf-8", xml_declaration=True)
    print(json.dumps({"tests": len(suite), "independent_episodes": seen, "l4": "HOLD",
                      "production_authorized": False, "runtime_replayed_by_audit": False}))


if __name__ == "__main__":
    directory = Path(sys.argv[1])
    if sys.argv[2:] == ["--check-jobs"]:
        jobs = {}
        for key, conclusion in (("pr1140", "success"), ("runtime1140", "failure"), ("gallery1140", "success")):
            pin = PINS[key]
            row = json.loads((directory / f'{pin["job"]}.json').read_text())
            check(row["id"] == pin["job"] and row["run_id"] == pin["run"] and
                  row["head_sha"] == pin["sha"] and row["conclusion"] == conclusion and
                  row["started_at"].endswith("Z") and row["completed_at"].endswith("Z")
                  and row["started_at"] <= row["completed_at"], "Actions provenance " + key)
            jobs[key] = row
        (directory / "d-jobs.json").write_text(json.dumps(jobs, indent=2, sort_keys=True) + "\n")
    else:
        check(len(sys.argv) == 2, "unexpected arguments")
        verify(directory)
