"""One real Critic call per distinct input. Fixed Analyst selection. No admission."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
from urllib.request import urlopen

from test_845_proxy_wire import C, VC, SOURCE, EnterpriseProxy, measure
from dual_model_advisory import call, config, _validate, AdvisoryRejection
from lab_enterprise_component_proxies import count, require, digest
from ai_invocation_ledger import validate_receipt


def inputs():
    # Reuse B's offline serializer only to obtain a canonical Analyst selection.
    _, bodies, phases = measure(VC, "CHALLENGE_CANDIDATE")
    base = json.loads(json.loads(bodies[1])["messages"][1]["content"])
    with EnterpriseProxy(VC) as target:
        healthy = target.probe()
        target.inject()
        failed = target.probe()
        target.restore(target_id=target.target_id)
        restored = target.probe()
    rows = []
    for label, probes, statuses in (
        ("reference", phases, ("SUCCESS", "UNAVAILABLE", "UNAVAILABLE")),
        ("explicit", phases, ("SUCCESS", "UNAVAILABLE", "UNAVAILABLE")),
        ("restored", [healthy, failed, restored], ("SUCCESS", "UNAVAILABLE", "SUCCESS")),
    ):
        ctx = deepcopy(base)
        candidate, = ctx["candidates"]
        counts = [count(p, s) for p, s in zip(probes, statuses, strict=True)]
        values = dict(zip(("baseline", "incident", "fresh"), counts))
        if label == "reference":
            require(candidate["successful_probes"] == values, "reference mismatch")
        else:
            candidate["successful_probes"] = values
            candidate["claim"] = "Loopback HTTP availability dropped and remains unavailable"
            candidate["claim_requires_success_counts"] = dict(baseline=5, incident=0, fresh=0)
        rows.append((label, ctx, [digest(p) for p in probes]))
    return rows, sha256(bodies[1]).hexdigest()


def evaluate(rows, reference_hash, model_digest):
    hashes = []

    def trace(event, args):
        if event == "urllib.Request" and args[0] == C["endpoint"]:
            hashes.append(sha256(args[1]).hexdigest())

    sys.addaudithook(trace)
    results = {}
    for label, ctx, probes in rows:
        result, inv = call("CRITIC", config(C), ctx, 90, domain="ENTERPRISE_PROXY_PREACTION_V1")
        require(len(hashes) == len(results)+1 and len(set(hashes)) == len(hashes), "request count")
        if label == "reference":
            require(hashes[0] == reference_hash, "changed reference wire")
        verdict = None
        if inv["status"] == "RECEIVED":
            try:
                verdict = _validate(result, {"C001": ctx["candidates"][0]}, "CRITIC", "C001")["verdict"]
            except AdvisoryRejection as exc:
                inv.update(status="REJECTED", rejection_code=str(exc))
            else:
                inv["status"] = "VALIDATED"
        validate_receipt(inv)
        require(inv["retry_count"] == 0 and inv["request_count"] == 1, "unexpected retry")
        results[label] = dict(request_sha256=hashes[-1], probe_sha256=probes,
                              successes=ctx["candidates"][0]["successful_probes"],
                              verdict=verdict, invocation=inv)
    passed = (results["explicit"]["verdict"] == "AGREE_CANDIDATE" and
              results["restored"]["verdict"] == "CHALLENGE_CANDIDATE")
    return dict(scope="ISOLATED_REAL_CRITIC_FIXED_ANALYST", revision=os.environ["GITHUB_SHA"],
                source=SOURCE, model_digest=model_digest, results=results,
                discriminates=passed, action_authorized=False, production_authorized=False)


if __name__ == "__main__":
    with urlopen("http://127.0.0.1:18115/api/tags", timeout=5) as response:
        model, = [m for m in json.load(response)["models"] if m["name"] == C["model"]]
    report = evaluate(*inputs(), model["digest"])
    Path("critic.json").write_text(json.dumps(report, indent=2)+"\n")
    print({k: v["verdict"] for k, v in report["results"].items()})
    require(report["discriminates"], "candidate failed discrimination")
