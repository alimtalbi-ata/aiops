"""Use a real child pipe; never a live receiver, Docker, or action."""
import os
import sys
import unittest
from unittest.mock import Mock

from e32_runtime_confirmation_pipe import exchange, PipeRejected


class PipeReasons(unittest.TestCase):
    def perform(self, tail, confirm, payload=b"[]"):
        child = "import sys; sys.stdin.buffer.readline(); " + tail
        return exchange([sys.executable, "-B", "-c", child], payload,
                        env=os.environ, confirm_runtime=confirm, timeout=3)

    def test_pre_confirmation_exits_and_bad_request_are_distinct(self):
        for tail, code in (
            ("sys.stderr.write('private-child-marker'); sys.exit(7)", "request_missing"),
            ("sys.stdout.write('E32'); sys.exit(2)", "request_truncated"),
            ("sys.stdout.write('private-reply-token-with-extra-bytes'); sys.exit(3)", "request_mismatch"),
            ("sys.stdout.write('E32_RUNTIME_CONFIRM_V1\\nextra'); sys.exit(4)",
             "unexpected_output_before_confirmation"),
        ):
            confirm = Mock(return_value=True)
            with self.subTest(code=code), self.assertRaises(PipeRejected) as error:
                self.perform(tail, confirm)
            self.assertEqual(error.exception.reason, code)
            self.assertNotIn("private-child-marker", str(error.exception))
            self.assertNotIn("private-reply-token", str(error.exception))
            confirm.assert_not_called()

    def test_invalid_frame_never_calls_host(self):
        confirm = Mock(return_value=True)
        with self.assertRaises(PipeRejected) as error:
            self.perform("raise RuntimeError('not reached')", confirm, b"[]\n[]")
        self.assertEqual(error.exception.reason, "invalid_envelope")
        confirm.assert_not_called()

    def test_good_exchange_and_invalid_final_frame(self):
        open_pipe = ("sys.stdout.write('E32_RUNTIME_CONFIRM_V1\\n'); sys.stdout.flush(); "
                     "assert sys.stdin.readline() == 'E32_RUNTIME_CONFIRMED_V1\\n'; ")
        self.assertEqual(self.perform(open_pipe + "print('{}')", lambda: True), b"{}\n")
        with self.assertRaises(PipeRejected) as error:
            self.perform(open_pipe + "print('x\\ny')", lambda: True)
        self.assertEqual(error.exception.reason, "reply_framing_invalid")


if __name__ == "__main__":
    unittest.main()
