"""Process-local DGX circuit breaker; no inference or action authority.

Caller must report success/failure exactly once for each admitted attempt.
Use a monotonic clock. Serialize primary attempts to avoid stale completions.
"""
import threading
import time

DGX_TIMEOUT_SECONDS = 60
FAILURE_THRESHOLD = 3
RECOVERY_SECONDS = 60


class DGXCircuitBreaker:
    def __init__(self, clock=time.monotonic):
        self._clock = clock
        self._lock = threading.Lock()
        self._failures = 0
        self._opened_at = None
        self._active = None

    def acquire(self):
        """Return an opaque attempt token, or None to route to fallback."""
        with self._lock:
            if self._active is not None:
                return None
            if self._opened_at is not None:
                if self._clock() - self._opened_at < RECOVERY_SECONDS:
                    return None
            self._active = object()
            return self._active

    def release_unused(self, token):
        """Return a reservation without reporting a transport outcome."""
        with self._lock:
            if token is None or token is not self._active:
                raise ValueError("invalid or completed attempt")
            self._active = None

    def complete(self, token, *, success):
        if type(success) is not bool:
            raise ValueError("boolean outcome required")
        with self._lock:
            if token is None or token is not self._active:
                raise ValueError("invalid or completed attempt")
            self._active = None
            if success:
                self._failures = 0
                self._opened_at = None
            else:
                self._failures += 1
                if self._opened_at is not None or self._failures >= FAILURE_THRESHOLD:
                    self._opened_at = self._clock()

    def snapshot(self):
        with self._lock:
            state = "CLOSED"
            if self._opened_at is not None:
                state = ("HALF_OPEN" if self._clock() - self._opened_at
                         >= RECOVERY_SECONDS else "OPEN")
            return {"state": state, "consecutive_failures": self._failures,
                    "in_flight": self._active is not None}
