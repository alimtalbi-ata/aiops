import unittest
from dgx_circuit_breaker import DGXCircuitBreaker


class TestDGXCircuitBreaker(unittest.TestCase):
    def setUp(self):
        self.now = 0
        self.breaker = DGXCircuitBreaker(lambda: self.now)

    def attempt(self, success):
        token = self.breaker.acquire()
        self.assertIsNotNone(token)
        self.breaker.complete(token, success=success)

    def test_threshold_and_recovery(self):
        for _ in range(2):
            self.attempt(False)
            self.assertEqual(self.breaker.snapshot()["state"], "CLOSED")
        self.attempt(False)
        self.assertEqual(self.breaker.snapshot()["state"], "OPEN")
        self.now = 59.999
        self.assertIsNone(self.breaker.acquire())
        self.now = 60
        self.assertEqual(self.breaker.snapshot()["state"], "HALF_OPEN")
        token = self.breaker.acquire()
        self.assertIsNotNone(token)
        self.assertIsNone(self.breaker.acquire())
        self.breaker.complete(token, success=True)
        self.assertEqual(self.breaker.snapshot()["state"], "CLOSED")
        self.assertEqual(self.breaker.snapshot()["consecutive_failures"], 0)

    def test_failed_probe_reopens(self):
        for _ in range(3):
            self.attempt(False)
        self.now = 60
        self.attempt(False)
        self.now = 119
        self.assertIsNone(self.breaker.acquire())
        self.now = 120
        self.attempt(True)

    def test_success_resets_consecutive_failures(self):
        self.attempt(False)
        self.attempt(False)
        self.attempt(True)
        self.attempt(False)
        self.assertEqual(self.breaker.snapshot()["consecutive_failures"], 1)

    def test_stale_token_cannot_complete_new_attempt(self):
        token = self.breaker.acquire()
        self.breaker.complete(token, success=False)
        new = self.breaker.acquire()
        with self.assertRaises(ValueError):
            self.breaker.complete(token, success=True)
        self.breaker.complete(new, success=True)


if __name__ == "__main__":
    unittest.main()
