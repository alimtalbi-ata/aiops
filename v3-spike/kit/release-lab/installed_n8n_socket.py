"""One-shot private n8n ingress for the disposable installed OCI receiver."""
from contextlib import contextmanager
import os
from pathlib import Path
import re
import socketserver
import stat
from threading import Thread

BRANCH = "v3-spike/po-business-oci-stage-20261204"
ROOT = Path("/tmp/aiops-v3-rootless-ci")


def _one_shot(directory, admit):
    def once(_body, _token):
        # The existing callback handler validates the fixed synthetic event.
        # Mark before admitting: no second write even after ambiguous failure.
        try:
            fd = os.open(directory / "attempt", os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
        except FileExistsError:
            return 409, {"state": "ALREADY_ATTEMPTED", "production_authorized": False}
        with os.fdopen(fd, "wb") as file:
            file.write(b"PENDING\n")
            file.flush()
            os.fsync(file.fileno())
        receipt = admit()
        if (type(receipt) is not dict or receipt.get("production_authorized") is not False
                or receipt.get("execution_submitted") is not False):
            raise ValueError("observational receipt required")
        return 200, receipt
    
    return once


@contextmanager
def _serve(directory, token, handler, admit):
    info = directory.lstat()
    if (directory.resolve() != directory or not stat.S_ISDIR(info.st_mode)
            or info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o700
            or not re.fullmatch(r"[a-f0-9]{64}", token)):
        raise ValueError("private receiver ingress required")


    sock = directory / "ingestion.sock"
    server = socketserver.UnixStreamServer(str(sock), handler(token, _one_shot(directory, admit)))
    try:
        sock.chmod(0o600)
        thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.1}, daemon=True)
        thread.start()
        try:
            yield sock
        finally:
            server.shutdown()
            thread.join()
    finally:
        server.server_close()
        sock.unlink()


@contextmanager
def installed_handoff(directory, token, handler, admit):
    """Expose the existing fixed synthetic callback only via the private socket."""
    if (os.environ.get("GITHUB_ACTIONS") != "true" or os.environ.get("RUNNER_ENVIRONMENT") != "github-hosted"
            or os.environ.get("GITHUB_REF_NAME") != BRANCH or os.getuid() == 0
            or os.environ.get("DOCKER_HOST") != f"unix:///run/user/{os.getuid()}/docker.sock"
            or directory != ROOT / "installed-n8n-private"):
        raise ValueError("isolated installed receiver required")
    with _serve(directory, token, handler, admit) as sock:
        yield sock
