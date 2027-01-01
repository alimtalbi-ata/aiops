"""Offline cross-branch checks. Run each source tree in a separate interpreter."""
from pathlib import Path
import sys
import unittest

SHARED = dict(model="qwen3.5:9b", endpoint="http://llm-critic:11434/v1/chat/completions")


class Enterprise(unittest.TestCase):
    def test_shared_provider_excluded_from_numerical_review(self):
        from test_enterprise_comparison import campaign
        from unittest.mock import patch
        with patch("dual_model_advisory.call", side_effect=AssertionError("unexpected inference")):
            with self.assertRaises(ValueError):
                next(campaign(dict(analyst=SHARED, critic=SHARED)))


class Routed(unittest.TestCase):
    def setUp(self):
        from dgx_fallback_router import DGXFallbackRouter, lab_pair, DGX_MODEL
        from dgx_circuit_breaker import DGXCircuitBreaker
        self.now = 0
        self.primary = DGX_MODEL
        self.assertIn("Nemotron", self.primary)
        pair = lab_pair("qwen35-9b-shared")
        self.assertEqual(pair, (SHARED, SHARED))
        self.router = DGXFallbackRouter(*pair, breaker=DGXCircuitBreaker(clock=lambda: self.now))
        self.calls = []

    def invoke(self, role, primary_status="UNAVAILABLE_OR_INVALID", local_status="VALIDATED"):
        def transport(provider, seconds):
            model = provider["model"]
            self.calls.append((role, model, seconds))
            status = primary_status if model == self.primary else local_status
            output = {"verdict": "ABSTAIN"} if status == "VALIDATED" else None
            return output, dict(role=role, model=model, status=status)
        return self.router.invoke(role, transport)

    def test_profile_isolation(self):
        from dgx_fallback_router import DGXFallbackRouter, lab_pair
        from dual_model_advisory import config
        self.assertNotEqual(*lab_pair())
        self.assertIs(self.router.fallback_deadlines["ANALYST"], self.router.fallback_deadlines["CRITIC"])
        with self.assertRaises(ValueError):
            config(SHARED)
        for pair in [(SHARED, lab_pair()[1]), (lab_pair()[0], SHARED)]:
            with self.assertRaises(ValueError):
                DGXFallbackRouter(*pair)

    def test_failover_then_recovery(self):
        for role in ("ANALYST", "CRITIC", "ANALYST"):
            _, final, attempts = self.invoke(role)
            self.assertEqual(self.calls[-2:], [(role, self.primary, 60), (role, SHARED["model"], 120)])
            self.assertEqual([a["role"] for a in attempts], [role, role])
            self.assertEqual(final, attempts[-1])
        self.now = 59
        self.assertEqual(self.router.breaker.snapshot()["state"], "OPEN")
        _, _, attempts = self.invoke("CRITIC")
        self.assertEqual([a["model"] for a in attempts], [SHARED["model"]])
        self.now = 60
        self.assertEqual(self.router.breaker.snapshot()["state"], "HALF_OPEN")
        output, _, attempts = self.invoke("ANALYST", "VALIDATED")
        self.assertEqual(output["verdict"], "ABSTAIN")
        self.assertEqual([a["model"] for a in attempts], [self.primary])
        self.assertEqual(self.router.breaker.snapshot()["state"], "CLOSED")

    def test_rejection_not_retried_locally(self):
        output, final, attempts = self.invoke("CRITIC", "REJECTED")
        self.assertIsNone(output)
        self.assertEqual(final["status"], "REJECTED")
        self.assertEqual(len(attempts), 1)

    def test_cmdb_private_inputs_and_fallback(self):
        import json
        from io import BytesIO
        from unittest.mock import patch
        with patch.object(sys, "path", [str(Path(__file__).resolve().parent), *sys.path]):
            from gamma_collect import collect_cmdb
        wire = {"signals": {}, "choices": {"a": "test"}}
        def reply(request, timeout):
            request_body = json.loads(request.data)
            self.assertEqual(json.loads(request_body["messages"][1]["content"]), wire)
            if request_body["model"] == self.primary:
                raise TimeoutError()
            return BytesIO(json.dumps(dict(model=SHARED["model"], choices=[
                dict(finish_reason="stop", message=dict(content='{"abstain":true}'))])).encode())
        with patch("dual_model_advisory.build_opener") as opener:
            opener.return_value.open.side_effect = reply
            answers, receipts = collect_cmdb({"case": dict(wire=wire, target="private")}, self.router)
        for role in ("ANALYST", "CRITIC"):
            self.assertEqual(answers["case"][role], {"abstain": True})
            self.assertEqual(receipts["case"][role][-1]["model"], SHARED["model"])
        self.assertEqual(receipts["case"]["ANALYST"][0]["status"], "UNAVAILABLE_OR_INVALID")

    def test_double_failure_is_not_abstention(self):
        output, final, attempts = self.invoke("ANALYST", local_status="UNAVAILABLE_OR_INVALID")
        self.assertIsNone(output)
        self.assertEqual(final["status"], "UNAVAILABLE_OR_INVALID")
        self.assertEqual(len(attempts), 2)


class Resume(unittest.TestCase):
    def test_interruption_and_replay(self):
        import json
        import tempfile
        from functools import partial
        from unittest.mock import patch
        import rag_model_advisory as rag
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import gamma_collect as collector
        run = partial(collector.differential, uncertain=True)
        revision, active = "a"*40, "sha256:"+"b"*64
        calls = []

        def invoke(router, role, payload, candidates, timeout):
            calls.append(role)
            if len(calls) == 2:
                raise InterruptedError("stop after the first validated Analyst")
            receipt = dict(role=role, status="VALIDATED", prompt_version=rag.PROMPT_VERSION,
                           provider_identity_attested=False)
            if len(calls) == 3:
                return None, dict(receipt, status="UNAVAILABLE_OR_INVALID")
            if len(calls) == 1 or role == "CRITIC":
                candidate, = candidates
                answer = dict(candidate_id=candidate["candidate_id"], evidence_ids=candidate["evidence_ids"],
                              verdict="SELECT_CANDIDATE" if role == "ANALYST" else "CHALLENGE_CANDIDATE",
                              reference_reviews={x["citation_id"]:"UNCERTAIN" for x in candidate["reference_context"]})
            else:
                answer = dict(candidate_id=None, evidence_ids=[], verdict="ABSTAIN", reference_reviews={})
            return rag.validate_wire(answer, candidates, role), receipt

        with tempfile.TemporaryDirectory() as temp, patch.object(rag, "routed_invoke", side_effect=invoke):
            folder = Path(temp)
            path = folder / "uncertainty.json"
            summary = folder / "progress.json"
            output = folder / "results"
            output.mkdir()
            def read_status():
                state = json.loads(summary.read_bytes())
                self.assertEqual(state["campaign"], "uncertainty")
                self.assertNotIn("saved", state)
                self.assertNotIn("receipt", state)
                return state
            def resume(sha=revision, digest=active):
                progress = collector.Progress(path, sha, digest, rag, summary=summary)
                with progress.tracking():
                    return collector.finish_campaign(rag, object(), run, output, path.name, sha, progress)
            with self.assertRaises(InterruptedError):
                resume()
            state = read_status()
            self.assertEqual(state["resumes"], [])
            self.assertEqual((state["status"], state["pending_analyst"], state["pending_critic"],
                              state["finished"], state["reused_roles"]), ("INTERRUPTED",149,1,0,0))
            original = path.read_bytes()
            with self.assertRaises(ValueError):
                resume(sha="c"*40)
            with self.assertRaises(ValueError):
                resume(digest="sha256:"+"c"*64)
            corrupt = json.loads(original)
            next(iter(corrupt["saved"].values()))["ANALYST"]["receipt"]["role"] = "CRITIC"
            path.write_text(json.dumps(corrupt))
            with self.assertRaises(ValueError):
                resume()
            corrupt["digest"] = collector.fingerprint([corrupt["identity"], corrupt["saved"], corrupt["resumes"]])
            path.write_text(json.dumps(corrupt))
            with self.assertRaises(ValueError):
                resume()
            self.assertEqual(calls, ["ANALYST","CRITIC"])
            legacy = json.loads(original)
            legacy.pop("resumes")
            legacy["digest"] = collector.fingerprint([legacy["identity"], legacy["saved"]])
            path.write_text(json.dumps(legacy))
            self.assertEqual(resume(), 2)
            state = read_status()
            self.assertEqual((state["status"], state["finished"], state["reused_roles"]), ("INCOMPLETE",149,1))
            self.assertEqual(calls[2], "CRITIC")
            self.assertEqual(resume(), 0)
            state = read_status()
            self.assertEqual((state["status"], state["finished"], state["paired"], state["abstain_analyst"],
                              state["validated_roles"], state["reused_roles"]), ("COMPLETE",150,1,149,151,150))
            scores = json.loads((output / path.name).read_bytes())
            self.assertEqual(scores["statuses"], {"COMPLETE":1,"ABSTAIN_ANALYST":149})
            self.assertEqual(resume(), 0)
            self.assertEqual(read_status()["reused_roles"], 151)
            self.assertEqual([x["roles"] for x in read_status()["resumes"]], [1,150,151])
            forged = json.loads(path.read_bytes())
            forged["resumes"][0]["roles"] = 999
            forged["digest"] = collector.fingerprint([forged["identity"], forged["saved"], forged["resumes"]])
            path.write_text(json.dumps(forged))
            with self.assertRaises(ValueError):
                resume()
            self.assertEqual(json.loads((output / path.name).read_bytes()), scores)
            self.assertEqual((calls.count("ANALYST"),calls.count("CRITIC")), (150,3))
            replay = json.loads((output / "replay.json").read_bytes())
            self.assertEqual(len(replay["cases"]), 150)
            self.assertFalse(replay["inference_performed"])


if __name__ == "__main__":
    sys.path.insert(0, str(Path(sys.argv.pop(1)).resolve()))
    unittest.main()
