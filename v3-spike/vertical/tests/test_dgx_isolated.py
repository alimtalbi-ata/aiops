import unittest
from unittest.mock import patch
import e36_isolated_models as probe


class Isolated(unittest.TestCase):
    @patch.object(probe, "invoke")
    def test_abstention_stops(self, call):
        call.return_value = (({"verdict": "ABSTAIN"}, {}), dict(status="VALIDATED", latency_ms=1))
        self.assertFalse(probe.check(probe.lab_pair("qwen35-9b-shared")))
        self.assertEqual(call.call_count, 1)

    @patch.object(probe, "check", return_value=True)
    @patch.object(probe, "read", return_value={"models": []})
    def test_inventory_and_missing_models(self, read, check):
        self.assertEqual(probe.main(False), 1)  # Missing Qwen fails even without inference.
        check.assert_not_called()
        self.assertEqual(probe.main(True), 1)
        check.assert_called_once()

    @patch.object(probe, "invoke")
    def test_critic_receives_selection(self, call):
        receipt = dict(status="VALIDATED", latency_ms=2)
        selection = dict(candidate_id="C001", evidence_ids=["E002","E001"], reference_ids=[])
        call.side_effect = [((dict(selection, verdict="SELECT_CANDIDATE"), {}), receipt),
                            ((dict(selection, verdict="CHALLENGE_CANDIDATE"), {}), receipt)]
        self.assertTrue(probe.check(probe.lab_pair("qwen35-9b-shared")))
        self.assertEqual(call.call_args.args[2]["analyst_selection"], selection)

    def test_real_router_http_failure(self):
        import json
        import io
        from urllib.error import HTTPError, URLError
        from dgx_fallback_router import DGXFallbackRouter
        attempts = []

        def send(req, **kwargs):
            payload = json.loads(req.data)
            attempts.append(payload["model"])
            if req.full_url == probe.DGX_ENDPOINT:
                if len(attempts) == 1:
                    raise HTTPError(req.full_url, 503, "busy", {}, None)
                raise URLError(ConnectionRefusedError(111, "refused"))
            verdict = "SELECT_CANDIDATE" if len(attempts) == 2 else "AGREE_CANDIDATE"
            answer = dict(verdict=verdict, candidate_id="C001", evidence_ids=["E001","E002"],
                          reference_reviews={})
            choice = dict(finish_reason="stop", message=dict(content=json.dumps(answer)))
            return io.BytesIO(json.dumps(dict(model=payload["model"], choices=[choice])).encode())

        pair = probe.lab_pair("qwen35-9b-shared")
        router = DGXFallbackRouter(*pair)
        with patch("urllib.request.OpenerDirector.open", side_effect=send), \
                patch("rag_model_advisory.build_opener", probe.traced_opener):
            self.assertTrue(probe.check(pair, router))
        self.assertEqual(attempts, [probe.DGX_MODEL, pair[0]["model"],
                                    probe.DGX_MODEL, pair[1]["model"]])
        self.assertEqual(router.breaker.snapshot()["consecutive_failures"], 2)

    @patch.object(probe, "read", return_value={})
    def test_inventory_path_and_unavailable(self, read):
        with patch("builtins.print") as log:
            probe.inventory_dgx("HOST")
        read.assert_called_once_with("http://10.79.94.31:8000/v1/models")
        log.assert_called_once_with("HOST", "DGX_INVENTORY_UNVERIFIED")
