"""Opt-in E34 read-only GAMMA boundary; no archive fallback or synthetic substitution."""
import json
import re



def dispatch(handler, readback):
    path = handler.path
    match = re.fullmatch(r"/api/v1/e34/measured-run/(RUN-[A-F0-9]{16})", path)
    deny = b'{"error":"E34_LIVE_READBACK_UNAVAILABLE","production_authorized":false,"policy":"DENY"}'
    if match is None or readback is None:
        handler.reply(503, deny)
        return
    try:
        # The callback must be wired by the owning live Core/Evidence runtime,
        # not a saved report, request parameter or fixture.
        run_id = match.group(1)
        payload = readback(run_id)
        if (type(payload) is not dict or payload.get("classification") != "E34_INDEPENDENT_SAMPLE_LAB"
                or payload.get("result") != "PASS" or payload.get("operational_decision") != "DENY"
                or payload.get("production_authorized") is not False
                or payload.get("action_owner") != "LAB_TEST_CLEANUP"
                or payload.get("worker_temporal_verified", False) is not False):
            raise ValueError("unqualified E34 sample")
        if isinstance(payload.get("run_id"), str) and payload["run_id"] != run_id:
            raise ValueError("conflicting root Run")
        snapshot = payload.get("snapshot")
        if type(snapshot) is not dict or type(snapshot.get("run")) is not dict or snapshot["run"].get("run_id") != run_id:
            raise ValueError("foreign measured Run")
        if isinstance(payload.get("core"), dict) and isinstance(payload["core"].get("run"), dict) and isinstance(payload["core"]["run"].get("run_id"), str) and payload["core"]["run"]["run_id"] != run_id:
            raise ValueError("conflicting Core Run")
        rows = snapshot.get("evidence")
        if type(rows) is not list or len(rows) != 3 or any(type(row) is not dict or row.get("run_id") != run_id for row in rows):
            raise ValueError("foreign Evidence")
        roles = {row.get("observation_role") for row in rows}
        ids = {row.get("evidence_id") for row in rows}
        if roles != {"BASELINE", "FAULT", "REFRESH"} or len(ids) != 3 or not all(
                isinstance(x, str) and re.fullmatch(r"EVD-[A-F0-9]{16}", x) for x in ids):
            raise ValueError("invalid Evidence identity")
        if not isinstance(payload.get("source_sha"), str) or not re.fullmatch(
                r"[a-f0-9]{40}", payload["source_sha"]):
            raise ValueError("unverified source commit")
        raw = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
        if len(raw) > 65536:
            raise ValueError("unbounded live report")
        handler.reply(200, raw)
    except Exception:
        handler.reply(503, deny)
