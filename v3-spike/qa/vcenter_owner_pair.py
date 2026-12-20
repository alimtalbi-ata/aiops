"""One owner-bound E33_V2/V7 review. No publication or action capability."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
import time

from vcenter_dual_lab import A, C, VC, ALIASES, EnterpriseProxy, model_digests
from vcenter_critic_lab import check_claim
from enterprise_proxy_preaction import EnterprisePreactionOwner, DENIED
from dual_model_advisory import call, config, _validate, AdvisoryRejection
from ai_invocation_ledger import validate_receipt
from lab_enterprise_component_proxies import count, digest, require

ANALYST_DIGEST = "a8b0c51577010a279d933d14c2a8ab4b268079d44c5c8830c0a93900f1827c67"


def assess(owner, receipt):
    require(type(owner) is EnterprisePreactionOwner, "deployment owner required")
    receipt = deepcopy(receipt)
    obs = receipt["observation"]
    require(obs["incident_type"] == VC, "vCenter only")
    deadline = owner.admission_deadline(receipt)
    fresh = owner.begin_review(receipt)["fresh_probe"]
    probes = (obs["baseline"], obs["incident"], fresh)
    aliases = dict(zip(ALIASES, map(digest, probes), strict=True))
    counts = [count(p, s) for p, s in zip(probes, ("SUCCESS", "UNAVAILABLE", "UNAVAILABLE"), strict=True)]
    candidate = dict(candidate_id="C001", evidence_ids=list(aliases), incident_type=VC,
                     measurement_classification=obs["measurement_classification"],
                     successful_probes=dict(zip(("baseline", "incident", "fresh"), counts)),
                     probes_per_phase=5)
    wire = dict(classification="SYNTHETIC_LIVE_ENTERPRISE_PROXY_ONLY", candidates=[candidate])
    report = dict(state="UNKNOWN", invocations=[], aliases=aliases, successes=counts,
                  observation_sha256=receipt["observation_sha256"], target_id=obs["target_id"],
                  owner_id=obs["owner_id"], learn_eligible=False, **DENIED)
    selection = None
    for role, provider, domain, version in (
        ("ANALYST", A, "ENTERPRISE_PROXY_PREACTION_V1", "E33_V2"),
        ("CRITIC", C, "VCENTER_CRITIC_LAB_V4", "E33_V7"),
    ):
        owner.read_for_review(receipt)
        payload = deepcopy(wire)
        if role == "CRITIC":
            payload["analyst_selection"] = selection
            item = payload["candidates"][0]
            del item["successful_probes"]
            item["observations"] = {key: "HEALTHY" if n == 5 else "UNAVAILABLE"
                                    for key, n in zip(aliases, counts, strict=True)}
        budget = owner.review_timeout(receipt, 60)
        answer, inv = call(role, config(provider), payload, budget, domain=domain)
        # Re-probes only veto stale reviews. They never replace a cited sample.
        post = owner.read_for_review(receipt)["fresh_probe"]
        require((inv["role"], inv["model"], inv["prompt_version"]) ==
                (role, provider["model"], version), "provider mismatch")
        if inv["status"] == "RECEIVED":
            try:
                if role == "ANALYST":
                    selection = _validate(answer, {"C001": candidate}, role)
                    report["analyst"] = selection["verdict"]
                else:
                    report["critic"], report["conflicts"] = check_claim(answer, probes)
            except AdvisoryRejection as exc:
                inv.update(status="REJECTED", rejection_code=str(exc))
            else:
                inv["status"] = "VALIDATED"
        report["invocations"].append(dict(receipt=validate_receipt(inv), budget=budget,
                                           binding=digest(aliases), post_probe=digest(post)))
        if inv["status"] != "VALIDATED" or report.get("analyst") != "SELECT_CANDIDATE":
            return report
    report["remaining_ns"] = deadline - time.monotonic_ns()
    require(report["remaining_ns"] > 0, "expired pair")
    if report["critic"] == "OUTAGE_PERSISTS" and not report["conflicts"]:
        report["state"] = "OBSERVATION_SUPPORTED"
    return report


def main():
    models = model_digests()
    require(models["ANALYST"] == ANALYST_DIGEST, "unexpected Analyst digest")
    requests = []
    def trace(event, args):
        if event == "urllib.Request" and args[0] in (A["endpoint"], C["endpoint"]):
            requests.append((args[0], sha256(args[1]).hexdigest()))
    sys.addaudithook(trace)
    with EnterpriseProxy(VC) as target:
        owner = EnterprisePreactionOwner(target)
        target.inject()
        start = time.monotonic_ns()
        result = assess(owner, owner.observe())
        elapsed = time.monotonic_ns() - start
    passed = (result["state"] == "OBSERVATION_SUPPORTED" and elapsed < 60_000_000_000
              and [url for url, _ in requests] == [A["endpoint"], C["endpoint"]])
    result.update(revision=os.environ["GITHUB_SHA"], scope="LAB_OWNER_REVIEW_ONLY",
                  model_digests=models, elapsed_ns=elapsed, passed=passed,
                  request_sha256=[h for _, h in requests])
    Path("owner.json").write_text(json.dumps(result, indent=2))
    require(passed, "owner pair refused")


if __name__ == "__main__":
    main()
