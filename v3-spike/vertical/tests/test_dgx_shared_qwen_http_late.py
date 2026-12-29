"""LAB source: real HTTP loopback, simulated models, shortened 1s fallback deadline."""
import json
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.request import Request, build_opener, ProxyHandler
from unittest.mock import patch
from ai_invocation_ledger import InvocationLedger
from dgx_fallback_router import DGXFallbackRouter, lab_pair
from dual_model_advisory import DGX_ENDPOINT, DGX_MODEL, NoRedirect
import test_rag_model_advisory as rag_fixture
import test_historical_analyst_critic as historical_fixture

class SharedQwenLateHttp(unittest.TestCase):
    def test_slow_critic_blocks_next_analyst_and_preserves_receipts(self):
        calls = []
        release, finished = threading.Event(), threading.Event()
        slow_started = threading.Event()

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_): pass
            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                model = body["model"]
                ctx = json.loads(body["messages"][1]["content"])
                role = "CRITIC" if "analyst_selection" in ctx else "ANALYST"
                calls.append((model, role))
                if model == DGX_MODEL:
                    self.send_error(503)
                    return
                assert model == "qwen3.5:9b"
                candidate = ctx["candidates"][0]
                assert candidate["reference_context"]
                assert all(not ref["observed_evidence"] for ref in candidate["reference_context"])
                response = {"model": model, "choices": [{"finish_reason": "stop", "message": {
                    "content": json.dumps({"candidate_id": candidate["candidate_id"],
                    "evidence_ids": candidate["evidence_ids"], "reference_reviews": {
                    r["citation_id"]: "APPLICABLE_CHECK" if role == "ANALYST" else "UNCERTAIN"
                    for r in candidate["reference_context"]},
                    "verdict": "SELECT_CANDIDATE" if role == "ANALYST" else "CHALLENGE_CANDIDATE"})}}],
                    "usage": {"prompt_tokens": 20, "completion_tokens": 5, "total_tokens": 25}}
                raw = json.dumps(response).encode()
                slow = role == "CRITIC" and not slow_started.is_set()
                self.send_response(200)
                if not slow: self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                if slow:
                    slow_started.set()
                    try:
                        until = time.monotonic() + 8
                        while not release.wait(.1) and time.monotonic() < until:
                            self.wfile.write(b" "); self.wfile.flush()
                        self.wfile.write(raw); self.wfile.flush()
                    finally: finished.set()
                else: self.wfile.write(raw)

        with tempfile.TemporaryDirectory() as root, ThreadingHTTPServer(("127.0.0.1", 0), Handler) as http:
            thread = threading.Thread(target=http.serve_forever, daemon=True); thread.start()
            base = f"http://127.0.0.1:{http.server_port}/v1/chat/completions"
            primary = {"endpoint": DGX_ENDPOINT, "model": DGX_MODEL}
            router = DGXFallbackRouter(*lab_pair("qwen35-9b-shared"))
            actual = build_opener(ProxyHandler({}), NoRedirect())
            class RedirectFixture:
                def open(self, request, timeout):
                    self_outer.assertIn(request.full_url, (DGX_ENDPOINT, lab_pair("qwen35-9b-shared")[0]["endpoint"]))
                    return actual.open(Request(base, data=request.data, headers=dict(request.header_items())), timeout=timeout)
            self_outer = self
            history = historical_fixture.HistoricalAnalystCriticTest().history()
            ledger = InvocationLedger(root)
            try:
                with patch("rag_model_advisory.build_opener", return_value=RedirectFixture()), patch(
                    "enterprise_clock.EnterpriseClock.historical_documents", side_effect=rag_fixture.RagModelTest().docs):
                    def review():
                        return ledger.execute_rag(history, primary, primary, timeout_seconds=1, router=router)
                    start = time.monotonic()
                    first = review()
                    elapsed = time.monotonic()-start
                    self.assertTrue(slow_started.is_set())
                    self.assertFalse(finished.is_set())
                    self.assertLess(elapsed, 2.5)
                    self.assertEqual(first["assessment"]["state"], "UNKNOWN")
                    self.assertIsNone(first["assessment"]["critic"])
                    self.assertEqual(len(first["assessment"]["invocations"]), 2)
                    c = first["assessment"]["invocations"][1]
                    self.assertEqual(c["reason"], "CALLER_DEADLINE_OR_BUSY")
                    self.assertIsNone(c["request_count"])
                    self.assertIsNone(c["latency_ms"])
                    second = review()
                    self.assertEqual(second["assessment"]["state"], "UNKNOWN")
                    self.assertIsNone(second["assessment"]["analyst"])
                    self.assertIsNone(second["assessment"]["critic"])
                    self.assertEqual(len(second["assessment"]["invocations"]), 1)
                    self.assertIsNone(second["assessment"]["invocations"][0]["request_count"])
                    self.assertEqual(calls, [(DGX_MODEL,"ANALYST"),("qwen3.5:9b","ANALYST"),
                        (DGX_MODEL,"CRITIC"),("qwen3.5:9b","CRITIC"),(DGX_MODEL,"ANALYST")])
                    self.assertEqual(router.breaker.snapshot()["state"], "OPEN")
                    pre = [(ledger.read(x["review_id"]), ledger.read_decision(x["review_id"])) for x in (first,second)]
                    release.set(); self.assertTrue(finished.wait(3))
                    # The HTTP worker may still be unwinding; wait for its exact slot to release.
                    until = time.monotonic()+3
                    while router.fallback_deadlines["ANALYST"]._slot.locked() and time.monotonic()<until:
                        time.sleep(.01)
                    self.assertFalse(router.fallback_deadlines["ANALYST"]._slot.locked())
                    third = review()
                    self.assertEqual(third["assessment"]["state"], "DISPUTED")
                    self.assertEqual(third["assessment"]["critic"]["verdict"],"CHALLENGE_CANDIDATE")
                    self.assertEqual(calls[-2:], [("qwen3.5:9b","ANALYST"),("qwen3.5:9b","CRITIC")])
                    self.assertEqual(len(calls),7)
                    reopened = InvocationLedger(root)
                    self.assertEqual(pre, [(reopened.read(x["review_id"]), reopened.read_decision(x["review_id"])) for x in (first,second)])
                    for x in (first,second,third):
                        d = reopened.read_decision(x["review_id"])["decision"]
                        self.assertEqual(d["operational_decision"],"DENY")
                        self.assertFalse(d["action_authorized"])
                        self.assertFalse(x["assessment"]["model_independence_attested"])
                    print("SHARED_QWEN_LATE_HTTP_PASS",round(elapsed,3),"seconds; 3 DGX HTTP, 4 Qwen HTTP; 3 reviews; UNKNOWN UNKNOWN DISPUTED")
            finally:
                release.set(); http.shutdown(); thread.join(3)

if __name__ == "__main__": unittest.main()
