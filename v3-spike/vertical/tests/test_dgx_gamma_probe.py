import io
import json
import socket
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

import dgx_gamma_probe as probe


class ProbeTests(unittest.TestCase):
    def run_probe(self, offline=False):
        def respond(request, timeout):
            if isinstance(request, str):
                return io.BytesIO(b'{"items":[],"enabled":false}')
            body = json.loads(request.data)
            self.assertEqual(body["response_format"]["type"], "json_schema")
            verdict = {"candidate_id": None, "evidence_ids": [],
                       "reference_reviews": {}, "verdict": "ABSTAIN"}
            return io.BytesIO(json.dumps({"model": body["model"], "choices": [{
                "finish_reason": "stop", "message": {"content": json.dumps(verdict)}}]}).encode())

        with patch.object(probe, "FILES", ("ai_runtime.py",)):
            code = probe.program()
        output = io.StringIO()
        with patch("urllib.request.build_opener") as opener, patch("socket.getaddrinfo") as dns:
            opener.return_value.open.side_effect = respond
            if offline:
                dns.side_effect = socket.gaierror()
            with redirect_stdout(output), self.assertRaises(SystemExit) as result:
                exec(code, {})
        return result.exception.code, output.getvalue()

    def test_inference_does_not_imply_activation(self):
        code, result = self.run_probe()
        self.assertEqual(code, 2)
        self.assertEqual(result.count("VALIDATED ABSTAIN"), 4)
        self.assertIn("model_checks True runtime_matches False", result)

    def test_missing_dns(self):
        code, result = self.run_probe(True)
        self.assertEqual(code, 1)
        self.assertEqual(result.count("gaierror"), 4)
