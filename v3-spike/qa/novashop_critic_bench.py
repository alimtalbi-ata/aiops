"""Static Critic benchmark. No incident, Evidence write, decision, or action."""
import argparse
import hashlib
import json
from pathlib import Path
import socket
from unittest.mock import patch
from urllib.error import HTTPError, URLError

import dual_model_advisory as advisory
from model_attestation import SPECS, attest

CAPS = (1024, 96)
TIMEOUT = 45
ROWS = (("matching", [1, 0, 0], [3, 3], [1, 1], "AGREE_CANDIDATE"),
        ("contradicting", [1, 0, 0], [3, 3], [1, 0], "CHALLENGE_CANDIDATE"))
HISTORY = ("Prior measured synthetic LAB recovery for object storage; independently compare "
           "current S3 availability, media HTTP status, and object integrity. Historical reference "
           "only; assess the current evidence independently. No causal proof or action permission.")


def trial(provider, row, cap):
    name, s3, media, pg, expected = row
    if cap not in CAPS:
        raise ValueError("foreign token cap")
    candidate = {"candidate_id": "C001", "evidence_ids": ["O001", "O002", "O003"],
                 "s3_up": s3, "media_503": media, "pg_up": pg}
    wire = {"classification": "NOVASHOP_S3_LIVE_PREACTION_ONLY", "candidates": [candidate],
            "historical_reference": {"alias": "H001", "excerpt": HISTORY, "observed_evidence": False},
            "analyst_selection": {"candidate_id": "C001", "evidence_ids": candidate["evidence_ids"],
                                  "verdict": "SELECT_CANDIDATE"}}
    original = advisory.build_opener
    timing = {"status_code": None, "transport": "NOT_OBSERVED"}

    class Measured:
        def __init__(self, opener):
            self.opener = opener

        def open(self, request, **kwargs):
            try:
                response = self.opener.open(request, **kwargs)
            except HTTPError as exc:
                timing.update(status_code=exc.code, transport="HTTP_ERROR")
                raise
            except (TimeoutError, socket.timeout):
                timing.update(transport="TIMEOUT")
                raise
            except URLError as exc:
                timing.update(transport="TIMEOUT" if isinstance(exc.reason, TimeoutError) else "URL_ERROR")
                raise
            timing.update(status_code=response.status, transport="HTTP_RESPONSE")
            return response

    with patch.object(advisory, "MAX_OUTPUT_TOKENS", cap), patch.object(
            advisory, "build_opener", side_effect=lambda *a: Measured(original(*a))):
        result, receipt = advisory.call("CRITIC", provider, wire, TIMEOUT, domain="NOVASHOP_PREACTION_V3")
    outcome = None
    status = receipt["status"]
    if status == "RECEIVED":
        try:
            outcome = advisory._validate(result, {"C001": candidate}, "CRITIC", "C001")["verdict"]
            status = "VALIDATED"
        except advisory.AdvisoryRejection as exc:
            status = "REJECTED"
            receipt["validation_code"] = str(exc)
    return {"case": name, "cap": cap, "timeout_s": TIMEOUT, "expected": expected,
            "model_verdict": outcome, "correct": outcome == expected, "validated_status": status,
            "wire_sha256": hashlib.sha256(json.dumps(wire, sort_keys=True, separators=(",", ":")).encode()).hexdigest(),
            "receipt": receipt, **timing}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("invalid loopback port")
    model, pin = SPECS[1]
    identity = attest(args.port, model, pin)
    provider = advisory.config({"model": model, "endpoint": f"http://127.0.0.1:{args.port}/v1/chat/completions"})
    runs = [trial(provider, row, cap) for i, row in enumerate(ROWS) for cap in (CAPS if i == 0 else CAPS[::-1])]
    if identity != attest(args.port, model, pin):
        raise SystemExit("model identity changed")
    result = {"classification": "STATIC_LAB_CRITIC_BENCH_NO_INCIDENT", "model": identity,
              "observation_only": True, "action_authorized": False, "production_authorized": False, "runs": runs}
    args.output.write_text(json.dumps(result, indent=2, sort_keys=True)+"\n")
    for row in runs:
        print(row["case"], row["cap"], row["validated_status"], row["transport"],
              row["status_code"], row["receipt"]["latency_ms"], row["correct"], flush=True)


if __name__ == "__main__":
    main()
