import contextlib
import io
import json
import unittest
from unittest.mock import patch
from dgx_qwen35_probe import program


class Qwen35ProbeTests(unittest.TestCase):
    def env(self, *, inventory_only=False, include_dgx=False, installed=True):
        ns = {}
        script = program(inventory_only=inventory_only, include_dgx=include_dgx)
        compile(script, "<probe>", "exec")
        exec(script.rsplit("raise SystemExit(probe())", 1)[0], ns)
        ns["hashes"] = {}
        def response(url, timeout):
            if url.endswith("/ai-runtime/status"):
                data = {"enabled": True, "dgx_routing": {"enabled": True}, "operational_decision": "DENY", "production_authorized": False}
            elif url.endswith("/incident-catalog"):
                data = {"items": []}
            elif url.endswith("/api/tags"):
                data = {"models": [{"name": "qwen3.5:9b", "digest": "a"*64, "size": 1}] if installed else []}
            else:
                raise AssertionError(url)
            return io.BytesIO(json.dumps(data).encode())
        class Opener:
            open = staticmethod(response)
        ns["build_opener"] = lambda *a: Opener()
        return ns

    def test_inventory_no_inference(self):
        ns = self.env(inventory_only=True)
        ns["invoke"] = lambda *a, **k: self.fail("inventory must not infer")
        with patch.dict("os.environ", {"AIOPS_V3_GAMMA_DGX_LOCAL_PROFILE": "qwen35-9b-shared",
                "AIOPS_V3_GAMMA_CONTAINER_LAB": "1", "AIOPS_V3_GAMMA_DGX_LAB": "1",
                "AIOPS_V3_GAMMA_DGX_FALLBACK_LAB": "1"}), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(ns["probe"](), 0)

    def test_model_absent_no_inference(self):
        ns = self.env(installed=False)
        ns["invoke"] = lambda *a, **k: self.fail("missing model must not infer")
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(ns["probe"](), 1)

    def test_two_roles_same_local_model_and_unqualified_runtime(self):
        ns = self.env()
        calls = []
        def invoke(provider, role, payload, candidates, seconds, **kw):
            calls.append((provider["model"], role, seconds))
            return ({"verdict": "ABSTAIN"}, {}), {"status": "VALIDATED", "latency_ms": 1}
        ns["invoke"] = invoke
        with patch("socket.getaddrinfo", return_value=[]), patch.dict("os.environ", {"AIOPS_V3_GAMMA_DGX_LOCAL_PROFILE": ""}), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(ns["probe"](), 2)
        self.assertEqual(calls, [("qwen3.5:9b", "ANALYST", 120), ("qwen3.5:9b", "CRITIC", 120)])

    def test_optional_primary(self):
        ns = self.env(include_dgx=True)
        self.assertEqual(len(ns["checks"]), 4)
        self.assertEqual([x[1] for x in ns["checks"]], ["ANALYST", "CRITIC", "ANALYST", "CRITIC"])
