"""Focused regression checks for capacity error redaction.

Extract only the pure helpers from the installed-client smoke script:
importing that script would also import the full OCI/CI runtime dependencies.
"""
import ast
import unittest
from contextlib import contextmanager
from pathlib import Path
from urllib.error import HTTPError

SOURCE = Path(__file__).with_name("poc_capacity_autonomy_smoke.py")


def _helpers():
    tree = ast.parse(SOURCE.read_text(encoding="utf-8"), filename=str(SOURCE))
    names = {"_http_stage", "_readback_call", "_client_demo_error"}
    nodes = [node for node in tree.body
             if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
             and node.name in names]
    if {node.name for node in nodes} != names:
        raise AssertionError("capacity HTTP helpers missing")
    scope = {"contextmanager": contextmanager, "HTTPError": HTTPError}
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(SOURCE), "exec"), scope)
    return scope


class CapacityHttpRedactionTests(unittest.TestCase):
    def setUp(self):
        self.readback = _helpers()["_readback_call"]

    def test_decision_http_error_has_bounded_status_and_no_secrets(self):
        def fail(path, payload):
            raise HTTPError(
                "https://private.invalid/?token=DO_NOT_LOG", 503,
                "secret response message", {"Authorization": "Bearer SECRET"}, None)
        with self.assertRaisesRegex(ValueError, r"^CAPACITY_HTTP_AI_DECISION_503$") as caught:
            self.readback(fail, "/api/v1/ai-decision", {"token": "SECRET"})
        self.assertNotIn("SECRET", str(caught.exception))
        self.assertNotIn("DO_NOT_LOG", str(caught.exception))

    def test_resolution_memory_stage_ignores_query(self):
        def fail(path, payload):
            raise HTTPError("https://private.invalid", 404, "private", {}, None)
        with self.assertRaisesRegex(ValueError, r"^CAPACITY_HTTP_RESOLUTION_MEMORY_404$"):
            self.readback(fail, "/api/v1/resolution-memory?run_id=SECRET")

    def test_unrecognized_route_is_bounded(self):
        def fail(path, payload):
            raise HTTPError("https://private.invalid", 502, "private", {}, None)
        with self.assertRaisesRegex(ValueError, r"^CAPACITY_HTTP_OTHER_READBACK_502$"):
            self.readback(fail, "/other?token=SECRET")

    def test_invalid_status_is_redacted(self):
        def fail(path, payload):
            raise HTTPError("https://private.invalid", 999, "private", {}, None)
        with self.assertRaisesRegex(ValueError, r"^CAPACITY_HTTP_AI_DECISION_UNKNOWN$"):
            self.readback(fail, "/api/v1/ai-decision")

    def test_success_preserves_response_and_payload(self):
        expected = {"result": "PASS"}
        seen = []
        def ok(path, payload):
            seen.append((path, payload))
            return expected
        payload = {"review_id": "r1"}
        self.assertIs(self.readback(ok, "/api/v1/ai-decision", payload), expected)
        self.assertEqual(seen, [("/api/v1/ai-decision", payload)])


class ClientDemoErrorTests(unittest.TestCase):
    def setUp(self):
        self.parse = _helpers()["_client_demo_error"]

    def test_exact_terminal_marker(self):
        self.assertEqual(self.parse("POC command failed: CAPACITY_DEMO_RESTART\n"),
                         "CAPACITY_DEMO_RESTART")

    def test_compose_progress_does_not_hide_terminal_marker(self):
        stderr = " Container demo Stopping\nprivate=DO_NOT_LOG\n"
        stderr += "POC command failed: CAPACITY_DEMO_READBACK_ROLES\n"
        result = self.parse(stderr)
        self.assertEqual(result, "CAPACITY_DEMO_READBACK_ROLES")
        self.assertNotIn("DO_NOT_LOG", result)

    def test_ambiguous_unknown_and_nonterminal_markers_fall_back(self):
        marker = "POC command failed: CAPACITY_DEMO_VERIFY\n"
        for stderr in (
            marker + marker,
            "POC command failed: ValueError\n" + marker,
            "POC command failed: CAPACITY_DEMO_SECRET\n",
            "POC command failed: CAPACITY_DEMO_READBACK_SECRET\n",
            marker + "trailing Compose output\n",
            marker + "\n",
            "embedded " + marker,
            "",
        ):
            with self.subTest(stderr=stderr):
                self.assertEqual(self.parse(stderr), "CLIENT_DEMO_FAILED")


if __name__ == "__main__":
    unittest.main()
