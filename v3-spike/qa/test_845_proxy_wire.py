"""Synthetic proxy probes with real E33_V2 serialization, no model traffic."""
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "vertical"))
from enterprise_proxy_preaction import EnterprisePreactionOwner
from enterprise_proxy_preaction_review import review
from lab_enterprise_component_proxies import EnterpriseProxy, digest

VC = "VCENTER_API_DOWN"
NAS = "NAS_PROTOCOL_UNAVAILABLE"
ALIASES = ["O001", "O002", "O003"]
A = dict(endpoint="http://127.0.0.1:18114/v1/chat/completions", model="qwen2.5:0.5b-instruct")
C = dict(endpoint="http://127.0.0.1:18115/v1/chat/completions", model="qwen2.5:7b-instruct")
SOURCE = "e4e006cff5cd36828135a31c550b767aaad444d3"
ZIP_HASH = "196816028cd98d06ac653999aaea4d7332908cf85209366bbae2c6bf270f5306"


def receipt(path):
    if sha256(path.read_bytes()).hexdigest() != ZIP_HASH:
        raise ValueError("foreign campaign")
    with ZipFile(path) as archive:
        name, = [n for n in archive.namelist() if n.endswith("/campaign-failure/summary.json")]
        data = json.loads(archive.read(name))
    if (data["source_sha"] != SOURCE or data["production_authorized"] is not False
            or data["campaign_profile"] != "unified-two" or data["validated_model_calls"] != 4
            or data["completed"] != 1 or len(data["cases"]) != 2):
        raise ValueError("unexpected campaign")
    return {row["incident_type"]: row for row in data["cases"]}


def measure(kind, verdict, aliases=ALIASES):
    requests = []

    def respond(request, timeout):
        body = json.loads(request.data)
        first = not requests
        requests.append(request.data)
        reply = dict(candidate_id="C001", evidence_ids=list(reversed(ALIASES)) if first else aliases,
                     verdict="SELECT_CANDIDATE" if first else verdict)
        if not first and verdict == "ABSTAIN":
            reply.update(candidate_id=None, evidence_ids=[])
        choice = dict(finish_reason="stop", message=dict(content=json.dumps(reply)))
        return BytesIO(json.dumps(dict(model=body["model"], choices=[choice])).encode())

    with EnterpriseProxy(kind) as target:
        owner = EnterprisePreactionOwner(target)
        target.inject()
        observed = owner.observe()
        with patch("dual_model_advisory.build_opener") as opener:
            opener.return_value.open.side_effect = respond
            bundle = review(owner, observed, A, C)
    phases = [observed["observation"][k] for k in ("baseline", "incident")] + [bundle["fresh_probe"]]
    return bundle["review"], requests, phases


class Wire(unittest.TestCase):
    def validate(self, kind, verdict, state):
        result, requests, phases = measure(kind, verdict)
        self.assertEqual(len(requests), 2)
        self.assertEqual(result["observation_aliases"], dict(zip(ALIASES, map(digest, phases))))
        counts = [sum(r["status"] == "SUCCESS" for r in p["samples"]) for p in phases]
        self.assertEqual(counts, [5, 0, 0])
        contexts = []
        for raw, provider, inv in zip(requests, (A, C), result["invocations"], strict=True):
            doc = json.loads(raw)
            self.assertEqual(doc["model"], provider["model"])
            self.assertEqual(inv["request_bytes"], len(raw))
            self.assertEqual((inv["request_count"], inv["retry_count"], inv["status"]), (1, 0, "VALIDATED"))
            self.assertEqual(inv["prompt_version"], "E33_V2")
            self.assertEqual([m["role"] for m in doc["messages"]], ["system", "user"])
            ctx = json.loads(doc["messages"][1]["content"])
            contexts.append(ctx)
            candidate, = ctx["candidates"]
            self.assertEqual(candidate["incident_type"], kind)
            self.assertEqual(candidate["successful_probes"], dict(baseline=5, incident=0, fresh=0))
            self.assertEqual(candidate["probes_per_phase"], 5)
            self.assertEqual(candidate["evidence_ids"], ALIASES)
            self.assertEqual(candidate["candidate_id"], "C001")
            selected, abstain = doc["response_format"]["json_schema"]["schema"]["anyOf"]
            self.assertEqual(selected["properties"]["evidence_ids"]["items"]["enum"], ALIASES)
            self.assertEqual(abstain["properties"]["verdict"]["enum"], ["ABSTAIN"])
        self.assertNotIn("analyst_selection", contexts[0])
        self.assertEqual(contexts[1], dict(contexts[0], analyst_selection=dict(
            candidate_id="C001", evidence_ids=ALIASES, verdict="SELECT_CANDIDATE")))
        self.assertEqual(result["state"], state)
        self.assertEqual(result["operational_decision"], "DENY")
        for key in ("production_authorized", "action_authorized", "worker_action_verified", "learn_eligible"):
            self.assertIs(result[key], False)
        return requests

    def test_same_wire_distinct_answers(self):
        challenge = self.validate(VC, "CHALLENGE_CANDIDATE", "DISPUTED")
        self.assertEqual(challenge, self.validate(VC, "AGREE_CANDIDATE", "OBSERVATION_SUPPORTED"))
        self.assertEqual(challenge, self.validate(VC, "ABSTAIN", "UNKNOWN"))

    def test_nas_control(self):
        self.validate(NAS, "AGREE_CANDIDATE", "OBSERVATION_SUPPORTED")

    def test_missing_duplicate_foreign_aliases(self):
        for aliases in ([], ALIASES[:2], ["O001", "O001", "O003"], ["O001", "O002", "O004"]):
            with self.subTest(aliases=aliases):
                result, calls, _ = measure(VC, "AGREE_CANDIDATE", aliases)
                self.assertEqual(len(calls), 2)
                self.assertIsNone(result["critic"])
                self.assertEqual(result["invocations"][1]["rejection_code"], "CITATION_SET_MISMATCH")
                self.assertEqual((result["state"], result["operational_decision"]), ("UNKNOWN", "DENY"))


def compare(path):
    cases = receipt(path)
    output = dict(source_sha=SOURCE, receiver_run=50578186834, archive_sha256=ZIP_HASH,
                  scope="LOCAL_PROXY_MEASUREMENTS_SIMULATED_MODEL_RESPONSES",
                  original_request_bytes_available=False, production_authorized=False, cases={})
    for kind, verdict, state in ((VC, "CHALLENGE_CANDIDATE", "DISPUTED"),
                                 (NAS, "AGREE_CANDIDATE", "OBSERVATION_SUPPORTED")):
        d = cases[kind]["admission_diagnostics"]
        if (d["validated_count"] != 2 or d["analyst_verdict"] != "SELECT_CANDIDATE"
                or d["critic_verdict"] != verdict or d["assessment_state"] != state):
            raise ValueError("verdict mismatch")
        bodies = Wire().validate(kind, verdict, state)
        output["cases"][kind] = dict(receipt_state=state, local_successes=[5, 0, 0],
            local_request_sha256=[sha256(b).hexdigest() for b in bodies], local_aliases=ALIASES)
    print(json.dumps(output, indent=2))


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--compare":
        compare(Path(sys.argv[2]))
    else:
        unittest.main()
