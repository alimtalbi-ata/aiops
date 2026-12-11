"""Bounded private host/job pipe; no Docker socket or new service endpoint."""
import os
import select
import subprocess
import time

REQUEST = b"E32_RUNTIME_CONFIRM_V1\n"
APPROVAL = b"E32_RUNTIME_CONFIRMED_V1\n"
MAX_INPUT = 524288
MAX_OUTPUT = 65536


class PipeRejected(ValueError):
    """Fixed protocol reason only; never includes received bytes or stderr."""

    def __init__(self, reason):
        super().__init__("unverified E32 runtime confirmation exchange")
        self.reason = reason


def require(ok, reason):
    if not ok:
        raise PipeRejected(reason)


def exchange(cmd, payload, *, env, confirm_runtime, timeout=120):
    """Grant only one freshly confirmed write to the already pinned private job.

    A failed or timed-out exchange is not retryable. If approval was already
    sent, lack of a final receipt cannot establish that Core did not write.
    """
    require(type(payload) is bytes and 0 < len(payload) <= MAX_INPUT
            and b"\n" not in payload and callable(confirm_runtime)
            and type(timeout) in (int, float) and 0 < timeout <= 120, "invalid_envelope")
    deadline = time.monotonic() + timeout

    def remaining():
        left = deadline - time.monotonic()
        if left <= 0:
            raise TimeoutError("E32 runtime confirmation deadline")
        return left

    child = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                             stderr=subprocess.DEVNULL, env=env, bufsize=0)
    try:
        infd, outfd = child.stdin.fileno(), child.stdout.fileno()
        os.set_blocking(infd, False)
        os.set_blocking(outfd, False)

        def send(data):
            view = memoryview(data)
            while view:
                _, writable, _ = select.select([], [infd], [], remaining())
                if not writable:
                    raise TimeoutError("E32 private input timeout")
                try:
                    count = os.write(infd, view)
                except BlockingIOError:
                    continue
                require(count > 0, "private_input_closed")
                view = view[count:]

        def receive(limit):
            while True:
                ready, _, _ = select.select([outfd], [], [], remaining())
                if not ready:
                    raise TimeoutError("E32 private output timeout")
                try:
                    return os.read(outfd, limit)
                except BlockingIOError:
                    continue

        send(payload + b"\n")
        request = bytearray()
        while len(request) < len(REQUEST):
            chunk = receive(len(REQUEST) - len(request))
            require(bool(chunk), "request_truncated" if request else "request_missing")
            request.extend(chunk)
        require(bytes(request) == REQUEST, "request_mismatch")
        # Reject unsolicited output already waiting before host approval.
        ready, _, _ = select.select([outfd], [], [], 0)
        require(not ready, "unexpected_output_before_confirmation")
        require(confirm_runtime() is True, "host_confirmation_denied")
        remaining()  # No late approval even if host observation was slow.
        send(APPROVAL)
        child.stdin.close()

        result = bytearray()
        while True:
            chunk = receive(MAX_OUTPUT + 1 - len(result))
            if not chunk:
                break
            result.extend(chunk)
            require(len(result) <= MAX_OUTPUT, "reply_too_large")
        require(child.wait(timeout=remaining()) == 0, "child_exit_after_confirmation")
        require(result.endswith(b"\n") and result.count(b"\n") == 1
                and len(result) > 1, "reply_framing_invalid")
        return bytes(result)
    finally:
        if child.stdin is not None and not child.stdin.closed:
            child.stdin.close()  # Child sees EOF on denial.
        if child.poll() is None:
            child.kill()
            child.wait(timeout=5)
        child.stdout.close()
