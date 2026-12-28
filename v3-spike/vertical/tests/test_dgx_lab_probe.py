import io
import json
import os
import unittest
from unittest.mock import patch
from pathlib import Path
import e36_lab_probe


class ProbeTests(unittest.TestCase):
    def run_probe(self, infer=False, mismatch=False):
        scope = {}
        exec(e36_lab_probe.program(inventory_only=not infer, include_dgx=True)
             .split("raise SystemExit(probe())")[0], scope)
        if mismatch:
            scope["hashes"]["operator.html"] = "0"*64
        def respond(url, timeout):
            if url.endswith("/tags"):
                obj = {"models": [{"name": "qwen3.5:9b", "digest": "a"*64}]}
            elif url.endswith("/status"):
                obj = dict(enabled=True, dgx_routing=dict(enabled=True),
                           operational_decision="DENY", production_authorized=False)
            else:
                obj = {"items": [1]}
            return io.BytesIO(json.dumps(obj).encode())
        env = {"AIOPS_V3_GAMMA_"+flag: "1" for flag in ("CONTAINER_LAB", "DGX_LAB", "DGX_FALLBACK_LAB")}
        env["AIOPS_V3_GAMMA_DGX_LOCAL_PROFILE"] = "qwen35-9b-shared"
        scope["Path"] = lambda _: Path(e36_lab_probe.__file__).parent
        with patch.dict(os.environ, env), patch.dict(scope, build_opener=unittest.mock.Mock()) as ns, \
                patch("rag_model_advisory.invoke") as invoke, patch("socket.getaddrinfo"), \
                patch("sys.path", list(__import__("sys").path)):
            ns["build_opener"].return_value.open.side_effect = respond
            invoke.return_value = (None, dict(status="VALIDATED", latency_ms=3))
            return ns["probe"](), invoke.call_count

    def test_inventory(self):
        self.assertEqual(self.run_probe(), (0, 0))

    def test_mismatch_refuses_inference(self):
        self.assertEqual(self.run_probe(True, True), (2, 0))

    def test_opt_in(self):
        self.assertEqual(self.run_probe(True), (0, 4))
