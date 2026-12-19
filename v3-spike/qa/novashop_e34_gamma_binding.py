"""Fail-closed binding of a GAMMA screenshot to the original NovaShop E34 run.

This audits historical artifacts only; it cannot attest live execution or causality.
No Docker, network, or incident injection is performed.
"""
import argparse
import hashlib
import io
import json
from pathlib import Path
import zipfile

ARCHIVE_SHA256 = "425103025ed30f3b69e54e06f3f02ff0e43706ce331534e50bafc62a73a1de8f"
E34_JSON_SHA256 = "e4f64b4e6d47b370e27733f961584d2b879d7164111cc868bc5d2cf180e00b92"
RUN_ID = "RUN-4D25F55E0F06F27E"
INCIDENT_ID = "INC-CI-INGEST-4f370104d52a08875220ca7cfa1cb3b4"
ADMISSION_ID = "LAB-c0c2efccb22645889613734322e421c4"
SOURCE_SHA = "c560e1410f466e4c17df62dd28693c5d0cea7c6b"
ACTION_RUN = 50042682782
ACTION_ARTIFACT = 17110502223


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def original_receipt(archive):
    raw = Path(archive).read_bytes()
    require(sha256(raw) == ARCHIVE_SHA256, "original E34 ZIP digest mismatch")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        names = z.namelist()
        require(names.count("e34.json") == 1, "missing or ambiguous E34 receipt")
        require(all(not n.startswith("/") and ".." not in Path(n).parts for n in names),
                "unsafe archive entry")
        require(z.getinfo("e34.json").file_size == 62606, "unexpected E34 receipt size")
        body = z.read("e34.json")
    require(sha256(body) == E34_JSON_SHA256, "E34 JSON digest mismatch")
    d = json.loads(body)
    v, a, t = d["private_verify"], d["admission"]["record"], d["temporal_history"]
    b = a["binding"]
    require(d["classification"] == "NOVASHOP_E34_PHYSICAL_WORKER_LAB"
            and d["result"] == "PASS" and d["source_sha"] == SOURCE_SHA
            and d["production_authorized"] is False
            and d["learn_eligible"] is False
            and d["aiops_worker_executed"] is True
            and d["private_verify_attested"] is True
            and d["aiops_verify_attested"] is False, "E34 scope mismatch")
    require(v["causality_established"] is False and v["learn_eligible"] is False
            and v["production_authorized"] is False and v["status"] == "RECOVERED"
            and v["operational_decision"] == "DENY", "private Verify scope changed")
    require(v["run_id"] == b["run_id"] == b["workflow_id"] == t["workflow_id"] == RUN_ID
            and v["incident_id"] == b["incident_id"] == INCIDENT_ID
            and v["admission_id"] == a["admission_id"] == ADMISSION_ID,
            "original receipt identity mismatch")
    require(t["activity_attempt"] == t["maximum_attempts"] == 1
            and d["observation"]["s3"]["scenario_id"] == "NOVASHOP_S3_DOWN"
            and set(v["checks"]) == {"catalog_available", "order_replayed", "s3_available",
                                     "three_media_intact", "witness_intact"}
            and all(value is True for value in v["checks"].values()), "original Verify mismatch")
    return body


def manifest(archive, screenshot, *, claimed_run, viewport, browser_receipt):
    require(claimed_run == RUN_ID, "GAMMA screenshot run ID does not match E34")
    require(viewport in ("1920x1080", "1440x900"), "unqualified viewport")
    original_receipt(archive)
    png = Path(screenshot).read_bytes()
    require(png.startswith(b"\x89PNG\r\n\x1a\n") and len(png) > 24, "not a PNG")
    width = int.from_bytes(png[16:20], "big")
    height = int.from_bytes(png[20:24], "big")
    expected = tuple(map(int, viewport.split("x")))
    require((width, height) == expected, "PNG viewport does not match")
    # A caller-supplied run ID is not proof that the PNG depicts that run.
    # Require a separate browser-capture receipt bound to these exact bytes.
    capture_raw = Path(browser_receipt).read_bytes()
    capture = json.loads(capture_raw)
    require(capture.get("capture_method") == "PLAYWRIGHT_GAMMA_E34_HISTORICAL_REPLAY",
            "missing qualified browser capture method")
    require(capture.get("run_id") == RUN_ID, "browser captured another run")
    require(capture.get("original_archive_sha256") == ARCHIVE_SHA256,
            "browser capture used another source archive")
    require(capture.get("e34_json_sha256") == E34_JSON_SHA256,
            "browser capture used another JSON receipt")
    require(capture.get("screenshot_sha256") == sha256(png),
            "browser screenshot digest mismatch")
    require(capture.get("viewport") == [width, height], "browser viewport mismatch")
    require(capture.get("gamma_run_visible") is True,
            "browser did not attest visible run identity")
    require(capture.get("live_service_readback") is False,
            "historical replay cannot claim live readback")
    require(capture.get("production_authorized") is False,
            "unexpected browser production claim")
    return {
        "classification": "GAMMA_E34_HISTORICAL_SCREENSHOT_BINDING",
        "result": "EVIDENCE_BOUND_NOT_CAUSALITY_ATTESTED",
        "source_sha": SOURCE_SHA,
        "run_id": RUN_ID,
        "incident_id": INCIDENT_ID,
        "admission_id": ADMISSION_ID,
        "github_actions_run": ACTION_RUN,
        "github_artifact_id": ACTION_ARTIFACT,
        "original_archive_sha256": ARCHIVE_SHA256,
        "screenshot_sha256": sha256(png),
        "browser_capture_receipt_sha256": sha256(capture_raw),
        "e34_json_sha256": E34_JSON_SHA256,
        "viewport": [width, height],
        "screenshot_provenance": "BROWSER_RECEIPT_CLAIM_BOUND_NOT_INDEPENDENTLY_ATTESTED",
        "same_run_live_attested": False,
        "causality_established": False,
        "playable_verified": False,
        "production_authorized": False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("original_zip", type=Path)
    parser.add_argument("gamma_png", type=Path)
    parser.add_argument("output_json", type=Path)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--viewport", required=True)
    parser.add_argument("--browser-receipt", type=Path, required=True)
    args = parser.parse_args()
    result = manifest(args.original_zip, args.gamma_png,
                      claimed_run=args.run_id, viewport=args.viewport,
                      browser_receipt=args.browser_receipt)
    args.output_json.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    main()
