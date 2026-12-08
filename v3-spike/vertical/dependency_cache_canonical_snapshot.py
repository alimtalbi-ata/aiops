"""Private, read-only-on-reopen handoff of the existing guarded cache review."""
import json
import os
from pathlib import Path
import stat

from dependency_component_archive import digest, require
from worker.v3_autonomous_contract import match

FILENAME = "canonical-plan-private.json"
SCOPE = "E32_CACHE_ORIGINAL_REVIEW_PRIVATE_ONLY"
IDENTITY = ("run_id", "incident_id", "review_id", "target_id")
LIMIT = 64 * 1024


def private_path(path):
    path = Path(path)
    parent = path.parent
    require(path.is_absolute() and path.name == FILENAME and parent.resolve() == parent,
            "private canonical snapshot path required")
    info = parent.stat()
    require(stat.S_ISDIR(info.st_mode) and info.st_uid == os.getuid()
            and stat.S_IMODE(info.st_mode) == 0o700, "private canonical snapshot directory required")
    return path


def validate(prepared, review):
    require(type(prepared) is dict and type(review) is dict
            and prepared.get("classification") == "E32_PRIVATE_ADMISSION_INPUT_ONLY"
            and all(obj.get(k) is False for obj in (prepared, review)
                    for k in ("action_authorized", "production_authorized"))
            and all(obj.get("operational_decision") == "DENY" for obj in (prepared, review))
            and type(prepared.get("max_attempts")) is int and prepared["max_attempts"] == 0
            and type(prepared.get("deadline_monotonic_ns")) is int
            and prepared["deadline_monotonic_ns"] > 0
            and review.get("receipt_persisted") is True
            and review.get("review_id") == prepared.get("review_id")
            and review.get("receipt_sha256") == prepared.get("receipt_sha256"),
            "foreign canonical snapshot review")
    for key, pattern in zip(IDENTITY, (r"RUN-[A-F0-9]{16}", r"INC-CI-INGEST-[a-f0-9]{32}",
                                       r"PAI-[a-f0-9]{32}", r"[a-f0-9]{32}")):
        require(match(prepared.get(key), pattern), "invalid private canonical identity")
    binding = review.get("binding")
    assessment = review.get("assessment")
    require(type(binding) is dict and type(assessment) is dict
            and assessment.get("incident_type") == "CACHE_CONNECTION_FAILURE"
            and assessment.get("resource") == "NODE-CI-ENT-CACHE-PAY"
            and all(binding.get(k) == prepared.get(k) for k in
                    ("run_id", "incident_id", "target_id", "observation_sha256", "binding_sha256"))
            and match(prepared.get("receipt_sha256"), r"[a-f0-9]{64}")
            and match(prepared.get("observation_sha256"), r"[a-f0-9]{64}")
            and digest({k:v for k,v in binding.items() if k != "binding_sha256"}) == binding["binding_sha256"]
            and digest({k:v for k,v in assessment.items() if k != "review_sha256"})
                == assessment.get("review_sha256") == binding.get("review_sha256"),
            "canonical snapshot review and plan diverge")


def seal(path, prepared, review, source_sha):
    path = private_path(path)
    require(match(source_sha, r"[a-f0-9]{40}"), "invalid canonical source")
    validate(prepared, review)
    body = {"classification": SCOPE, "source_sha": source_sha, "prepared": prepared,
            "review": review, "plan_sha256": digest(prepared)}
    raw = json.dumps({**body,"snapshot_sha256":digest(body)},sort_keys=True,allow_nan=False).encode()
    require(0 < len(raw) <= LIMIT, "canonical snapshot exceeds bound")
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "wb") as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())


def open_for_join(path, joined, source_sha):
    path = private_path(path)
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(stream.fileno())
        require(stat.S_ISREG(info.st_mode) and info.st_uid == os.getuid()
                and stat.S_IMODE(info.st_mode) == 0o600 and 0 < info.st_size <= LIMIT,
                "invalid private canonical snapshot file")
        raw = stream.read(LIMIT+1)
    require(len(raw) == info.st_size, "canonical snapshot changed while opening")
    def unique(rows):
        result = {}
        for k,v in rows:
            require(k not in result, "duplicate canonical snapshot key")
            result[k] = v
        return result
    doc = json.loads(raw,object_pairs_hook=unique)
    require(type(doc) is dict and set(doc) ==
            {"classification","source_sha","prepared","review","plan_sha256","snapshot_sha256"}
            and doc["classification"] == SCOPE
            and digest({k:v for k,v in doc.items() if k != "snapshot_sha256"}) == doc["snapshot_sha256"]
            and match(source_sha, r"[a-f0-9]{40}")
            and type(joined) is dict and doc["source_sha"] == joined.get("source_sha") == source_sha
            and digest(doc["prepared"]) == doc["plan_sha256"] == joined.get("plan_sha256"),
            "private snapshot does not match joined receipt")
    validate(doc["prepared"], doc["review"])
    require(all(doc["prepared"][k] == joined.get(k) for k in IDENTITY),
            "foreign Run or target in private canonical snapshot")
    return doc["prepared"], doc["review"]
