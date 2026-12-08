"""Dedicated E32 reconciliation job inside an authenticated disposable LAB.

Only the trusted receiver may invoke this entrypoint with its current private
job receipts and independently pinned installation/run/execution context.
It is not a public endpoint, an archive importer or an action owner.
"""
import json
import os
from pathlib import Path
import sys

from dependency_cache_native_snapshot import reconcile_completed_cache
from dependency_component_archive import require
from worker.v3_autonomous_contract import match

_UUID = r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}"
_OWNER_DIRECTORY = Path("/state/e32-lab/e32-verify-service/1-CACHE_CONNECTION_FAILURE")
_LIMIT = 524288
_FORBIDDEN = (
    "ADMIN_TOKEN", "V3_E32_CACHE_ISSUER_TOKEN", "V3_E32_CACHE_CONSUMER_TOKEN",
    "V3_E32_CACHE_OWNER_READER_TOKEN", "V3_DEPENDENCY_ACTIVITY_TOKEN",
    "V3_DEPENDENCY_READBACK_TOKEN", "V3_DEPENDENCY_POLICY_READBACK_TOKEN",
    "E32_OWNER_INTERNAL_LAB", "AIOPS_V3_E32_CACHE_POLICY_OWNER",
    "AIOPS_V3_E32_CACHE_POLICY_DRIVER",
)


def _unique(rows):
    out = {}
    for key, value in rows:
        require(key not in out, "duplicate private job key")
        out[key] = value
    return out


async def _connect_temporal():
    from temporalio.client import Client
    return await Client.connect("temporal:7233")


def run_private_job(raw, env, source_stamp, *, confirm_runtime=None,
                    reconcile=reconcile_completed_cache):
    """Validate fixed receiver profile before any backend call."""
    require(callable(confirm_runtime), "trusted host confirmation unavailable")
    expected = env.get("V3_E32_EXPECTED_VERDICT")
    source = env.get("V3_CLIENT_SOURCE_SHA")
    installation = env.get("V3_E32_INSTALLATION_ID")
    temporal = env.get("V3_E32_TEMPORAL_RUN_ID")
    rid = env.get("V3_E32_RUN_ID")
    incident = env.get("V3_E32_INCIDENT_ID")
    token = env.get("V3_LAB_TOKEN")
    require(expected in ("RECOVERED","NOT_RECOVERED")
            and env.get("AIOPS_V3_E32_NATIVE_RECONCILE_JOB") == "1"
            and match(source, r"[a-f0-9]{40}") and source_stamp == source
            and match(installation, _UUID) and match(temporal, _UUID)
            and match(rid, r"RUN-[A-F0-9]{16}")
            and match(incident, r"INC-CI-INGEST-[a-f0-9]{32}")
            and match(token, r"[a-f0-9]{64}")
            and env.get("AIOPS_INTERNAL_TOKEN") == token
            and match(env.get("DATABASE_URL"),
                      r"postgresql://aiops:[a-f0-9]{64}@postgres:5432/aiops")
            and not any(env.get(k) for k in _FORBIDDEN),
            "invalid private reconciliation profile")
    require(type(raw) is bytes and 0 < len(raw) <= _LIMIT, "invalid private completion size")
    pair = json.loads(raw, object_pairs_hook=_unique)
    require(type(pair) is list and len(pair) == 2
            and all(type(part) is dict for part in pair), "ambiguous private completion")
    owner, driver = pair
    handoff = owner.get("owner_handoff")
    history = driver.get("temporal_history")
    require(type(handoff) is dict and type(history) is dict
            and owner.get("recipe_expected_verdict") == expected
            and owner.get("source_sha") == driver.get("source_sha") == source
            and handoff.get("run_id") == driver.get("run_id") == rid
            and handoff.get("incident_id") == driver.get("incident_id") == incident
            and history.get("temporal_run_id") == temporal,
            "foreign private job completion")
    used = False

    def read_job_completion(run, pin):
        nonlocal used
        require(not used and run == rid and pin == temporal, "foreign or repeated private job read")
        used = True
        return owner, driver

    return reconcile(rid, incident, installation_id=installation, source_sha=source,
        temporal_run_id=temporal, owner_directory=_OWNER_DIRECTORY,
        read_job_completion=read_job_completion,
        env={"AIOPS_V3_E32_CANONICAL_RECEIPT_READER":"1","V3_LAB_TOKEN":token},
        connect_temporal=_connect_temporal, expected_verdict=expected, confirm_runtime=confirm_runtime)


def host_confirmation(stdin, stdout):
    """One private pipe exchange. No runtime or action credentials are accepted."""
    used = False

    def confirm(run, **pins):
        nonlocal used
        require(not used, "repeated host confirmation")
        used = True
        stdout.write(b"E32_RUNTIME_CONFIRM_V1\n")
        stdout.flush()
        return stdin.readline(64) == b"E32_RUNTIME_CONFIRMED_V1\n"

    return confirm


def main():
    try:
        require(len(sys.argv) == 1 and os.getuid() == 1000, "private non-root job required")
        source_stamp = Path("/lab/source-sha").read_text().strip()
        # A bounded single-line envelope leaves the private input pipe available
        # for the host's decision after acquisition. EOF is never approval.
        raw = sys.stdin.buffer.readline(_LIMIT+2)
        require(raw.endswith(b"\n") and len(raw) <= _LIMIT+1,
                "invalid private completion framing")
        result = run_private_job(raw[:-1], os.environ, source_stamp,
            confirm_runtime=host_confirmation(sys.stdin.buffer, sys.stdout.buffer))
    except Exception:
        # Never publish raw input, credentials, paths or backend exception contents.
        raise SystemExit("E32_NATIVE_RECONCILIATION_JOB_REJECTED") from None
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
