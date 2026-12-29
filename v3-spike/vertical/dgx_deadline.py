"""Bound caller waiting time for an isolated, side-effect-free inference.

A timed-out thread may still finish later. Never reuse its result or allow
it to mutate ledger state. At most one outstanding worker per instance.
This does not cancel remote inference.
"""
import queue
import threading
import time


class InferenceBusy(TimeoutError):
    """No worker started because an earlier call still owns the slot."""


class InferenceDeadline:
    def __init__(self):
        self._slot = threading.Lock()

    def run(self, operation, timeout=60):
        if type(timeout) not in (int, float) or not 0 < timeout <= 120:
            raise ValueError("invalid inference deadline")
        start = time.monotonic()
        if not self._slot.acquire(blocking=False):
            raise InferenceBusy("previous inference still running")
        result = queue.Queue(maxsize=1)

        def worker():
            try:
                result.put((True, operation()))
            except BaseException as exc:
                result.put((False, exc))
            finally:
                self._slot.release()

        try:
            threading.Thread(target=worker, daemon=True).start()
        except BaseException:
            self._slot.release()
            raise
        remaining = timeout - (time.monotonic() - start)
        if remaining <= 0:
            raise TimeoutError("inference deadline exceeded")
        try:
            ok, value = result.get(timeout=remaining)
        except queue.Empty:
            raise TimeoutError("inference deadline exceeded") from None
        if time.monotonic() - start >= timeout:
            raise TimeoutError("inference deadline exceeded")
        if not ok:
            raise value
        return value
