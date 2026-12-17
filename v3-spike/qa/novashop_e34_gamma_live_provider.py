"""Private E34 live Core/Evidence readback provider for disposable CI LAB.

The report is supplied by the owning in-memory recipe, never read from an archive.
Each HTTP invocation rechecks the committed publisher against Core and Evidence.
"""
from copy import deepcopy
import os

from novashop_s3_admission import require
from novashop_s3_evidence import EvidencePublisher


def live_readback(publisher, report):
    require(os.getenv("GITHUB_ACTIONS") == "true"
            and os.getenv("RUNNER_ENVIRONMENT") == "github-hosted"
            and os.getenv("GITHUB_REPOSITORY") == "alimtalbi-ata/aiops"
            and type(publisher) is EvidencePublisher
            and type(report) is dict)
    require(report.get("classification") == "E34_INDEPENDENT_SAMPLE_LAB"
            and report.get("result") == "PASS"
            and report.get("production_authorized") is False
            and report.get("operational_decision") == "DENY")
    original = deepcopy(report)
    require(isinstance(original.get("source_sha"), str) and len(original["source_sha"]) == 40)
    require(original.get("action_owner") == "LAB_TEST_CLEANUP")
    snapshot = publisher.read_exact()
    require(original.get("snapshot") == snapshot)
    rid = snapshot["run"]["run_id"]

    def read(run_id):
        require(run_id == rid)
        current = publisher.read_exact()
        require(current == snapshot and original["snapshot"] == current)
        return deepcopy(original)

    return read
