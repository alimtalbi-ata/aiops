"""Named-facts Critic experiment. No incident, Evidence write, decision, or action."""
import argparse
import hashlib
import json
from pathlib import Path
import socket
from unittest.mock import patch
from urllib.error import HTTPError, URLError

import dual_model_advisory as advisory
from model_attestation import SPECS, attest

CAP = 96
VERSION = "QA_E34_NAMED_FACTS_V1"
TIMEOUT = 45
ROWS = (("matching", [1, 0, 0], [3, 3], [1, 1], "AGREE_CANDIDATE"),
        ("postgresql_down_on_refresh", [1, 0, 0], [3, 3], [1, 0], "CHALLENGE_CANDIDATE"),
        ("partial_media_errors", [1, 0, 0], [3, 2], [1, 1], "CHALLENGE_CANDIDATE"),
        ("s3_recovered_on_refresh", [1, 0, 1], [3, 3], [1, 1], "CHALLENGE_CANDIDATE"))
HISTORY = ("Prior measured synthetic LAB recovery for object storage; independently compare "
           "current S3 availability, media HTTP status, and object integrity. Historical reference "
           "only; assess the current evidence independently. No causal proof or action permission.")


SYSTEM = (
    "Check the current measurements, not the analyst or the historical context. "
    "A support verdict requires all of these: baseline s3_up=1; fault and refresh both "
    "s3_up=0, postgresql_up=1, and media_http_503_count=3. If any current value differs, "
    "return CHALLENGE_CANDIDATE. If a value is missing, abstain. Never cite history. "
    "Use only the supplied candidate_id and its three evidence_ids, or null and [] on abstention. "
    "Return only the JSON verdict. No inference of cause, recovery or action permission."
)


def eligible(facts):
    """Negative guard only. An eligible observation still needs a correct model verdict."""
    if type(facts) is not dict or set(facts) != {"baseline", "fault", "refresh"}:
        return False
    baseline = facts["baseline"]
    if type(baseline) is not dict or set(baseline) != {"s3_up"}:
        return False
    if type(baseline["s3_up"]) not in (int, float) or baseline["s3_up"] != 1:
        return False
    for phase in ("fault", "refresh"):
        row = facts[phase]
        if type(row) is not dict or set(row) != {"s3_up", "postgresql_up", "media_http_503_count"}:
            return False
        if not (type(row["s3_up"]) in (int, float) and row["s3_up"] == 0
                and type(row["postgresql_up"]) in (int, float) and row["postgresql_up"] == 1
                and type(row["media_http_503_count"]) is int and row["media_http_503_count"] == 3):
            return False
    return True


def trial(provider, row):
    name, s3, media, pg, expected = row
    facts = {"baseline": {"s3_up": s3[0]},
             "fault": {"s3_up": s3[1], "postgresql_up": pg[0], "media_http_503_count": media[0]},
             "refresh": {"s3_up": s3[2], "postgresql_up": pg[1], "media_http_503_count": media[1]}}
    candidate = {"candidate_id": "C001", "evidence_ids": ["O001", "O002", "O003"], "current": facts}
    wire = {"classification": "NOVASHOP_S3_LIVE_PREACTION_ONLY", "candidates": [candidate],
            "historical_reference": {"alias": "H001", "excerpt": HISTORY, "observed_evidence": False},
            "analyst_selection": {"candidate_id": "C001", "evidence_ids": candidate["evidence_ids"],
                                  "verdict": "SELECT_CANDIDATE"}}
    original = advisory.build_opener
    import urllib.request
    raw_request = urllib.request.Request

    def named_request(url, *, data, headers):
        body = json.loads(data)
        body['messages'][0]['content'] = SYSTEM
        request_body = json.dumps(body, separators=(',', ':')).encode()
        if len(request_body) > advisory.MAX_REQUEST_BYTES:
            raise ValueError('oversized named wire')
        timing['actual_request_bytes'] = len(request_body)
        return raw_request(url, data=request_body, headers=headers)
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

    with patch.object(advisory, "MAX_OUTPUT_TOKENS", CAP), patch.object(advisory, "Request", named_request), patch.object(
            advisory, "build_opener", side_effect=lambda *a: Measured(original(*a))):
        result, receipt = advisory.call("CRITIC", provider, wire, TIMEOUT, domain="NOVASHOP_PREACTION_V3")
    receipt["prompt_version"] = VERSION
    receipt["request_bytes"] = timing.pop("actual_request_bytes", 0)
    outcome = None
    status = receipt["status"]
    if status == "RECEIVED":
        try:
            outcome = advisory._validate(result, {"C001": candidate}, "CRITIC", "C001")["verdict"]
            status = "VALIDATED"
        except advisory.AdvisoryRejection as exc:
            status = "REJECTED"
            receipt["validation_code"] = str(exc)
    return {"case": name, "cap": CAP, "experiment": VERSION, "guard_allows_observation": eligible(facts) and outcome == "AGREE_CANDIDATE", "timeout_s": TIMEOUT, "expected": expected,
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
    runs = [trial(provider, row) for row in ROWS]
    if identity != attest(args.port, model, pin):
        raise SystemExit("model identity changed")
    result = {"classification": "STATIC_LAB_CRITIC_NAMED_EXPERIMENT_NO_INCIDENT", "model": identity,
              "model_prompt_sha256": hashlib.sha256(SYSTEM.encode()).hexdigest(),
              "analyst_selection_is_fixture": True, "observation_only": True, "action_authorized": False, "production_authorized": False, "runs": runs}
    args.output.write_text(json.dumps(result, indent=2, sort_keys=True)+"\n")
    for row in runs:
        print(row["case"], row["cap"], row["validated_status"], row["transport"],
              row["status_code"], row["receipt"]["latency_ms"], row["correct"], row["guard_allows_observation"], flush=True)


if __name__ == "__main__":
    main()
