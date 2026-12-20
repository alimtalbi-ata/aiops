"""Offline assessment of Enterprise e4e006c only. No listener or service started."""
import ast
from hashlib import sha256
import json
from pathlib import Path
from types import SimpleNamespace
import unittest

from check_e17_signed_operator_boundary import GAMMA, HTTP_DEMO, OPERATOR, fn

ROOT = Path(__file__).resolve().parents[3]
PINS = {
    GAMMA: "3e30eb815de75d54847afb816fbc687f6c86775033f4d0667b169df81137c9da",
    HTTP_DEMO: "1efd3b1b1b81a3bcfa1b054ee5067ec53974ac547cff369711d2d9d6b6eada85",
    OPERATOR: "8282845ca490f197c5d8c1850ecda6d00b1517b8675fdf6d50d824060af03d43",
}


class Boundary(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sources = {}
        for path, digest in PINS.items():
            raw = (ROOT / path).read_bytes()
            if sha256(raw).hexdigest() != digest:
                raise ValueError("foreign source: " + path)
            cls.sources[path] = ast.parse(raw)
        cls.server_fn = fn(cls.sources[HTTP_DEMO], "server")

    def test_packaged_calls(self):
        calls = [node for node in ast.walk(self.sources[GAMMA])
                 if isinstance(node, ast.Call) and ast.unparse(node.func) == "server"]
        self.assertEqual(len(calls), 2)
        modes = set()
        for call in calls:
            self.assertFalse(call.args)
            args = {k.arg: ast.unparse(k.value) for k in call.keywords}
            self.assertFalse({None, "ai_providers", "e17_operator"} & args.keys())
            self.assertEqual(args["port"], "18080")
            modes.update(k for k in ("container_lab", "historical_container_lab") if args.get(k) == "True")
        self.assertEqual(modes, {"container_lab", "historical_container_lab"})

    def test_provider_default(self):
        args = self.server_fn.args
        defaults = dict(zip([a.arg for a in args.args[-len(args.defaults):]], args.defaults))
        self.assertEqual(ast.unparse(defaults["ai_providers"]), "None")
        statements = [ast.unparse(s) for s in self.server_fn.body]
        self.assertIn("http.ai_runtime = None", statements)
        guard, = [s for s in statements if s.startswith("if ai_providers is not None:")]
        self.assertIn("http.ai_runtime = AdvisoryRuntime(", guard)

    def test_container_excludes_operator(self):
        gate, = [s for s in self.server_fn.body if isinstance(s, ast.If)
                 and ast.unparse(s.test) == "e17_operator is not None"]
        rejection, = [s for s in gate.body if isinstance(s, ast.If)]
        self.assertIsInstance(rejection.test.op, ast.Or)
        self.assertIn("container_lab", [ast.unparse(term) for term in rejection.test.values])
        self.assertTrue(any(isinstance(s, ast.Raise) for s in rejection.body))

    def test_no_operator(self):
        # Reuse the unchanged dispatcher, exercise its early denial without network I/O.
        import importlib.util
        spec = importlib.util.spec_from_file_location("dispatcher", ROOT / OPERATOR)
        dispatcher = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(dispatcher)
        for route in ("request", "decide", "submit", "availability?run_id=RUN-AAAAAAAAAAAAAAAA"):
            with self.subTest(route=route):
                out = []
                handler = SimpleNamespace(path=dispatcher.PREFIX + route,
                    reply=lambda code, body: out.append((code, json.loads(body))))
                dispatch = dispatcher.dispatch_read if route.startswith("availability") else dispatcher.dispatch
                self.assertIs(dispatch(handler, None), True)
                self.assertEqual(out, [(404, dict(state="UNKNOWN", operational_decision="DENY",
                                                  production_authorized=False))])


if __name__ == "__main__":
    unittest.main()
