"""Identity-only check on the trusted receiver host; no Docker access in Core."""
from dataclasses import dataclass
import re

from e32_cache_receiver_overlay import ROLES

_ID = r"[a-f0-9]{64}"
_DIGEST = "sha256:" + _ID
_UUID = r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}"
_PROJECT = "v3-e32-signed-action"
_STARTED = r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,9})?Z"


def _match(value, rule):
    return type(value) is str and re.fullmatch(rule, value) is not None


def _require(condition):
    if not condition:
        raise ValueError("unverified E32 receiver runtime identity")


@dataclass(frozen=True)
class _RuntimeIdentity:
    daemon_id: str
    source_sha: str
    producer_run: int
    bom_sha256: str
    containers: tuple

    def __post_init__(self):
        _require(_match(self.daemon_id, _UUID) and _match(self.source_sha, r"[a-f0-9]{40}")
                 and type(self.producer_run) is int and self.producer_run > 0
                 and _match(self.bom_sha256, _DIGEST)
                 and type(self.containers) is tuple and len(self.containers) == len(ROLES))
        for role, row in zip(ROLES, self.containers):
            _require(type(row) is tuple and len(row) == 4 and row[0] == role
                     and _match(row[1], _ID) and _match(row[2], _DIGEST)
                     and _match(row[3], _STARTED) and not row[3].startswith("0001-"))
        _require(len({row[1] for row in self.containers}) == len(ROLES))


def runtime_identity(*, cold, sealed_images, live, daemon_id, source_sha, producer_run, profile="legacy17"):
    """cold and sealed_images are verified earlier by the signed receiver.

    live maps the exact Compose role to Docker inspect on the private daemon.
    Use the same observation procedure before and after the private read.
    The immutable result excludes credentials, environment and mount paths.
    It is not a substitute for the trusted receiver sourcing these observations.
    """
    classification = {
        "legacy17": "V3_ENTERPRISE_CONSOLE_COLD_RECEIVER",
        "full24": "V3_FULL_ENTERPRISE_COLD_OCI_READBACK_ONLY",
    }.get(profile)
    _require(classification is not None)
    _require(_match(daemon_id, _UUID) and _match(source_sha, r"[a-f0-9]{40}")
             and type(producer_run) is int and producer_run > 0
             and cold["classification"] == classification
             and cold["result"] == "PASS"
             and cold["production_authorized"] is False
             and cold["receiver_daemon"] == daemon_id
             and cold["source_sha"] == source_sha
             and cold["producer_run"] == producer_run
             and _match(cold["bom_sha256"], _DIGEST)
             and type(live) is dict and set(live) == set(ROLES))
    rows = []
    for role in ROLES:
        row = live[role]
        labels, state = row["Config"]["Labels"], row["State"]
        identifier, image_id = row["Id"], row["Image"]
        _require(_match(identifier, _ID)
                 and _match(image_id, _DIGEST)
                 and image_id == sealed_images[role]["engine_image_id"]
                 and labels["com.docker.compose.project"] == _PROJECT
                 and labels["com.docker.compose.service"] == role
                 and state["Running"] is True
                 and _match(state["StartedAt"], _STARTED)
                 and not state["StartedAt"].startswith("0001-"))
        rows.append((role, identifier, image_id, state["StartedAt"]))
    return _RuntimeIdentity(daemon_id, source_sha, producer_run, cold["bom_sha256"], tuple(rows))


def require_same_runtime(before, after):
    """Compare two native observations; refuse restarts and replacements."""
    _require(type(before) is _RuntimeIdentity and type(after) is _RuntimeIdentity and before == after)
