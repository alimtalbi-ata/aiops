"""LAB E33_V7 pair bridge, not an admission or a product consensus.

Run each case with a real E33_V2 Analyst on a measured persistent fault.
For the negative case restore between roles, then supply the updated O003
to the E33_V7 Critic. The previous Analyst binding remains in the report.
A classification after the common deadline or changed post-probe state
cannot pass. No Worker, Policy, Evidence publication, Learn or retry.
"""
from copy import deepcopy
from hashlib import sha256
import json
from math import floor
import os
from pathlib import Path
import sys
import time
import unittest
from urllib.request import urlopen

from vcenter_critic_lab import check_claim
from test_845_proxy_wire import A, C, VC, SOURCE, EnterpriseProxy
from dual_model_advisory import call, config, _validate, AdvisoryRejection
from lab_enterprise_component_proxies import count, digest, require
from ai_invocation_ledger import validate_receipt

BUDGET = 60
ALIASES = ["O001", "O002", "O003"]
CRITIC_DIGEST = "845dbda0ea48ed749caafd9e6037047aa19acfcfd82e704d7ca97d631a0b697e"


def remaining(deadline, now):
    return max(0, min(BUDGET, floor(deadline - now)))


def gate(label, analyst, critic, post_count, elapsed):
    expected = {"persistent": ("OUTAGE_PERSISTS", 0), "restored_between_roles": ("SERVICE_RESTORED", 5)}[label]
    return (0 <= elapsed <= BUDGET and analyst == "SELECT_CANDIDATE"
            and (critic, post_count) == expected)


def model_digests():
    result = {}
    for role, provider, port in (("ANALYST", A, 18114), ("CRITIC", C, 18115)):
        with urlopen(f"http://127.0.0.1:{port}/api/tags", timeout=5) as response:
            model, = [m for m in json.load(response)["models"] if m["name"] == provider["model"]]
        value = model["digest"]
        require(type(value) is str and len(value) == 64 and
                all(x in "0123456789abcdef" for x in value), "invalid model digest")
        result[role] = value
    require(result["CRITIC"] == CRITIC_DIGEST and result["ANALYST"] != result["CRITIC"],
            "unexpected model identity")
    return result


def run_case(restore, hashes):
    label = "restored_between_roles" if restore else "persistent"
    report = dict(case=label, invocations=[], analyst=None, critic=None, passed=False,
                  action_authorized=False, production_authorized=False, operational_decision="DENY")
    with EnterpriseProxy(VC) as target:
        base = target.probe()
        target.inject()
        failed = target.probe()
        fresh = target.probe()
        probes = [base, failed, fresh]
        counts = [count(p, s) for p, s in zip(probes, ("SUCCESS", "UNAVAILABLE", "UNAVAILABLE"), strict=True)]
        start = time.monotonic()
        deadline = start + BUDGET
        candidate = dict(candidate_id="C001", evidence_ids=ALIASES, incident_type=VC,
                         measurement_classification="LOOPBACK_HTTP_MANAGEMENT_PROXY",
                         successful_probes=dict(zip(("baseline", "incident", "fresh"), counts)),
                         probes_per_phase=5)
        wire = dict(classification="SYNTHETIC_LIVE_ENTERPRISE_PROXY_ONLY", candidates=[candidate])
        report["analyst_probe_sha256"] = list(map(digest, probes))
        report["analyst_counts"] = counts
        report["target_id"] = target.target_id

        def invoke(role, provider, ctx, domain, check, prompt):
            budget = remaining(deadline, time.monotonic())
            if not budget:
                report["reason"] = "SHARED_DEADLINE_EXHAUSTED"
                return None
            before = len(hashes)
            output, inv = call(role, config(provider), ctx, budget, domain=domain)
            require(len(hashes) == before + 1 and hashes[-1][0] == role, "unexpected request count")
            require((inv["role"], inv["model"], inv["prompt_version"]) ==
                    (role, provider["model"], prompt), "invocation identity mismatch")
            checked = None
            if inv["status"] == "RECEIVED":
                try:
                    checked = check(output)
                except AdvisoryRejection as exc:
                    inv.update(status="REJECTED", rejection_code=str(exc))
                else:
                    inv["status"] = "VALIDATED"
            report["invocations"].append(dict(receipt=validate_receipt(inv), request_sha256=hashes[-1][1],
                                               remaining_seconds=budget))
            if time.monotonic() > deadline:
                report["reason"] = "LATE_RESPONSE"
                return None
            return checked

        selection = invoke("ANALYST", A, wire, "ENTERPRISE_PROXY_PREACTION_V1",
                           lambda x: _validate(x, {"C001": candidate}, "ANALYST"), "E33_V2")
        if selection:
            report["analyst"] = selection
        if selection and selection["verdict"] == "SELECT_CANDIDATE":
            if restore:
                target.restore(target_id=target.target_id)
            probes = [base, failed, target.probe()]
            fresh_count = count(probes[-1], "SUCCESS" if restore else "UNAVAILABLE")
            critic_wire = deepcopy(wire)
            c = critic_wire["candidates"][0]
            del c["successful_probes"]
            c["observations"] = dict(zip(ALIASES, ("HEALTHY", "UNAVAILABLE", "HEALTHY" if fresh_count else "UNAVAILABLE")))
            critic_wire["analyst_selection"] = selection
            report["critic_probe_sha256"] = list(map(digest, probes))
            report["critic_counts"] = list(map(count, probes))
            checked = invoke("CRITIC", C, critic_wire, "VCENTER_CRITIC_LAB_V4",
                             lambda x: check_claim(x, probes), "E33_V7")
            if checked:
                report["critic"], report["conflicts"] = checked
        post = target.probe()
        report["post_probe_sha256"] = digest(post)
        report["post_successes"] = count(post)
        if any(s["status"] not in ("SUCCESS", "UNAVAILABLE") for s in post["samples"]):
            report["post_successes"] = None
            report["reason"] = "INVALID_POST_PROBE"
        elapsed = time.monotonic() - start
        report["elapsed_seconds"] = round(elapsed, 6)
        report["passed"] = gate(label, (report["analyst"] or {}).get("verdict"), report["critic"],
                                report["post_successes"], elapsed)
        if not report["passed"]:
            report.setdefault("reason", "UNVALIDATED_OR_INCONSISTENT_PAIR")
    return report


class GateTests(unittest.TestCase):
    def test_deadline_and_abstention(self):
        self.assertEqual(remaining(60, 59.1), 0)
        self.assertEqual(remaining(60, 10.1), 49)
        self.assertTrue(gate("persistent", "SELECT_CANDIDATE", "OUTAGE_PERSISTS", 0, 60))
        self.assertFalse(gate("persistent", "SELECT_CANDIDATE", "OUTAGE_PERSISTS", 0, 60.001))
        self.assertFalse(gate("persistent", "ABSTAIN", "OUTAGE_PERSISTS", 0, 10))
        self.assertFalse(gate("persistent", "SELECT_CANDIDATE", "ABSTAIN", 0, 10))

    def test_changed_state(self):
        self.assertTrue(gate("restored_between_roles", "SELECT_CANDIDATE", "SERVICE_RESTORED", 5, 25))
        self.assertFalse(gate("restored_between_roles", "SELECT_CANDIDATE", "OUTAGE_PERSISTS", 5, 25))
        self.assertFalse(gate("persistent", "SELECT_CANDIDATE", "OUTAGE_PERSISTS", 5, 25))
        self.assertFalse(gate("restored_between_roles", "SELECT_CANDIDATE", "SERVICE_RESTORED", 0, 25))


def main():
    hashes = []
    endpoints = {A["endpoint"]: "ANALYST", C["endpoint"]: "CRITIC"}

    def trace(event, args):
        if event == "urllib.Request" and args[0] in endpoints:
            hashes.append((endpoints[args[0]], sha256(args[1]).hexdigest()))

    sys.addaudithook(trace)
    identities = model_digests()
    cases = [run_case(restore, hashes) for restore in (False, True)]
    passed = all(c["passed"] for c in cases) and len(hashes) == 4
    report = dict(scope="REAL_LAB_PAIR_CLASSIFICATION_NOT_PRODUCT_CONSENSUS",
                  revision=os.environ["GITHUB_SHA"], source_candidate=SOURCE,
                  model_digests=identities, budget_seconds=BUDGET, cases=cases,
                  passed=passed, production_authorized=False, action_authorized=False,
                  worker_executions=0, policy_admissions=0, learn_eligible=False)
    Path("pair.json").write_text(json.dumps(report, indent=2) + "\n")
    print([(c["case"], c["passed"], c["elapsed_seconds"]) for c in cases])
    require(passed, "real pair discrimination not qualified")


if __name__ == "__main__":
    if sys.argv[1:] == ["--self-test"]:
        unittest.main(argv=[sys.argv[0]])
    else:
        main()
