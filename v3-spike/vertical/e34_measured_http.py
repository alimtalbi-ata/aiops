"""Opt-in E34 read-only GAMMA boundary; no archive fallback or synthetic substitution."""
import json
import re
from e34_gamma_live_http_dom import validate_live_payload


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
        validate_live_payload(payload, run_id)
        if not isinstance(payload.get("source_sha"), str) or not re.fullmatch(
                r"[a-f0-9]{40}", payload["source_sha"]):
            raise ValueError("unverified source commit")
        raw = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
        if len(raw) > 65536:
            raise ValueError("unbounded live report")
        handler.reply(200, raw)
    except Exception:
        handler.reply(503, deny)
