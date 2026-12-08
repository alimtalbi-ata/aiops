"""Only the private confirmation exchange, using real child pipes, no Docker."""
import io
import os
import sys
import unittest
from unittest.mock import Mock, patch

from dependency_cache_native_job import host_confirmation, run_private_job
from e32_runtime_confirmation_pipe import exchange, REQUEST, APPROVAL


class PrivatePipe(unittest.TestCase):
    def child(self, behavior="normal"):
        # Actual child uses the same callback as the signed receiver job.
        script = """
import sys
from dependency_cache_native_job import host_confirmation
raw = sys.stdin.buffer.readline()
assert raw == b'[]\\n'
if sys.argv[1] == 'unexpected':
    print('wrong', flush=True)
    sys.exit(0)
if sys.argv[1] == 'early':
    sys.stdout.buffer.write(b'E32_RUNTIME_CONFIRM_V1\\n{}\\n')
    sys.stdout.flush()
    sys.exit(0)
if not host_confirmation(sys.stdin.buffer, sys.stdout.buffer)(None):
    sys.exit(2)
print('{"status":"BLOCKED"}', flush=True)
"""
        return [sys.executable, "-B", "-c", script, behavior]

    def test_real_private_pipe_approval(self):
        observe = Mock(return_value=True)
        result = exchange(self.child(), b"[]", env=os.environ,
                          confirm_runtime=observe, timeout=10)
        self.assertEqual(result, b'{"status":"BLOCKED"}\n')
        observe.assert_called_once_with()

    def test_host_refusal_and_unavailable_runtime(self):
        for value in (False, None, 1):
            with self.subTest(value=value), self.assertRaises(ValueError):
                exchange(self.child(), b"[]", env=os.environ,
                         confirm_runtime=Mock(return_value=value), timeout=10)
        with self.assertRaises(TimeoutError):
            exchange(self.child(), b"[]", env=os.environ,
                     confirm_runtime=Mock(side_effect=TimeoutError), timeout=10)

    def test_invalid_or_premature_output_is_not_approval(self):
        for behavior in ("unexpected", "early"):
            observe = Mock(return_value=True)
            with self.subTest(behavior=behavior), self.assertRaises(ValueError):
                exchange(self.child(behavior), b"[]", env=os.environ,
                         confirm_runtime=observe, timeout=10)
            observe.assert_not_called()

    def test_child_requires_exact_one_shot_approval(self):
        for raw in (b"", b"yes\n", APPROVAL[:-1]):
            output = io.BytesIO()
            self.assertIs(host_confirmation(io.BytesIO(raw), output)(None), False)
            self.assertEqual(output.getvalue(), REQUEST)
        output = io.BytesIO()
        confirm = host_confirmation(io.BytesIO(APPROVAL), output)
        self.assertIs(confirm(None), True)
        with self.assertRaises(ValueError):
            confirm(None)
        self.assertEqual(output.getvalue(), REQUEST)

    def test_missing_host_callback_never_enters_reconciliation(self):
        writer = Mock()
        with self.assertRaisesRegex(ValueError, "confirmation unavailable"):
            run_private_job(b"[]", {}, "", reconcile=writer)
        writer.assert_not_called()
