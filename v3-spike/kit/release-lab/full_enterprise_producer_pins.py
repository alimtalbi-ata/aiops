"""Offline gate for the retargeted E32 LAB receiver. No network or extraction."""
import hashlib
import json
import os
import re
import stat
import sys
from datetime import datetime, timezone
from pathlib import Path

REPOSITORY = "alimtalbi-ata/aiops"
REPOSITORY_ID = 1424325332
WORKFLOW = ".github/workflows/v3-full-enterprise-release.yml"
BRANCH = "archive/v3-n8n-gamma-relay-prep-20261208"
NAMED_SOURCE = "ab91c2c9e84a390145c46cb45c00e7cd3ccccb3f"
NAMED_RUN = 48478999083
NAMED_PRODUCER = "archive/v3-e17-named-signed-product-read-20261210"
NAMED_RECEIVER = "archive/v3-e17-named-browser-read-20261210"
NAMES = ("v3-full-enterprise-release-signed-producer",
         "v3-full-enterprise-release-oci-content")
TUPLE = ("source_sha", "producer_checkout_sha", "public_der_sha256",
         "producer_daemon_id", "bom_sha256", "content_tar_sha256", "producer_run")
GAMMA_STATUS_SOURCE = "589ca7522130dcc235e81e2183a32e5b4c72594a"
GAMMA_STATUS_PRODUCER = "archive/v3-oci-named-gamma-status-producer-20261211"
ARTIFACT_FIELDS = ("id", "size_in_bytes", "digest", "expires_at")
RETAINED_NAMED_PINS_SHA256 = "403a125de21393dec641418d080300f3bb486a9a4b2f60915b167d81209d3066"


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def no_duplicates(pairs):
    out = {}
    for key, value in pairs:
        require(key not in out, "duplicate JSON key")
        out[key] = value
    return out


def read_json(path):
    with path.open("rb") as stream:
        raw = stream.read(1024 * 1024 + 1)
    require(len(raw) <= 1024 * 1024, "metadata too large")
    return json.loads(raw, object_pairs_hook=no_duplicates)


def positive(value):
    return type(value) is int and 0 < value < 10**16


def matches(pattern, value):
    return type(value) is str and re.fullmatch(pattern, value) is not None


def expiry(value):
    require(matches(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z", value),
            "expiry format")
    return datetime.fromisoformat(value[:-1] + "+00:00")


def check_zip(path, record):
    # No symlink, pipe or variable output path; runner directory is private.
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        before = os.fstat(stream.fileno())
        require(stat.S_ISREG(before.st_mode) and before.st_size == record["size_in_bytes"],
                "ZIP type or size")
        count = 0
        digest = hashlib.sha256()
        while block := stream.read(1024 * 1024):
            count += len(block)
            require(count <= record["size_in_bytes"], "ZIP grew during verification")
            digest.update(block)
        require(count == record["size_in_bytes"]
                and record["digest"] == "sha256:" + digest.hexdigest(), "ZIP digest")


def verify(pins, run, listing, *, zip_dir=None, now=None, named_e17=False,
           retained=False):
    require(type(named_e17) is bool and type(retained) is bool, "explicit profile")
    if retained:
        require(named_e17 and zip_dir is not None, "retained mode requires named E17 and both ZIPs")
        canonical = json.dumps(pins, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
        require(hashlib.sha256(canonical.encode()).hexdigest() == RETAINED_NAMED_PINS_SHA256,
                "retained mode requires reviewed pins")
    expected_source, expected_run, expected_branch = (
        (NAMED_SOURCE,NAMED_RUN,NAMED_PRODUCER) if named_e17 else
        ("b812ad4b412b55571aadc262c4fdd3e6d490e252",48168782921,BRANCH))
    return _verify_for_exact_producer(pins, run, listing,
        (expected_source, expected_run, expected_branch), zip_dir=zip_dir, now=now, retained=retained)


def verify_qualified_gamma_oci(pins, run, listing, *, zip_dir=None, now=None):
    """Exact online LAB transport profile for the qualified GAMMA UX producer."""
    if pins.get("source_sha") == "7001b19b20faf8d466a1f1eeb09244a623874723":
        reviewed = read_json(Path(__file__).resolve().parents[3] / ".github/lab-pins/full-enterprise-7001b19.json")
        require(pins == reviewed, "Verify regression OCI pins mismatch")
        return _verify_for_exact_producer(pins, run, listing,
            ("7001b19b20faf8d466a1f1eeb09244a623874723", 50532633100,
             "fix/enterprise-verify-regression-20261219"), zip_dir=zip_dir, now=now)
    reviewed = read_json(Path(__file__).resolve().parents[3] / ".github/lab-pins/full-enterprise-19b752ae.json")
    require(pins == reviewed, "qualified GAMMA OCI pins mismatch")
    return _verify_for_exact_producer(pins, run, listing,
        ("19b752ae6429ca9b847b78ce6b30865d3e87e235", 50346794493,
         "v3-spike/po-enterprise-convergence-20261211"),
        zip_dir=zip_dir, now=now)


def verify_keep_producer(pins, run, listing, *, zip_dir=None, now=None):
    """Exact Keep LAB candidate; no historical runtime verdict is inherited."""
    return _verify_for_exact_producer(pins, run, listing,
        ("cb7262abf9ae0e5eeeb2a723eb91507dfd2f6ee3", 51362614485,
         "lab/keep-gamma-oci-convergence-20261223"), zip_dir=zip_dir, now=now)


def verify_expanded_keep_producer(pins, run, listing, *, reviewed_source, reviewed_run, reviewed_branch="lab/keep-gamma-oci-convergence-20261223", zip_dir=None, now=None):
    """Explicit independently reviewed identity; never infer it from the supplied pins."""
    require(matches(r"[a-f0-9]{40}", reviewed_source) and positive(reviewed_run),
            "reviewed Keep producer identity required")
    require(reviewed_source != "cb7262abf9ae0e5eeeb2a723eb91507dfd2f6ee3"
            and reviewed_run != 51362614485, "historical Keep producer forbidden")
    require(reviewed_branch in ("lab/keep-gamma-oci-convergence-20261223",
                                "integration/v3-enterprise-keep-learn-20261223"),
            "unreviewed Keep producer branch")
    if reviewed_branch == "integration/v3-enterprise-keep-learn-20261223":
        require(reviewed_source != "20c2b526ed80b3a1b4c021e9b311b355f913dc30"
                and reviewed_run != 51385399652, "historical expanded Keep producer forbidden")
    return _verify_for_exact_producer(pins, run, listing,
        (reviewed_source, reviewed_run, reviewed_branch),
        zip_dir=zip_dir, now=now,
        expected_event=("workflow_dispatch" if (reviewed_source, reviewed_run, reviewed_branch) in (
                        ("742b4a6b16f1b7cdc6b20917cc6c34f11d4664f1", 51978332106,
                         "integration/v3-enterprise-keep-learn-20261223"),
                        ("cb1ebed26e4a5cba350c1a102d45040a2d13a3ab", 51991661562,
                         "integration/v3-enterprise-keep-learn-20261223"),
                        ("8cf7b057b2d80b577f6d20d999177e0dd37bbe5f", 51987699404,
                         "integration/v3-enterprise-keep-learn-20261223")) else "push"))


def verify_gamma_status_producer(pins, run, listing, *, reviewed_run, zip_dir=None, now=None):
    """New transport profile; independent of all historical retained modes."""
    require(positive(reviewed_run), "reviewed producer run required")
    return _verify_for_exact_producer(pins, run, listing,
        (GAMMA_STATUS_SOURCE, reviewed_run, GAMMA_STATUS_PRODUCER), zip_dir=zip_dir, now=now)


def _verify_for_exact_producer(pins, run, listing, identity, *, zip_dir=None, now=None, retained=False, expected_event="push"):
    expected_source, expected_run, expected_branch = identity
    now = datetime.now(timezone.utc) if now is None else now
    require(type(pins) is dict and set(pins) == {*TUPLE, "artifacts"}, "pin fields")
    sid = pins["source_sha"]
    rid = pins["producer_run"]
    require(matches(r"[a-f0-9]{40}", sid) and pins["producer_checkout_sha"] == sid
            and sid == expected_source
            and rid == expected_run, "checkout or run pin")
    require(all(matches(r"sha256:[a-f0-9]{64}", pins[k]) for k in
                ("public_der_sha256", "bom_sha256", "content_tar_sha256")), "inner digests")
    require(matches(r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}", pins["producer_daemon_id"]),
            "producer daemon pin")
    expected = pins["artifacts"]
    require(type(expected) is dict and set(expected) == set(NAMES), "artifact pin names")
    for record in expected.values():
        require(type(record) is dict and set(record) == set(ARTIFACT_FIELDS)
                and positive(record["id"]) and positive(record["size_in_bytes"])
                and matches(r"sha256:[a-f0-9]{64}", record["digest"])
                and (expiry(record["expires_at"]) > now or retained),
                "artifact pin invalid or expired")
    require(len({expected[n]["id"] for n in NAMES}) == 2, "artifact IDs must be different")
    require(pins["content_tar_sha256"] != expected[NAMES[1]]["digest"], "TAR digest is not ZIP digest")

    require(positive(run["id"]) and run["id"] == rid and run["head_sha"] == sid
            and run["head_branch"] == expected_branch and run["path"] == WORKFLOW
            and run["event"] == expected_event and run.get("run_attempt") == 1 and run["status"] == "completed"
            and run["conclusion"] == "success", "foreign or unsuccessful producer run")
    for name in ("repository", "head_repository"):
        repo = run[name]
        require(repo["id"] == REPOSITORY_ID and repo["full_name"] == REPOSITORY,
                "foreign producer repository")
    rows = listing["artifacts"]
    require(listing["total_count"] == 2 and type(rows) is list and len(rows) == 2
            and {r["name"] for r in rows} == set(NAMES), "missing or extra artifact")
    for row in rows:
        wanted = expected[row["name"]]
        require(row["expired"] is False
                and all(type(row.get(k)) is type(wanted[k]) and row[k] == wanted[k]
                        for k in ARTIFACT_FIELDS), "artifact metadata changed")
        parent = row["workflow_run"]
        require(parent["id"] == rid and parent["repository_id"] == REPOSITORY_ID
                and parent["head_repository_id"] == REPOSITORY_ID
                and parent["head_branch"] == expected_branch and parent["head_sha"] == sid,
                "foreign artifact origin")
    if zip_dir is not None:
        for name in NAMES:
            check_zip(zip_dir / (name + ".zip"), expected[name])
    result = {"scope": "LAB", "production_authorized": False, "signature_verified": False,
            "stage": "ZIP_BYTES_VERIFIED" if zip_dir is not None else "METADATA_VERIFIED_ONLY",
            "cold_receiver_tuple": [pins[key] for key in TUPLE],
            "artifact_ids": {n: expected[n]["id"] for n in NAMES}}
    if retained:
        result["retained_originals"] = True
    return result


def main():
    args=sys.argv[1:]
    retained = bool(args and args[-1] == "--retained")
    if retained:
        args = args[:-1]
    named_e17=bool(args and args[-1]=="--named-e17")
    if named_e17: args=args[:-1]
    if len(args) not in (3,4):
        raise SystemExit("usage: full_enterprise_producer_pins.py PINS RUN ARTIFACTS [ZIP_DIR] [--named-e17 [--retained]]")
    try:
        values = [read_json(Path(path)) for path in args[:3]]
        result = verify(*values,zip_dir=Path(args[3]) if len(args)==4 else None, named_e17=named_e17, retained=retained)
    except (OSError, ValueError, TypeError, KeyError):
        # Keep raw JSON, paths and external exception content out of the workflow log.
        raise SystemExit("FULL_ENTERPRISE_PRODUCER_PINS_REJECTED") from None
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
