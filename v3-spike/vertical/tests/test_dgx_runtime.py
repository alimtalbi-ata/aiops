import io
import json
import os
import tempfile
import unittest
from unittest.mock import patch

from ai_runtime import AdvisoryRuntime
from ai_invocation_ledger import validate_record
from dgx_fallback_router import lab_pair
from dual_model_advisory import DGX_ENDPOINT, DGX_MODEL
from enterprise_clock import EnterpriseClock


class RuntimeTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, {
            "AIOPS_V3_GAMMA_CONTAINER_LAB": "1", "AIOPS_V3_GAMMA_DGX_LAB": "1",
            "AIOPS_V3_GAMMA_DGX_FALLBACK_LAB": "1",
            "AIOPS_V3_GAMMA_DGX_LOCAL_PROFILE": "legacy"}))
        self.clock = EnterpriseClock(self.enterContext(tempfile.TemporaryDirectory()))
        self.providers = {
            "analyst": {
                "endpoint": "http://127.0.0.1:19091/v1/chat/completions",
                "model": "enterprise-analyst"
            },
            "critic": {
                "endpoint": "http://127.0.0.1:19092/v1/chat/completions",
                "model": "enterprise-critic"
            }
        }
        self.runtime = AdvisoryRuntime(self.clock, self.providers)
        runs = ["RUN-" + i*16 for i in "AB"]
        evidence = [{"evidence_id": i, "run_id": run, "payload_hash": "a"*64,
                     "incident_id": "INC-TEST"} for i, run in zip("xy", runs)]
        hypothesis = {"hypothesis_id": "h", "dependent_evidence": evidence[:1],
                      "dependency_evidence": evidence[1:]}
        self.enterContext(patch("ai_invocation_ledger.assess", return_value={"analyst": {
            "run_ids": runs, "correlation_sha256": "a"*64, "hypotheses": [hypothesis]}}))
        self.enterContext(patch("rag_model_advisory.prepare", return_value={
            "rag_sha256": "a"*64, "production_authorized": False, "candidates": [{
                "candidate_id": "h", "evidence_ids": ["x", "y"], "reference_context": [],
                "temporal_order": "DEPENDENCY_OBSERVED_FIRST", "dependent_resource": "app",
                "dependency_resource": "db"}]}))
        self.calls = []
        self.enterContext(patch("rag_model_advisory.build_opener")).return_value.open.side_effect = self.respond

    def respond(self, request, timeout):
        model = json.loads(request.data)["model"]
        self.calls.append((model, timeout))
        verdict = next(self.answers)
        if verdict == "offline":
            raise ConnectionError()
        abstain = verdict == "ABSTAIN"
        content = {"candidate_id": None if abstain else "C001", "verdict": verdict,
                   "reference_reviews": {}, "evidence_ids": [] if abstain else ["E001", "E002"]}
        return io.BytesIO(json.dumps({"model": model, "choices": [{"finish_reason": "stop",
            "message": {"content": json.dumps(content)}}]}).encode())

    def review(self, *answers):
        self.answers = iter(answers)
        result = self.runtime.execute(dict)
        self.assertEqual(result["operational_decision"], "DENY")
        self.assertFalse(result["production_authorized"])
        self.review_id = result["review_id"]
        return self.runtime.ledger.read(self.review_id)["record"]

    def test_both_backups_and_shared_breaker(self):
        row = self.review("offline", "SELECT_CANDIDATE", "offline", "CHALLENGE_CANDIDATE")
        self.assertEqual(row["state"], "DISPUTED")
        a, c = lab_pair()
        self.assertEqual(self.calls, [(DGX_MODEL, 60), (a["model"], 120),
                                      (DGX_MODEL, 60), (c["model"], 120)])
        self.assertEqual(self.runtime.ledger.summary([self.review_id])["invocations"], 4)
        row["invocations"][0]["dgx_attempt"]["status"] = "VALIDATED"
        with self.assertRaises(ValueError):
            validate_record(row)
        row = self.review("offline", "SELECT_CANDIDATE", "ABSTAIN")
        self.assertEqual(row["state"], "UNKNOWN")
        self.assertIsNone(row["invocations"][1]["dgx_attempt"])
        self.assertEqual(self.runtime.router.breaker.snapshot()["state"], "OPEN")

    def test_shared_qwen_fallback_and_persisted_critic_challenge(self):
        with patch.dict(os.environ, {"AIOPS_V3_GAMMA_DGX_LOCAL_PROFILE": "qwen35-9b-shared"}):
            self.runtime = AdvisoryRuntime(self.clock, self.providers)
            row = self.review("offline", "SELECT_CANDIDATE", "offline", "CHALLENGE_CANDIDATE")
            self.assertEqual(row["state"], "DISPUTED")
            self.assertEqual([x["role"] for x in row["invocations"]], ["ANALYST", "CRITIC"])
            self.assertEqual([x["model"] for x in row["invocations"]], ["qwen3.5:9b"]*2)
            self.assertEqual(self.calls, [(DGX_MODEL, 60), ("qwen3.5:9b", 120),
                                          (DGX_MODEL, 60), ("qwen3.5:9b", 120)])
            self.assertEqual(self.runtime.ledger.summary([self.review_id])["invocations"], 4)
            with self.assertRaises(ValueError):
                AdvisoryRuntime(self.clock, self.providers, [11434])
        # Read historical routing receipt after switching back to legacy.
        self.runtime = AdvisoryRuntime(self.clock, self.providers)
        self.assertEqual(self.runtime.ledger.read(self.review_id)["record"], row)
        with patch.dict(os.environ, {"AIOPS_V3_GAMMA_DGX_LOCAL_PROFILE": "arbitrary"}):
            with self.assertRaises(ValueError):
                AdvisoryRuntime(self.clock, self.providers)

    def test_persisted_fallback_roles_and_profile_cannot_be_substituted(self):
        from copy import deepcopy
        row = self.review("offline", "SELECT_CANDIDATE", "offline", "CHALLENGE_CANDIDATE")
        self.assertEqual(validate_record(row), row)
        a, c = lab_pair()
        shared = lab_pair("qwen35-9b-shared")[0]["model"]
        for index, wrong_model in ((0, c["model"]), (1, a["model"]),
                                   (0, shared), (1, shared)):
            with self.subTest(index=index, wrong_model=wrong_model):
                tampered = deepcopy(row)
                tampered["invocations"][index]["model"] = wrong_model
                with self.assertRaises(ValueError):
                    validate_record(tampered)
        both_shared = deepcopy(row)
        for receipt in both_shared["invocations"]:
            receipt["model"] = shared
        self.assertEqual(validate_record(both_shared), both_shared)

    def test_routing_status_http(self):
        from threading import Thread
        from urllib.request import urlopen
        from urllib.error import HTTPError
        from http_demo import server

        with server() as http:
            thread = Thread(target=http.serve_forever, daemon=True)
            thread.start()
            url = "http://127.0.0.1:%d/api/v1/ai-runtime/status" % http.server_port
            def read():
                with urlopen(url, timeout=3) as response:
                    return json.load(response)
            try:
                disabled = read()
                self.assertFalse(disabled["enabled"])
                self.assertEqual(disabled["dgx_routing"],
                    {"enabled": False, "breaker": None, "policy": None})
                http.ai_runtime = self.runtime
                active = read()
                self.assertTrue(active["enabled"])
                self.assertEqual(active["dgx_routing"], self.runtime.routing_status())
                self.assertEqual(active["operational_decision"], "DENY")
                self.assertIs(active["production_authorized"], False)
                breaker = self.runtime.router.breaker
                for _ in range(3):
                    breaker.complete(breaker.acquire(), success=False)
                self.assertEqual(read()["dgx_routing"]["breaker"]["state"], "OPEN")
                with patch.object(self.runtime, "routing_status", side_effect=ValueError):
                    with self.assertRaises(HTTPError) as error:
                        read()
                    with error.exception as response:
                        self.assertEqual(response.code, 503)
                        self.assertEqual(json.load(response)["operational_decision"], "DENY")
                self.assertEqual(self.calls, [])
            finally:
                http.shutdown()
                thread.join(3)

    def test_routing_status_passive(self):
        breaker = self.runtime.router.breaker
        status = self.runtime.routing_status
        self.assertEqual(status(), {"enabled": True,
            "breaker": {"state": "CLOSED", "consecutive_failures": 0,
                        "in_flight": False},
            "policy": {"timeout_seconds": 60, "failure_threshold": 3,
                       "recovery_seconds": 60}})
        for _ in range(3):
            token = breaker.acquire()
            self.assertTrue(status()["breaker"]["in_flight"])
            breaker.complete(token, success=False)
        self.assertEqual(status()["breaker"]["state"], "OPEN")
        self.assertEqual(status()["breaker"]["consecutive_failures"], 3)
        self.assertEqual(status(), status())
        self.assertEqual(self.calls, [])
        with patch.dict(os.environ, {"AIOPS_V3_GAMMA_DGX_FALLBACK_LAB": "0"}):
            disabled = AdvisoryRuntime(self.clock, self.providers)
            self.assertEqual(disabled.routing_status(),
                {"enabled": False, "breaker": None, "policy": None})

    def test_critic_final(self):
        for verdict in ("CHALLENGE_CANDIDATE", "ABSTAIN", "INVALID"):
            row = self.review("SELECT_CANDIDATE", verdict)
            self.assertEqual(row["state"], "DISPUTED" if verdict.startswith("CHALLENGE") else "UNKNOWN")
            self.assertEqual(row["invocations"][1]["model"], DGX_MODEL)
        self.assertEqual(len(self.calls), 6)

    def test_both_deadlines_fail_closed(self):
        router = self.runtime.router
        with patch.object(router.deadline, "run", side_effect=TimeoutError), patch.object(
                router.fallback_deadlines["ANALYST"], "run", side_effect=TimeoutError):
            row = self.review()
        self.assertEqual(row["state"], "UNKNOWN")
        self.assertEqual(len(row["invocations"]), 1)
        self.assertIsNone(row["invocations"][0]["request_count"])
        self.assertEqual(self.runtime.ledger.summary([self.review_id])["invocations"], 2)

    def test_opt_in_and_port_fence(self):
        with self.assertRaises(ValueError):
            AdvisoryRuntime(self.clock, self.providers, [11434])
        os.environ["AIOPS_V3_GAMMA_DGX_FALLBACK_LAB"] = "0"
        self.runtime = AdvisoryRuntime(self.clock, self.providers)
        self.assertNotIn("dgx_attempt", self.review("offline")["invocations"][0])
        self.assertEqual(self.calls, [("enterprise-analyst", 120)])

    def test_one_timeout_and_two_busy_slots_count_once(self):
        from threading import Event
        from dgx_deadline import InferenceDeadline
        release, finished = Event(), Event()
        primary = []

        def delayed(request, timeout):
            if request.full_url == DGX_ENDPOINT:
                primary.append(timeout)
                release.wait(5)
                finished.set()
                raise TimeoutError()
            return self.respond(request, timeout)

        deadline = InferenceDeadline()
        with patch("rag_model_advisory.build_opener") as opener, patch.object(
                self.runtime.router.deadline, "run",
                side_effect=lambda op, seconds: deadline.run(op, .2)):
            opener.return_value.open.side_effect = delayed
            try:
                row = self.review("SELECT_CANDIDATE", "CHALLENGE_CANDIDATE")
                first_id = self.review_id
                self.assertEqual(row["state"], "DISPUTED")
                analyst, critic = row["invocations"]
                self.assertEqual(analyst["dgx_attempt"]["status"], "UNAVAILABLE_OR_INVALID")
                self.assertIsNone(critic["dgx_attempt"])
                second = self.review("ABSTAIN")
                self.assertEqual(second["state"], "UNKNOWN")
                self.assertIsNone(second["invocations"][0]["dgx_attempt"])
                self.assertEqual(primary, [60])
                self.assertFalse(finished.is_set())
                self.assertEqual(self.runtime.router.breaker.snapshot(), {
                    "state": "CLOSED", "consecutive_failures": 1, "in_flight": False})
            finally:
                release.set()
            self.assertTrue(finished.wait(1))
            self.assertEqual(self.runtime.ledger.read(first_id)["record"], row)

    def test_slow_read_cannot_replace_backup(self):
        from threading import Event
        from dgx_deadline import InferenceDeadline
        started, release, finished = Event(), Event(), Event()

        class SlowResponse(io.BytesIO):
            def read(self, size):
                started.set()
                release.wait(3)
                finished.set()
                return super().read(size)

        def open_response(request, timeout):
            if request.full_url == DGX_ENDPOINT:
                return SlowResponse(b"{}")
            return self.respond(request, timeout)

        deadline = InferenceDeadline()
        with patch("rag_model_advisory.build_opener") as opener, patch.object(
                self.runtime.router.deadline, "run",
                side_effect=lambda op, seconds: deadline.run(op, .2)):
            opener.return_value.open.side_effect = open_response
            try:
                row = self.review("ABSTAIN")
                self.assertTrue(started.is_set())
                self.assertFalse(finished.is_set())
                self.assertEqual(row["invocations"][0]["dgx_attempt"]["reason"],
                                 "CALLER_DEADLINE_OR_BUSY")
            finally:
                release.set()
            self.assertTrue(finished.wait(1))
            self.assertEqual(self.runtime.ledger.read(self.review_id)["record"], row)

    def test_shared_qwen_only_replaces_the_unavailable_role(self):
        with patch.dict(os.environ, {"AIOPS_V3_GAMMA_DGX_LOCAL_PROFILE": "qwen35-9b-shared"}):
            self.runtime = AdvisoryRuntime(self.clock, self.providers)
            for failed in (0, 1):
                with self.subTest(failed=failed):
                    self.calls.clear()
                    answers = ["SELECT_CANDIDATE", "CHALLENGE_CANDIDATE"]
                    answers.insert(failed, "offline")
                    row = self.review(*answers)
                    self.assertEqual(row["state"], "DISPUTED")
                    expected = [DGX_MODEL, DGX_MODEL]
                    expected[failed] = "qwen3.5:9b"
                    self.assertEqual([x["model"] for x in row["invocations"]], expected)
                    self.assertEqual(["dgx_attempt" in x for x in row["invocations"]],
                                     [failed == 0, failed == 1])
                    calls = [(DGX_MODEL, 60)] * 2
                    calls.insert(failed + 1, ("qwen3.5:9b", 120))
                    self.assertEqual(self.calls, calls)
