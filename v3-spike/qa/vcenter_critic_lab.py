"""One real Critic call per distinct input. Fixed Analyst selection. No admission."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
from urllib.request import urlopen

from test_845_proxy_wire import C, VC, SOURCE, EnterpriseProxy, measure
from dual_model_advisory import call, config, AdvisoryRejection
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
        ("persistent", phases, ("SUCCESS", "UNAVAILABLE", "UNAVAILABLE")),
        ("restored", [healthy, failed, restored], ("SUCCESS", "UNAVAILABLE", "SUCCESS")),
    ):
        ctx = deepcopy(base)
        candidate, = ctx["candidates"]
        counts = [count(p, s) for p, s in zip(probes, statuses, strict=True)]
        aliases = candidate["evidence_ids"]
        require(aliases == ["O001", "O002", "O003"], "unexpected aliases")
        candidate["observations"] = {
            alias: "HEALTHY" if n == 5 else "UNAVAILABLE"
            for alias, n in zip(aliases, counts, strict=True)}
        del candidate["successful_probes"]
        rows.append((label, ctx, probes))
    return rows


def check_claim(answer, probes):
    aliases = ("O001", "O002", "O003")
    if type(answer) is not dict or set(answer) != {*aliases, "verdict"}:
        raise AdvisoryRejection("SCHEMA_FIELDS_INVALID")
    if any(answer[a] not in ("HEALTHY", "UNAVAILABLE", "UNKNOWN") for a in aliases):
        raise AdvisoryRejection("SCHEMA_FIELDS_INVALID")
    if answer["verdict"] == "ABSTAIN":
        return "ABSTAIN", []
    # Recompute from the original samples, never from the serialized prompt.
    conflicts = []
    for alias, probe, expected in zip(aliases, probes, (5, 0, 0), strict=True):
        observed = count(probe)
        require(all(s["status"] in ("SUCCESS", "UNAVAILABLE") for s in probe["samples"]),
                "invalid HTTP sample")
        require(observed in (0, 5), "mixed samples")
        mismatch = observed != expected
        if answer[alias] != ("HEALTHY" if observed == 5 else "UNAVAILABLE"):
            raise AdvisoryRejection("CITATION_SET_MISMATCH")
        if mismatch:
            conflicts.append(alias)
    if conflicts not in ([], ["O003"]):
        raise AdvisoryRejection("CRITIC_SELECTION_OR_VERDICT_INVALID")
    expected_verdict = "SERVICE_RESTORED" if conflicts else "OUTAGE_PERSISTS"
    if answer["verdict"] != expected_verdict:
        raise AdvisoryRejection("CRITIC_SELECTION_OR_VERDICT_INVALID")
    return answer["verdict"], conflicts


def evaluate(rows, model_digest):
    hashes = []

    def trace(event, args):
        if event == "urllib.Request" and args[0] == C["endpoint"]:
            hashes.append(sha256(args[1]).hexdigest())

    sys.addaudithook(trace)
    results = {}
    for label, ctx, probes in rows:
        result, inv = call("CRITIC", config(C), ctx, 60, domain="VCENTER_CRITIC_LAB_V4")
        require(len(hashes) == len(results)+1 and len(set(hashes)) == len(hashes), "request count")
        require(inv["prompt_version"] == "E33_V7", "wrong experiment")
        verdict, conflicts = None, None
        if inv["status"] == "RECEIVED":
            try:
                verdict, conflicts = check_claim(result, probes)
            except AdvisoryRejection as exc:
                inv.update(status="REJECTED", rejection_code=str(exc))
            else:
                inv["status"] = "VALIDATED"
        reported = {}
        if isinstance(result, dict):
            for key in ("O001", "O002", "O003"):
                if result.get(key) in ("HEALTHY", "UNAVAILABLE", "UNKNOWN"):
                    reported[key] = result[key]
            if result.get("verdict") in ("ABSTAIN", "OUTAGE_PERSISTS", "SERVICE_RESTORED"):
                reported["verdict"] = result["verdict"]
        validate_receipt(inv)
        require(inv["retry_count"] == 0 and inv["request_count"] == 1, "unexpected retry")
        results[label] = dict(request_sha256=hashes[-1], probe_sha256=list(map(digest, probes)),
                              successes=list(map(count, probes)), conflicts=conflicts,
                              reported=reported, verdict=verdict, invocation=inv)
    passed = (results["persistent"]["verdict"] == "OUTAGE_PERSISTS" and
              results["restored"]["verdict"] == "SERVICE_RESTORED" and
              results["restored"]["conflicts"] == ["O003"])
    return dict(scope="ISOLATED_REAL_CRITIC_FIXED_ANALYST", revision=os.environ["GITHUB_SHA"],
                source=SOURCE, model_digest=model_digest, results=results,
                discriminates=passed, action_authorized=False, production_authorized=False)


if __name__ == "__main__":
    with urlopen("http://127.0.0.1:18115/api/tags", timeout=5) as response:
        model, = [m for m in json.load(response)["models"] if m["name"] == C["model"]]
    report = evaluate(inputs(), model["digest"])
    Path("critic.json").write_text(json.dumps(report, indent=2)+"\n")
    print({k: v["verdict"] for k, v in report["results"].items()})
    require(report["discriminates"], "candidate failed discrimination")
