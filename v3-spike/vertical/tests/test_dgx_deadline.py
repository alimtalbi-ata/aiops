import threading
import time
import unittest
from dgx_deadline import InferenceDeadline


class TestInferenceDeadline(unittest.TestCase):
    def test_success(self):
        self.assertEqual(InferenceDeadline().run(lambda: 42, 1), 42)

    def test_exception_propagates(self):
        def fail():
            raise ValueError("invalid")
        with self.assertRaisesRegex(ValueError, "invalid"):
            InferenceDeadline().run(fail, 1)

    def test_timeout_and_busy_worker(self):
        deadline = InferenceDeadline()
        release = threading.Event()
        entered = threading.Event()
        def blocked():
            entered.set()
            release.wait(5)
            return "late"
        start = time.monotonic()
        try:
            with self.assertRaises(TimeoutError):
                deadline.run(blocked, 0.1)
            self.assertTrue(entered.is_set())
            self.assertLess(time.monotonic() - start, 1)
            with self.assertRaisesRegex(TimeoutError, "still running"):
                deadline.run(lambda: self.fail("unexpected worker"), 1)
        finally:
            release.set()
        until = time.monotonic() + 2
        while True:
            try:
                self.assertEqual(deadline.run(lambda: "fresh", 1), "fresh")
                break
            except TimeoutError:
                if time.monotonic() >= until:
                    raise
                time.sleep(0.01)

    def test_invalid_timeout(self):
        for value in (0, -1, 121, True, float("nan")):
            with self.assertRaises(ValueError):
                InferenceDeadline().run(lambda: None, value)


if __name__ == "__main__":
    unittest.main()
